"""Live agent. python -m reflex [--page form] [--mode reflex|baseline] [--clip clips/submit.wav]"""
import argparse
import asyncio
import time

from .baseline import Baseline
from .browser import Browser, serve
from .config import Config
from .execute import Executor
from .hud import hud
from .infer import Infer
from .listen import ClipSource, Listener, MicSource
from .observe import Observer
from .providers import Model
from .state import State, Trace


async def autosave(trace):
    """Live runs often end with the window being closed, so do not rely on a clean exit."""
    while True:
        await asyncio.sleep(1)
        trace.flush()


async def main(a):
    cfg = Config(headless=a.headless)
    srv, base = serve()
    trace = Trace(cfg.trace_dir / f"live-{time.strftime('%Y%m%d-%H%M%S')}.jsonl", mode=a.mode, model=cfg.model)
    s, model = State(cfg, trace), Model(cfg)
    src = ClipSource(cfg) if a.clip else MicSource(cfg)
    try:
        async with Browser(cfg) as b:
            obs, listener = Observer(s, b), Listener(s, src)
            await asyncio.gather(obs.start(), model.warm())
            await b.page.goto(a.url or f"{base}/{a.page}.html")
            loops = [obs.run(), listener.run(), autosave(trace)]
            if a.mode == "reflex":
                inf = Infer(s, model)
                loops += [inf.run(), Executor(s, b, inf).run()]
            else:
                loops.append(Baseline(s, b).run())
            if not a.no_hud:
                loops.append(hud(s, a.mode))
            tasks = [asyncio.create_task(x) for x in loops]
            try:
                if a.clip:
                    await asyncio.wait_for(listener.connected.wait(), 30)
                    t0 = await src.play(a.clip)
                    await asyncio.sleep(src.speech_seconds(a.clip) + 1.5)
                    await asyncio.wait_for(s.idle.wait(), 30)
                    await asyncio.sleep(0.5)
                    print("page state:", await b.js("JSON.stringify(S)"))
                    act = next((e for e in trace.events if e["ev"] == "action_dispatched"), None)
                    if act:
                        print(f"voice to first action: {(act['t'] - t0 - src.speech_seconds(a.clip)) * 1000:.0f} ms after the audio ends")
                else:
                    await asyncio.gather(*tasks)
            finally:
                for t in tasks:
                    t.cancel()
                for r in await asyncio.gather(*tasks, return_exceptions=True):
                    if isinstance(r, Exception):
                        print("loop failed:", repr(r))
    finally:
        await model.close()
        trace.close()
        srv.shutdown()


p = argparse.ArgumentParser(prog="reflex")
p.add_argument("--page", default="form", choices=["form", "list", "modal", "scroll", "drift"])
p.add_argument("--url", help="any other page to drive")
p.add_argument("--mode", default="reflex", choices=["reflex", "baseline"])
p.add_argument("--clip", help="play a wav instead of using the microphone")
p.add_argument("--headless", action="store_true")
p.add_argument("--no-hud", action="store_true")
if __name__ == "__main__":
    try:
        asyncio.run(main(p.parse_args()))
    except KeyboardInterrupt:
        pass
