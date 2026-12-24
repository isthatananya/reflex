import asyncio

from rich.console import Group
from rich.live import Live
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from .state import State, now


def render(s: State, mode: str, width: int = 100) -> Panel:
    t = Table.grid(padding=(0, 2))
    ms = lambda k: f"{s.ms[k]:.0f} ms" if k in s.ms else "-"
    age = f"{(now() - s.ready.t) * 1000:.0f} ms" if s.ready else "-"
    status = "idle" if s.idle.is_set() else ("acting" if s.final else "listening")
    for k, v in (("status", status), ("partial", s.partial), ("final", s.final or ""), ("generation", f"{s.gen} (committed {s.committed})"),
                 ("frames", f"{s.captured} captured, {s.consumed} sent to model, newest is {age} old"),
                 ("elements", f"{len(s.table.elements)} on table v{s.table.version}"), ("model calls", str(s.calls)),
                 ("end of turn", ms("eot")), ("first command", ms("infer")), ("voice to action" if s.audio_end else "voice to action (est.)", ms("voice_to_action"))):
        t.add_row(Text(k, style="dim"), Text(v))
    return Panel(Group(t, Text(""), *(Text(x) for x in s.log_lines)), title=Text(f"Reflex, {mode} mode" if mode != "reflex" else "Reflex"), width=width)


async def hud(s: State, mode: str, width: int = 100):
    with Live(render(s, mode, width), refresh_per_second=10) as live:
        while True:
            await asyncio.sleep(0.1)
            live.update(render(s, mode, width))
