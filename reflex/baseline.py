"""Traditional loop on the same model: wait, screenshot, call, parse, act, repeat."""
import httpx

from .grammar import parse
from .prompt import messages
from .providers import Model, ModelError
from .state import State, Table, now
from .execute import dispatch


class Baseline:
    def __init__(self, state: State, browser):
        self.s, self.b, self.turn = state, browser, state.turn

    async def run(self):
        while True:
            await self.s.wake.wait()
            self.s.wake.clear()
            if self.s.final is not None and self.s.turn != self.turn:
                self.turn = self.s.turn
                await self._instruction(self.s.final)

    async def _instruction(self, text: str):
        s, c = self.s, self.s.cfg
        s.idle.clear()
        s.history = []
        for step in range(c.max_steps):
            t0 = now()
            png = (await self.b.cdp.send("Page.captureScreenshot", {"format": "png"}))["data"]
            t1 = now()
            pos = await self.b.js("({y: Math.round(scrollY), max: Math.max(0, document.documentElement.scrollHeight - innerHeight)})")
            s.trace.log("screenshot", ms=round((t1 - t0) * 1000, 1), kb=len(png) * 3 // 4096)
            msg = messages(True, Table(scroll_y=pos["y"], max_scroll=pos["max"]), f"data:image/png;base64,{png}",
                           (c.width, c.height), text, s.history, s.previous)
            s.calls += 1
            s.trace.log("infer_start", gen=step, why="step", transcript=text, frame_age_ms=round((now() - t1) * 1000, 1))
            t2, m = now(), Model(c)
            try:
                reply, usage = await m.complete(msg)
            except (ModelError, httpx.HTTPError) as e:
                s.trace.log("infer_error", gen=step, error=repr(e)[:300])
                continue
            finally:
                await m.close()
            s.trace.log("infer_end", gen=step, prompt_tokens=usage.get("prompt_tokens"), completion_tokens=usage.get("completion_tokens"),
                        cached_tokens=(usage.get("prompt_tokens_details") or {}).get("cached_tokens"))
            s.ms["infer"] = (now() - t2) * 1000
            for line in reply.splitlines():
                cmd = parse(line, coords=True)
                if cmd is None:
                    if line.strip():
                        s.trace.log("unparsed", gen=step, line=line[:200])
                elif cmd.op == "DONE":
                    return s.finish("done")
                else:
                    cmd.gen = step
                    xy = cmd.args[:2] if cmd.op in ("CLICK", "TYPE") else ()
                    await dispatch(s, self.b, cmd, *xy)
        s.finish("step_limit")
