"""Probe candidate models: 5 labelled calls each with element ids, 5 with coordinates.

usage: python scripts/probe_models.py [provider:model ...]
"""
import asyncio
import base64
import os
import statistics as st
import sys

from rich.console import Console
from rich.table import Table as RichTable

from reflex.browser import Browser, serve
from reflex.config import Config
from reflex.grammar import parse
from reflex.observe import Observer
from reflex.prompt import messages
from reflex.providers import PROVIDERS, Model, ModelError
from reflex.state import State, now

CANDIDATES = ["openrouter:google/gemini-3.5-flash-lite", "openrouter:google/gemini-3.8-flash",
              "fireworks:accounts/fireworks/models/qwen4-max"]
# page, instruction, expected first op, expected element id attribute (or argument), typed text
CASES = [("form", "click the submit button", "CLICK", "#submit", None),
         ("list", "click the red, no, the blue button", "CLICK", "#blue", None),
         ("form", "choose Japan as the country", "TYPE", "#country", "Japan"),
         ("list", "delete the eggs", "CLICK", "#row-eggs button", None),
         ("scroll", "scroll down", "SCROLL", None, None)]


async def shots():
    cfg, out = Config(headless=True), []
    srv, base = serve()
    async with Browser(cfg) as b:
        s = State(cfg)
        o = Observer(s, b)
        await o.start()
        t = asyncio.create_task(o.run())
        for page, say, op, sel, text in CASES:
            await b.page.goto(f"{base}/{page}.html")
            await asyncio.sleep(0.5)
            box = await b.js(f"(()=>{{const e=document.querySelector({sel!r});const r=e.getBoundingClientRect();return [e.dataset.agentId,r.x,r.y,r.right,r.bottom]}})()") if sel else None
            png = base64.b64encode(await b.page.screenshot()).decode()
            out.append((say, op, box, text, s.table, s.ready.b64, png))
        t.cancel()
    srv.shutdown()
    return out


def right(cmd, op, box, text, coords):
    if cmd is None or cmd.op != op:
        return False
    if box is None:
        return True
    if text and cmd.args[-1].lower() != text.lower():
        return False
    if coords:
        x, y = cmd.args[:2]
        return box[1] <= x <= box[3] and box[2] <= y <= box[4]
    return cmd.args[0] == int(box[0])


async def probe(spec, data):
    provider, model = spec.split(":", 1)
    cfg = Config(provider=provider, model=model)
    m = Model(cfg)
    await m.warm()
    rows = []
    for coords in (False, True):
        ttft, first, ok, cached, prompt, bad = [], [], 0, [], [], []
        for say, op, box, text, table, jpg, png in data:
            url, size = (f"data:image/png;base64,{png}", (cfg.width, cfg.height)) if coords else (f"data:image/jpeg;base64,{jpg}", (cfg.model_width, cfg.model_height))
            t0, buf, a, b_, usage = now(), "", None, None, {}
            try:
                async for tok in m.stream(messages(coords, table, url, size, say, []), usage):
                    a = a or now() - t0
                    buf += tok
                    if b_ is None and "\n" in buf.lstrip():
                        b_ = now() - t0
                b_ = b_ or now() - t0
            except ModelError as e:
                bad.append(str(e))
                continue
            cmd = next((c for c in (parse(x, coords) for x in buf.splitlines()) if c), None)
            good = right(cmd, op, box, text, coords)
            ok += good
            if not good:
                bad.append(f"{say!r} -> {buf[:120]!r}, wanted {box}")
            if a:
                ttft.append(a * 1000)
            first.append(b_ * 1000)
            prompt.append(usage.get("prompt_tokens", 0))
            cached.append((usage.get("prompt_tokens_details") or {}).get("cached_tokens") or 0)
        rows.append((model.split("/")[-1], "xy png" if coords else "ids 768", ttft, first, ok, prompt, cached, bad))
    await m.close()
    return rows


async def main():
    specs = []
    for c in sys.argv[1:] or CANDIDATES:
        env = PROVIDERS[c.split(":")[0]][1]
        specs.append(c) if os.environ.get(env) else print(f"skipped {c}: {env} is not set")
    data = await shots()
    res = await asyncio.gather(*(probe(c, data) for c in specs))
    t = RichTable("model", "mode", "TTFT p50", "first cmd p50", "first cmd max", "correct", "prompt tok", "cached tok")
    f = lambda v, g=st.median: f"{g(v):.0f} ms" if v else "-"
    for rows in res:
        for name, mode, ttft, first, ok, prompt, cached, bad in rows:
            t.add_row(name, mode, f(ttft), f(first), f(first, max), f"{ok}/{len(data)}", str(max(prompt, default=0)), str(max(cached, default=0)))
    Console(width=150).print(t)
    for rows in res:
        for r in rows:
            for b in r[-1]:
                print(r[0], r[1], b)

if __name__ == "__main__":
    asyncio.run(main())
