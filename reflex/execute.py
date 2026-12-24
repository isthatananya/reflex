"""Loop 4. Holds speculative commands at the gate, re-checks every target in the live DOM, dispatches over CDP."""
import json

from .state import Command, State, now


async def dispatch(s: State, b, cmd: Command, x=None, y=None, **extra):
    """Send one command. Shared with the baseline so both modes act through identical code."""
    hit = await b.js(f"__rx.probe({x},{y},{json.dumps(s.expect)})") if x is not None else {}
    s.seq_before_action = s.change_seq
    t = now()
    if cmd.op == "CLICK":
        await b.click(x, y)
    elif cmd.op == "TYPE":
        await b.type_at(x, y, cmd.args[-1])
    elif cmd.op == "KEY":
        await b.key(cmd.args[0])
    elif cmd.op == "SCROLL":
        await b.scroll(cmd.args[0].lower(), cmd.args[1])
    s.trace.log("action_dispatched", t=t, op=cmd.op, raw=cmd.raw, gen=cmd.gen, x=x, y=y, target=hit.get("id"), hit=hit.get("hit"), **extra)
    s.history.append(cmd.raw)
    if s.last_word_end and "voice_to_action" not in s.ms:
        s.ms["voice_to_action"] = (t - s.last_word_end) * 1000
    s.note(f"{cmd.raw}  at {x:.0f},{y:.0f}" if x is not None else cmd.raw)
    if x is not None and not s.cfg.headless:
        await b.js(f"__rx.ping({x},{y})")


class Executor:
    def __init__(self, state: State, browser, infer):
        self.s, self.b, self.infer = state, browser, infer

    async def run(self):
        s = self.s
        while True:
            cmd = await s.queue.get()
            while cmd.gen == s.gen and s.committed != cmd.gen:
                await s.gate.wait()
            if cmd.gen != s.gen:
                if cmd.op != "END":
                    s.trace.log("command_discarded", gen=cmd.gen, raw=cmd.raw)
                continue
            if cmd.op == "DONE":
                self.infer.end("done")
            elif cmd.op == "END":
                self.infer.again("continue")
            else:
                await self._act(cmd)

    async def _act(self, cmd: Command):
        s = self.s
        s.trace.log("command_committed", gen=cmd.gen, raw=cmd.raw, made_from=cmd.transcript)
        if cmd.op not in ("CLICK", "TYPE"):
            return await dispatch(s, self.b, cmd)
        if s.cfg.coords:
            k = s.cfg.width / s.cfg.model_width
            return await dispatch(s, self.b, cmd, cmd.args[0] * k, cmd.args[1] * k)
        r = await self.b.js(f"__rx.resolve({cmd.args[0]})")
        if cmd.gen != s.gen:  # superseded while we were looking
            return
        if not r["ok"]:
            s.trace.log("stale_drop", gen=cmd.gen, raw=cmd.raw, why=r["why"], made_on=cmd.table_version, now_on=s.table.version)
            s.note(f"stale drop: {cmd.raw} ({r['why']})")
            return self.infer.again("stale_drop")
        await dispatch(s, self.b, cmd, r["x"], r["y"], made_on=cmd.table_version, now_on=s.table.version)
