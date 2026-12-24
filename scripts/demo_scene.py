"""One live demo scene: browser on the left, this console as the HUD on the right. Started by record_demo.py."""
import argparse
import asyncio
import ctypes
import json
from ctypes import wintypes
from pathlib import Path

from reflex.baseline import Baseline
from reflex.browser import Browser, serve
from reflex.config import ROOT, Config
from reflex.execute import Executor
from reflex.hud import hud
from reflex.infer import Infer
from reflex.listen import ClipSource, Listener
from reflex.observe import Observer
from reflex.providers import Model
from reflex.state import State, Trace, now
from reflex.tasks import TASKS

W, H, SPLIT = 1920, 820, 1280
u32, k32 = ctypes.windll.user32, ctypes.windll.kernel32
u32.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, *[ctypes.c_int] * 4, wintypes.UINT]
k32.GetConsoleWindow.restype = wintypes.HWND
k32.GetStdHandle.restype = wintypes.HANDLE
TOPMOST = wintypes.HWND(-1)


class Font(ctypes.Structure):
    _fields_ = [("cb", wintypes.ULONG), ("n", wintypes.DWORD), ("size", wintypes._COORD), ("family", wintypes.UINT),
                ("weight", wintypes.UINT), ("face", wintypes.WCHAR * 32)]


def console():
    f = Font(ctypes.sizeof(Font), 0, wintypes._COORD(0, 18), 54, 400, "Consolas")
    k32.SetCurrentConsoleFontEx(wintypes.HANDLE(k32.GetStdHandle(-11)), False, ctypes.byref(f))
    k32.SetConsoleTitleW("Reflex HUD")
    u32.SetWindowPos(k32.GetConsoleWindow(), TOPMOST, SPLIT - 8, 0, W - SPLIT + 16, H + 10, 0x40)


def raise_browser():
    """Keep the browser above everything else inside the captured area."""
    found = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def visit(h, _):
        t = ctypes.create_unicode_buffer(256)
        u32.GetWindowTextW(h, t, 256)
        if u32.IsWindowVisible(h) and "Chrome for Testing" in t.value or "Chromium" in t.value:
            found.append((h, t.value))
        return True
    u32.EnumWindows(visit, 0)
    for h, _ in found:
        u32.SetWindowPos(h, TOPMOST, -8, 0, SPLIT + 16, H + 10, 0x40)
    return [h for h, _ in found]


async def until(path):
    while not path.exists():
        await asyncio.sleep(0.05)


async def main(a):
    work = Path(a.work)
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
    console()
    task = next((t for t in TASKS if t.name == a.clip), None)
    clip = ROOT / f"clips/{a.clip}.wav"
    cfg = Config()
    s = State(cfg, Trace(work / f"{a.name}.trace.jsonl", scene=a.name))
    s.expect = task.expect if task else "#submit"
    src, model = ClipSource(cfg), Model(cfg)
    speech = src.speech_seconds(clip)
    srv, base = serve()
    async with Browser(cfg, ["--window-position=0,0", f"--window-size={SPLIT + 16},{H + 10}", "--force-device-scale-factor=1"]) as b:
        obs, lis = Observer(s, b), Listener(s, src)
        await model.warm()
        if a.mode == "reflex":
            await obs.start()
        else:
            await obs.attach()
        # Load the drift page with its load banner far in the future, then schedule the real one with the speech.
        await b.page.goto(f"{base}/{a.page}.html" + ("?delay=9999999" if a.drift_ms else ""))
        await b.js("""window.L = []; for (const t of ['mousedown', 'mouseup', 'click', 'keydown'])
            addEventListener(t, e => L.push([t, Date.now(), e.isTrusted, e.target.id, e.clientX, e.clientY]), true); 0""")
        handles = raise_browser()
        if a.mode == "reflex":
            inf = Infer(s, model)
            loops = [obs.run(), inf.run(), Executor(s, b, inf).run()]
        else:
            loops = [Baseline(s, b).run()]
        tasks = [asyncio.create_task(x) for x in (*loops, lis.run(), hud(s, a.mode, 66))]
        await asyncio.wait_for(lis.connected.wait(), 40)
        await asyncio.sleep(1)
        s.log_lines = []
        handles = raise_browser() or handles
        console()
        (work / f"{a.name}.ready.tmp").write_text(json.dumps([*handles, k32.GetConsoleWindow()]))
        (work / f"{a.name}.ready.tmp").rename(work / f"{a.name}.ready")
        await until(work / f"{a.name}.go")
        await asyncio.sleep(3)
        t0 = await src.play(clip)
        end = t0 + speech
        s.audio_end = end
        if a.drift_ms:
            await b.js(f"setTimeout(banner, {round((end - now()) * 1000 + a.drift_ms)})")
        while now() < end + 20 and not any(e["ev"] == "intent_done" for e in s.trace.events):
            await asyncio.sleep(0.05)
        await asyncio.sleep(9)
        acts = [e for e in s.trace.events if e["ev"] == "action_dispatched"]
        ok = task.ok if task else "!!S.submitted && !S.cleared"
        (work / f"{a.name}.json").write_text(json.dumps({
            "clip_start": t0, "audio_end": end, "events": await b.js("L"), "transcript": s.final, "ok": bool(await b.js(ok)), "page": await b.js("S"),
            "actions": [{"raw": e["raw"], "t": e["t"], "ms": round((e["t"] - end) * 1000), "hit": e["hit"]} for e in acts]}, indent=1))
        await until(work / f"{a.name}.stop")
        for t in tasks:
            t.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
    await model.close()
    s.trace.close()
    srv.shutdown()


p = argparse.ArgumentParser()
for x in ("--name", "--page", "--clip", "--mode", "--work"):
    p.add_argument(x, required=True)
p.add_argument("--drift-ms", type=int, default=0)
if __name__ == "__main__":
    a = p.parse_args()
    try:
        asyncio.run(main(a))
    except BaseException as e:
        (Path(a.work) / f"{a.name}.error").write_text(repr(e))
        raise
