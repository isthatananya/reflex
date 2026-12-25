"""Shared state for the four loops. Single event loop, so plain attributes are enough."""
import asyncio
import json
import time
from dataclasses import dataclass, field

_WALL0, _PERF0 = time.time(), time.perf_counter()


def now() -> float:
    """Wall-clock seconds with perf_counter resolution (time.time is coarse on Windows)."""
    return _WALL0 + time.perf_counter() - _PERF0


class Trace:
    """Append-only JSONL. Buffered; written by flush() so logging never blocks a loop."""

    def __init__(self, path=None, **tags):
        self.path, self.tags, self.events, self.saved = path, tags, [], 0

    def log(self, ev: str, **kw) -> dict:
        e = {"t": kw.pop("t", None) or now(), "ev": ev, **kw}
        self.events.append(e)
        return e

    def flush(self):
        if not self.path:
            return
        new = not self.saved
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.path, "w" if new else "a", encoding="utf-8") as f:
            if new:
                f.write(json.dumps({"ev": "meta", **self.tags}) + "\n")
            f.writelines(json.dumps(e) + "\n" for e in self.events[self.saved:])
        self.saved = len(self.events)

    close = flush


@dataclass
class Frame:
    id: int
    t: float
    jpeg_b64: str


@dataclass
class Ready:
    """Latest frame already downscaled and encoded for the model."""
    id: int
    t: float
    b64: str


@dataclass
class Table:
    version: int = 0
    url: str = ""
    scroll_y: int = 0
    max_scroll: int = 0
    elements: list = field(default_factory=list)


@dataclass
class Command:
    op: str
    args: tuple
    raw: str
    gen: int = 0
    table_version: int = 0
    frame_id: int = 0
    transcript: str = ""


class State:
    def __init__(self, cfg, trace=None):
        self.cfg, self.trace = cfg, trace or Trace()
        self.expect = None  # CSS selector of acceptable targets, set by the benchmark
        # observe
        self.box: Frame | None = None
        self.box_event = asyncio.Event()
        self.ready: Ready | None = None
        self.table = Table()
        self.change_seq = 0  # bumped on every material change
        self.changed = asyncio.Event()
        self.captured = self.dropped = self.consumed = 0
        # listen
        self.turn = -1
        self.partial = ""
        self.final: str | None = None
        self.last_word_end: float | None = None
        self.audio_end: float | None = None  # true end of speech, known only when playing a clip
        self.previous = ""  # last completed instruction, context for follow-ups
        self.wake = asyncio.Event()
        # infer and execute
        self.gen = 0  # newest generation; anything older is stale
        self.committed = -1  # generation allowed to act
        self.gate = asyncio.Event()  # pulsed whenever gen or committed changes
        self.queue: asyncio.Queue = asyncio.Queue()
        self.seq_before_action = 0
        self.history: list[str] = []
        self.idle = asyncio.Event()
        self.idle.set()
        self.ms: dict[str, float] = {}
        self.calls = 0
        self.log_lines: list[str] = []

    def reset(self, trace, expect=None):
        """Fresh trial on the same sockets and browser. Turn and generation counters keep rising."""
        self.trace, self.expect = trace, expect
        self.captured = self.dropped = self.consumed = self.calls = 0
        self.partial, self.final, self.last_word_end, self.previous = "", None, None, ""
        self.history, self.ms, self.log_lines = [], {}, []
        self.gen += 1
        self.pulse()
        self.wake.clear()
        self.idle.set()

    @property
    def speech_end(self) -> float | None:
        """The recognizer's estimate runs late, so prefer the clip's real end when there is one."""
        return self.audio_end or self.last_word_end

    def finish(self, why: str):
        self.trace.log("intent_done", why=why, actions=list(self.history))
        self.note(f"done ({why})")
        self.previous = self.final or self.partial
        self.idle.set()

    def note(self, line: str):
        self.log_lines = (self.log_lines + [line])[-8:]

    def pulse(self):
        self.gate.set()
        self.gate = asyncio.Event()
