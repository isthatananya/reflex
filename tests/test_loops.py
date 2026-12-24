"""Infer and execute against a real headless page with a scripted model. No network."""
import asyncio
import contextlib

import pytest

from reflex.browser import Browser, serve
from reflex.config import Config
from reflex.execute import Executor
from reflex.infer import Infer
from reflex.observe import Observer
from reflex.state import State


class FakeModel:
    """reply(transcript, elements_text, call_number) -> str"""

    def __init__(self, reply, delay=0.05):
        self.reply, self.delay, self.seen = reply, delay, []

    async def stream(self, msg, usage):
        top, tail = msg[1]["content"][0]["text"], msg[1]["content"][2]["text"]
        self.seen.append(tail.split("Instruction: ")[1])
        out = self.reply(self.seen[-1], top, len(self.seen))
        await asyncio.sleep(self.delay)
        for ch in out:
            yield ch


def eid(top, label):
    return next(x.split(" |")[0] for x in top.splitlines() if f"| {label}" in x)


@contextlib.asynccontextmanager
async def rig(page, model, **cfg):
    c = Config(headless=True, **cfg)
    srv, base = serve()
    async with Browser(c) as b:
        s = State(c)
        o, inf = Observer(s, b), Infer(s, model)
        await o.start()
        await b.page.goto(f"{base}/{page}")
        tasks = [asyncio.create_task(x) for x in (o.run(), inf.run(), Executor(s, b, inf).run())]
        await asyncio.sleep(0.4)
        yield s, b
        for t in tasks:
            t.cancel()
        errors = [r for r in await asyncio.gather(*tasks, return_exceptions=True) if isinstance(r, Exception)]
        assert not errors, errors
    srv.shutdown()


def hear(s, text, final=False, turn=0):
    if s.turn != turn:
        s.turn, s.final = turn, None
    s.partial = text
    if final:
        s.final = text
    s.wake.set()


def evs(s, name):
    return [e for e in s.trace.events if e["ev"] == name]


async def test_speculative_command_waits_for_end_of_turn():
    m = FakeModel(lambda t, top, n: f"CLICK {eid(top, 'Submit')}\nDONE")
    async with rig("form.html", m) as (s, b):
        hear(s, "click the submit button")
        await asyncio.sleep(0.4)
        assert not evs(s, "action_dispatched") and len(m.seen) == 1
        hear(s, "Click the submit button.", final=True)
        await asyncio.wait_for(s.idle.wait(), 3)
        assert await b.js("!!S.submitted") and len(m.seen) == 1


async def test_correction_drops_the_speculative_batch():
    m = FakeModel(lambda t, top, n: f"CLICK {eid(top, 'Blue' if 'blue' in t else 'Red')}\nDONE")
    async with rig("list.html", m) as (s, b):
        hear(s, "click the red")
        await asyncio.sleep(0.3)
        hear(s, "click the red no the blue button", final=True)
        await asyncio.sleep(0.05)
        await asyncio.wait_for(s.idle.wait(), 3)
        assert await b.js("S.clicks") == ["blue"]
        assert evs(s, "command_discarded")


async def test_revision_cancels_the_request_in_flight():
    m = FakeModel(lambda t, top, n: f"CLICK {eid(top, 'Red')}\nDONE", delay=0.3)
    async with rig("list.html", m) as (s, b):
        hear(s, "click the bread")
        await asyncio.sleep(0.1)
        hear(s, "click the red button")
        await asyncio.sleep(0.02)
        assert evs(s, "cancel")[0]["why"] == "revised"
        hear(s, "click the red button", final=True)
        await asyncio.wait_for(s.idle.wait(), 3)
        assert await b.js("S.clicks") == ["red"]


async def test_moved_element_is_clicked_where_it_is_now():
    m = FakeModel(lambda t, top, n: f"CLICK {eid(top, 'Approve')}\nDONE", delay=0.6)
    async with rig("drift.html?delay=700", m) as (s, b):
        hear(s, "click the approve button", final=True)
        await asyncio.sleep(0.05)
        await asyncio.wait_for(s.idle.wait(), 3)
        assert await b.js("S.clicks") == ["approve"]
        a = evs(s, "action_dispatched")[0]
        assert a["now_on"] > a["made_on"]


async def test_vanished_element_is_dropped_and_reinferred():
    m = FakeModel(lambda t, top, n: f"CLICK {eid(top, 'Delete Milk')}\nDONE" if n == 1 else "DONE")
    async with rig("list.html", m) as (s, b):
        hear(s, "delete the milk")
        await asyncio.sleep(0.3)
        await b.js("document.querySelector('#row-milk').remove()")
        hear(s, "delete the milk", final=True)
        await asyncio.sleep(0.05)
        await asyncio.wait_for(s.idle.wait(), 3)
        assert evs(s, "stale_drop")[0]["why"] == "gone" and len(m.seen) == 2
        assert not evs(s, "action_dispatched")


async def test_multi_step_continues_after_the_dialog_opens():
    def reply(t, top, n):
        return f"CLICK {eid(top, 'Open settings')}" if "Save" not in top else f"CLICK {eid(top, 'Notifications')}\nCLICK {eid(top, 'Save')}\nDONE"
    async with rig("modal.html", FakeModel(reply)) as (s, b):
        hear(s, "open settings turn on notifications and save", final=True)
        await asyncio.sleep(0.05)
        await asyncio.wait_for(s.idle.wait(), 4)
        assert await b.js("S.saved") == {"notify": True, "sound": False}


async def test_new_speech_replaces_a_running_instruction():
    m = FakeModel(lambda t, top, n: f"CLICK {eid(top, 'Green' if 'green' in t else 'Red')}\nDONE", delay=0.4)
    async with rig("list.html", m) as (s, b):
        hear(s, "click the red button", final=True)
        await asyncio.sleep(0.1)
        hear(s, "click the green button", final=True, turn=1)
        await asyncio.sleep(0.05)
        await asyncio.wait_for(s.idle.wait(), 3)
        assert await b.js("S.clicks") == ["green"]


async def test_hybrid_sends_the_image_only_without_a_label_match():
    m = FakeModel(lambda t, top, n: "DONE")
    async with rig("list.html", m, image="fallback") as (s, b):
        hear(s, "click the red button", final=True)
        await asyncio.sleep(0.3)
        hear(s, "press the colour of the sky", final=True, turn=1)
        await asyncio.sleep(0.3)
        assert [e["image"] for e in evs(s, "infer_start")] == [False, True]


async def test_coordinate_mode_always_gets_the_image():
    m = FakeModel(lambda t, top, n: "DONE")
    async with rig("list.html", m, coords=True) as (s, b):
        hear(s, "click the red button", final=True)
        await asyncio.sleep(0.3)
        assert [e["image"] for e in evs(s, "infer_start")] == [True]


async def test_no_calls_while_idle():
    m = FakeModel(lambda *a: "DONE")
    async with rig("form.html", m) as (s, b):
        await asyncio.sleep(1)
        assert not m.seen and s.captured > 10
