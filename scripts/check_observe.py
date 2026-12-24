"""Phase 0 check: frames flow, the box drops stale ones, the element table updates."""
import asyncio
from reflex.browser import Browser, serve
from reflex.config import Config
from reflex.observe import Observer
from reflex.state import State


async def main():
    cfg = Config(headless=True)
    srv, base = serve()
    async with Browser(cfg) as b:
        s = State(cfg)
        o = Observer(s, b)
        await o.start()
        t = asyncio.create_task(o.run())
        for p in ("form", "list", "modal", "scroll", "drift"):
            c0, d0 = s.captured, s.dropped
            await b.page.goto(f"{base}/{p}.html")
            await asyncio.sleep(3)
            n = s.captured - c0
            print(f"{p:7} {n / 3:5.1f} fps  overwritten unread {s.dropped - d0}/{n}  table v{s.table.version}")
            for e in s.table.elements:
                print("   ", e)
        t.cancel()
    srv.shutdown()

asyncio.run(main())
