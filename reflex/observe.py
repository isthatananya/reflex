"""Loop 1. Frames go into a one-slot box and the newest always wins, so a slow model never builds a queue."""
import asyncio
import base64
import io
import json

import numpy as np
from PIL import Image

from .state import Frame, Ready, State, Table, now


def encode(jpeg_b64: str, size: tuple[int, int], quality: int) -> tuple[str, np.ndarray]:
    im = Image.open(io.BytesIO(base64.b64decode(jpeg_b64)))
    small = im.convert("RGB").resize(size, Image.BILINEAR)
    buf = io.BytesIO()
    small.save(buf, "JPEG", quality=quality)
    thumb = np.asarray(small.convert("L").resize((32, 32), Image.BOX), dtype=np.float32) / 255
    return base64.b64encode(buf.getvalue()).decode(), thumb


class Observer:
    def __init__(self, state: State, browser):
        self.s, self.b = state, browser
        self._acks = set()
        self._thumb = None

    async def start(self):
        await self.attach()
        await self.start_cast()

    async def attach(self):
        self.b.cdp.on("Page.screencastFrame", self._frame)
        self.b.cdp.on("Runtime.bindingCalled", self._table)

    async def stop_cast(self):
        await self.b.cdp.send("Page.stopScreencast")

    async def start_cast(self):
        c = self.s.cfg
        self.s.box = self.s.ready = None
        await self.b.cdp.send("Page.startScreencast", {
            "format": "jpeg", "quality": 80, "maxWidth": c.width, "maxHeight": c.height, "everyNthFrame": 2})  # 60 Hz compositor, 30 fps stream

    def _frame(self, p):
        t = asyncio.ensure_future(self.b.cdp.send("Page.screencastFrameAck", {"sessionId": p["sessionId"]}))
        self._acks.add(t)
        t.add_done_callback(lambda t: (self._acks.discard(t), t.cancelled() or t.exception()))
        s = self.s
        s.captured += 1
        if s.box is not None:
            s.dropped += 1
            s.trace.log("frame_dropped", frame=s.box.id)
        s.box = Frame(s.captured, now(), p["data"])
        s.trace.log("frame_captured", frame=s.captured)
        s.box_event.set()

    def _table(self, p):
        if p["name"] != "rxPush":
            return
        m, s = json.loads(p["payload"]), self.s
        s.table = Table(s.table.version + 1, m["url"], m["scrollY"], m["maxScroll"], m["elements"])
        s.trace.log("table", version=s.table.version, n=len(s.table.elements))
        self._changed("table")

    def _changed(self, why: str):
        self.s.change_seq += 1
        self.s.trace.log("material_change", why=why)
        self.s.changed.set()
        self.s.changed = asyncio.Event()

    async def run(self):
        """Encoder: takes the newest frame and keeps a model-ready copy waiting."""
        s, c = self.s, self.s.cfg
        while True:
            await s.box_event.wait()
            s.box_event.clear()
            f, s.box = s.box, None
            if f is None:
                continue
            b64, thumb = await asyncio.to_thread(encode, f.jpeg_b64, (c.model_width, c.model_height), c.jpeg_quality)
            s.ready = Ready(f.id, f.t, b64)
            if self._thumb is None or float(np.abs(thumb - self._thumb).mean()) > c.change_threshold:
                self._thumb = thumb
                self._changed("pixels")
