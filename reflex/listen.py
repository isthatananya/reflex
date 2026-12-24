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
    """Local silence detector. Runs on the audio itself, so it costs no network round trip."""

    # A pause after one of these is hesitation or a correction, not the end of the instruction.
    OPEN = {"no", "wait", "actually", "sorry", "and", "then", "the", "a", "an", "to", "in", "or", "as", "with", "i", "mean"}

    def __init__(self, cfg):
        self.cfg, self.floor, self.loud, self.silent = cfg, 100.0, 0, 0
        self.speaking = self.flushed = False

    def feed(self, data: bytes, text: str) -> str | None:
        """Returns "voice" when speech starts, "flush" after a short pause, "end" after a long one."""
        c = self.cfg
        a = np.frombuffer(data, dtype=np.int16).astype(np.float32)
        rms = float(np.sqrt((a * a).mean()))
        if rms > max(200.0, 3 * self.floor):
            self.loud, self.silent, self.flushed = self.loud + 1, 0, False
            if self.loud == 2:  # 100 ms of sound, not a click
                self.speaking = True
                return "voice"
            return None
        self.floor = 0.95 * self.floor + 0.05 * max(rms, 20.0)
        self.loud, self.silent = 0, self.silent + 1
        if not self.speaking:
            return None
        quiet = self.silent * c.chunk_ms
        if quiet >= c.flush_ms and not self.flushed:
            self.flushed = True
            return "flush"
        w = words(text)
        if quiet >= c.endpoint_ms * (2 if w and w[-1] in self.OPEN else 1):
            self.speaking = False
            return "end"
        return None


class Listener:
    def __init__(self, state: State, source):
        self.s, self.src = state, source
        self.ends: list[float] = []  # wall time at which chunk i ended
        self.connected = asyncio.Event()
        self.flushed = False
        self._clear()

    def _clear(self):
        self.segs, self.live = [], ""  # finished recognizer segments and the one still changing
        self.quiet, self.pending = False, 0.0
        self.settled = True  # no new speech since the last flush was answered

    @property
    def text(self) -> str:
        return " ".join([*self.segs, self.live]).strip()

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
        async with websockets.connect(f"{c.stt_url}?{q}", additional_headers={"Authorization": key}, open_timeout=4) as ws:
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
        self._clear()
        async for end, data in self.src.chunks():
            self.ends.append(end)
            await ws.send(data)
            if self._silence(vad.feed(data, self.text)):
                await ws.send('{"type":"ForceEndpoint"}')

    def _silence(self, ev: str | None) -> bool:
        """Handle a detector event. True means the recognizer should be asked for its text."""
        if ev == "voice":
            self.quiet = self.flushed = self.settled = False
        elif ev == "flush":
            # Get the text now; whether the turn is over is decided by the longer local timer.
            self.pending, self.flushed = now(), True
        elif ev == "end":
            self.quiet = True
            self.s.trace.log("local_endpoint")
        self._maybe_end()
        return ev == "flush"

    def _maybe_end(self):
        """The turn ends when the speaker has been quiet long enough and all requested text is in."""
        if not self.quiet or not self.segs or self.live or (self.pending and now() - self.pending < 1.0):
            return
        s, text = self.s, self.text
        s.trace.log("end_of_turn", text=text)
        s.partial = s.final = text
        if s.last_word_end:
            s.ms = {"eot": (now() - s.last_word_end) * 1000}
        self._clear()
        s.wake.set()

    def _message(self, m):
        s = self.s
        if m["type"] == "Begin":
            s.trace.log("stt_begin", config=m.get("configuration"))
            self.connected.set()
        elif m["type"] == "Error" or "error" in m:
            s.trace.log("stt_error", message=str(m)[:300])
            s.note(f"STT error: {m}")
        elif m["type"] == "Turn":
            if self.settled:
                # The recognizer can emit a leftover fragment after a forced endpoint, with no speech behind it.
                if words(m["transcript"]):
                    s.trace.log("stt_ghost", text=m["transcript"])
                return
            if m["end_of_turn"]:
                self.pending = 0.0
                self.settled = self.flushed
            if not words(m["transcript"]):
                return
            if s.final is not None or not self.text:
                s.turn, s.final, s.partial = s.turn + 1, None, ""
                s.trace.log("turn_start", turn=s.turn)
            if m["end_of_turn"]:
                self.segs.append(m["transcript"])
                self.live = ""
                s.last_word_end = self.wall(m["words"][-1]["end"])
                s.trace.log("last_word_end", t=s.last_word_end)
                s.trace.log("segment", text=m["transcript"], words=[[w["text"], w["start"], w["end"]] for w in m["words"]])
            else:
                self.live = m["transcript"]
            if self.text != s.partial:
                s.partial = self.text
                s.trace.log("partial", text=s.partial)
                s.wake.set()
            self._maybe_end()
