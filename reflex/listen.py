"""Loop 2. One persistent AssemblyAI websocket; audio comes from the mic or from a paced wav file."""
import asyncio
import json
import os
import wave
from urllib.parse import urlencode

import numpy as np
import websockets

from . import providers  # noqa: F401  loads .env
from .grammar import words
from .state import State, now

RATE = 16000


class MicSource:
    def __init__(self, cfg):
        self.n = RATE * cfg.chunk_ms // 1000

    async def chunks(self):
        import sounddevice as sd
        loop, q = asyncio.get_running_loop(), asyncio.Queue()
        cb = lambda data, *_: loop.call_soon_threadsafe(q.put_nowait, (now(), bytes(data)))
        with sd.RawInputStream(samplerate=RATE, channels=1, dtype="int16", blocksize=self.n, callback=cb):
            while True:
                yield await q.get()


class ClipSource:
    """Plays wavs at real-time speed and silence in between, so the socket sees one continuous stream."""

    def __init__(self, cfg):
        self.cfg, self.n = cfg, RATE * cfg.chunk_ms // 1000
        self.pcm, self.started, self.speech_end = b"", None, None
        self._begin = None

    def play(self, path) -> asyncio.Future:
        """Returns a future with the wall time at which the clip starts."""
        with wave.open(str(path)) as w:
            assert (w.getframerate(), w.getnchannels(), w.getsampwidth()) == (RATE, 1, 2), path
            self.pcm = w.readframes(w.getnframes())
        self._begin = asyncio.get_running_loop().create_future()
        return self._begin

    @staticmethod
    def speech_seconds(path) -> float:
        """Offset of the last audible sample, independent of the recognizer."""
        with wave.open(str(path)) as w:
            a = np.abs(np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.int32))
        return float(np.nonzero(a > 330)[0][-1]) / RATE  # about -40 dBFS

    async def chunks(self):
        size, step, due = self.n * 2, self.cfg.chunk_ms / 1000, now()
        while True:
            data, self.pcm = self.pcm[:size], self.pcm[size:]
            if self._begin and not self._begin.done():
                self._begin.set_result(due)
            # A chunk only exists once its audio has been spoken, as with a real mic.
            due += step
            await asyncio.sleep(max(0, due - now()))
            yield due, data.ljust(size, b"\0")


class Vad:
    """Local silence detector. Asks the recognizer to end the turn sooner than its own timer would."""

    # A pause after one of these is hesitation or a correction, not the end of the instruction.
    OPEN = {"no", "wait", "actually", "sorry", "and", "then", "the", "a", "an", "to", "in", "or", "as", "with", "i", "mean"}

    def __init__(self, cfg):
        self.cfg, self.floor, self.voiced, self.silent = cfg, 100.0, 0, 0

    def ended(self, data: bytes, partial: str) -> bool:
        a = np.frombuffer(data, dtype=np.int16).astype(np.float32)
        rms = float(np.sqrt((a * a).mean()))
        loud = rms > max(200.0, 3 * self.floor)
        if not loud:
            self.floor = 0.95 * self.floor + 0.05 * max(rms, 20.0)
        if loud:
            self.voiced, self.silent = self.voiced + 1, 0
            return False
        self.silent += 1
        w = words(partial)
        need = self.cfg.endpoint_ms if not (w and w[-1] in self.OPEN) else self.cfg.endpoint_ms * 3
        if self.cfg.endpoint_ms and self.voiced * self.cfg.chunk_ms >= 200 and self.silent * self.cfg.chunk_ms >= need:
            self.voiced = 0
            return True
        return False


class Listener:
    def __init__(self, state: State, source):
        self.s, self.src = state, source
        self.ends: list[float] = []  # wall time at which chunk i ended
        self.connected = asyncio.Event()

    def wall(self, ms: float) -> float:
        """Map a position in the audio stream to wall time."""
        c = self.s.cfg.chunk_ms
        i = min(int(ms // c), len(self.ends) - 1)
        return self.ends[i] - c / 1000 + (ms - i * c) / 1000

    async def run(self):
        while True:
            try:
                await self._session()
            except (websockets.WebSocketException, OSError) as e:
                self.s.trace.log("stt_reconnect", error=str(e)[:200])
                self.s.note(f"STT reconnect: {e}")
                await asyncio.sleep(0.5)

    async def _session(self):
        c = self.s.cfg
        key = os.environ.get("ASSEMBLYAI_API_KEY")
        if not key:
            raise SystemExit("ASSEMBLYAI_API_KEY is missing from .env")
        q = urlencode({"speech_model": c.stt_model, "mode": c.stt_mode, "sample_rate": RATE, "encoding": "pcm_s16le",
                       "min_turn_silence": c.min_turn_silence_ms, "max_turn_silence": c.max_turn_silence_ms, "language_codes": '["en"]'})
        self.ends = []
        async with websockets.connect(f"{c.stt_url}?{q}", additional_headers={"Authorization": key}) as ws:
            pump = asyncio.create_task(self._pump(ws))
            try:
                async for raw in ws:
                    self._message(json.loads(raw))
            finally:
                pump.cancel()
                self.connected.clear()
                # Without Terminate the old session lingers and blocks the next connection.
                try:
                    await asyncio.shield(ws.send('{"type":"Terminate"}'))
                except websockets.ConnectionClosed:
                    pass

    async def _pump(self, ws):
        vad = Vad(self.s.cfg)
        async for end, data in self.src.chunks():
            self.ends.append(end)
            await ws.send(data)
            if vad.ended(data, self.s.partial if self.s.final is None else ""):
                self.s.trace.log("local_endpoint")
                await ws.send('{"type":"ForceEndpoint"}')

    def _message(self, m):
        s = self.s
        if m["type"] == "Begin":
            s.trace.log("stt_begin", config=m.get("configuration"))
            self.connected.set()
        elif m["type"] == "Error" or "error" in m:
            s.trace.log("stt_error", message=str(m)[:300])
            s.note(f"STT error: {m}")
        elif m["type"] == "Turn" and words(m["transcript"]):
            if m["turn_order"] != s.turn:
                s.turn, s.final, s.partial = m["turn_order"], None, ""
                s.trace.log("turn_start", turn=s.turn)
            if s.final is not None:
                return
            text = m["transcript"]
            if m["end_of_turn"]:
                s.last_word_end = self.wall(m["words"][-1]["end"])
                s.trace.log("last_word_end", t=s.last_word_end)
                s.trace.log("end_of_turn", text=text, words=[[w["text"], w["start"], w["end"]] for w in m["words"]])
                s.partial = s.final = text
                s.ms = {"eot": (now() - s.last_word_end) * 1000}
            elif text == s.partial:
                return
            else:
                s.partial = text
                s.trace.log("partial", text=text)
            s.wake.set()
