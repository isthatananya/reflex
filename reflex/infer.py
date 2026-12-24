"""Loop 3. At most one request in flight. Speculates on partial transcripts, streams commands as they complete."""
import asyncio
from dataclasses import dataclass

import httpx

from .grammar import label_match, parse, revises, same, words
from .prompt import messages
from .providers import ModelError
from .state import Command, State, now


@dataclass
class Gen:
    id: int
    turn: int
    transcript: str
    task: asyncio.Task | None = None
    finished: bool = False
    failed: bool = False


class Infer:
    def __init__(self, state: State, model):
        self.s, self.m = state, model
        self.cur: Gen | None = None
        self.turn = state.turn  # turn the current instruction belongs to
        self.active = False
        self.steps = 0

    async def run(self):
        try:
            while True:
                await self.s.wake.wait()
                self.s.wake.clear()
                self._step()
        finally:
            self._cancel("shutdown")

    def _step(self):
        s = self.s
        if s.turn != self.turn:
            if s.final is None and len(words(s.partial)) < s.cfg.min_spec_words:
                return
            # New speech replaces whatever was still running.
            self._cancel("new_turn")
            self.turn, self.active, self.steps = s.turn, True, 0
            s.history = []
            s.idle.clear()
        if not self.active:
            return
        cur = self.cur
        if s.final is not None:
            if s.committed == s.gen and cur:
                return  # already running on the final transcript
            if cur and not cur.failed and same(cur.transcript, s.final):
                self._commit()
            else:
                self._cancel("final_differs")
                self._start(s.final, "final")
                self._commit()
        elif s.cfg.speculation and len(words(s.partial)) >= s.cfg.min_spec_words:
            if cur is None or cur.finished:
                if cur is None or not same(cur.transcript, s.partial):
                    self._start(s.partial, "speculative")
            elif revises(cur.transcript, s.partial):
                self._cancel("revised")
                self._start(s.partial, "speculative")

    def _commit(self):
        self.s.committed = self.s.gen
        self.s.trace.log("commit", gen=self.s.gen)
        self.s.pulse()

    def _cancel(self, why: str):
        g, self.cur = self.cur, None
        if g and not g.finished:
            g.task.cancel()
            self.s.trace.log("cancel", gen=g.id, why=why)
        self.s.gen += 1  # anything already queued is now stale
        self.s.pulse()

    def _start(self, transcript: str, why: str, settle: bool = False):
        s = self.s
        s.gen += 1
        self.steps += 1
        g = self.cur = Gen(s.gen, s.turn, transcript)
        g.task = asyncio.create_task(self._request(g, why, settle))
        s.pulse()

    def again(self, why: str):
        """Follow-up inference on the final transcript and the current page."""
        s = self.s
        self._cancel(why)
        if self.steps >= s.cfg.max_steps:
            return self.end("step_limit")
        self._start(s.final, why, settle=True)
        self._commit()

    def end(self, why: str):
        self.active = False
        self._cancel("done")
        self.s.finish(why)

    async def _settle(self):
        """Give the page a moment to react, then make sure the frame we send is newer than the reaction."""
        s, t = self.s, now()
        limit = t + s.cfg.settle_ms / 1000
        while s.change_seq == s.seq_before_action and now() < limit:
            await asyncio.sleep(0.01)
        t = now()
        while (s.ready is None or s.ready.t < t) and now() < t + 0.15:
            await asyncio.sleep(0.01)

    async def _request(self, g: Gen, why: str, settle: bool):
        s, c = self.s, self.s.cfg
        try:
            if settle:
                await self._settle()
            while s.ready is None:
                await asyncio.sleep(0.01)
            f, table, t0 = s.ready, s.table, now()
            # Coordinate mode has no element table, so it always needs the screenshot.
            image = c.coords or c.image == "always" or (c.image == "fallback" and not label_match(table.elements, g.transcript))
            s.consumed += image
            s.calls += 1
            s.trace.log("infer_start", gen=g.id, why=why, transcript=g.transcript, frame=f.id,
                        frame_age_ms=round((t0 - f.t) * 1000, 1), table=table.version, image=image)
            msg = messages(c.coords, table, f"data:image/jpeg;base64,{f.b64}" if image else None, (c.model_width, c.model_height),
                           g.transcript, s.history, s.previous)
            buf, usage, first, n = "", {}, True, 0

            def push(line):
                nonlocal n
                cmd = parse(line, c.coords)
                if cmd is None:
                    if line.strip():
                        s.trace.log("unparsed", gen=g.id, line=line[:200])
                    return
                cmd.gen, cmd.table_version, cmd.frame_id, cmd.transcript = g.id, table.version, f.id, g.transcript
                if not n:
                    s.trace.log("first_command", gen=g.id)
                    s.ms["infer"] = (now() - t0) * 1000
                n += 1
                s.queue.put_nowait(cmd)

            async for tok in self.m.stream(msg, usage):
                if first:
                    s.trace.log("first_token", gen=g.id)
                    first = False
                buf += tok
                *lines, buf = buf.split("\n")
                for line in lines:
                    push(line)
            push(buf)
            s.trace.log("infer_end", gen=g.id, commands=n, prompt_tokens=usage.get("prompt_tokens"), completion_tokens=usage.get("completion_tokens"),
                        cached_tokens=(usage.get("prompt_tokens_details") or {}).get("cached_tokens"))
            s.queue.put_nowait(Command("END", (), "END", gen=g.id))
        except (ModelError, httpx.HTTPError) as e:
            g.failed = True
            s.trace.log("infer_error", gen=g.id, error=repr(e)[:300])
            s.note(f"model error: {e!r}"[:100])
            if g.id == s.gen == s.committed:
                g.finished = True
                await asyncio.sleep(0.2)
                return self.again("model_error")
        g.finished = True
        s.wake.set()  # a newer partial may be waiting for the slot
