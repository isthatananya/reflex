"""Chromium over CDP: page setup, input dispatch, local test app server."""
import functools
import http.server
import json
import threading

from playwright.async_api import async_playwright

from .config import ROOT

KEYS = {"enter": ("Enter", "Enter", 13, "\r"), "tab": ("Tab", "Tab", 9, ""), "escape": ("Escape", "Escape", 27, ""),
        "backspace": ("Backspace", "Backspace", 8, ""), "delete": ("Delete", "Delete", 46, ""),
        "space": (" ", "Space", 32, " "), "arrowup": ("ArrowUp", "ArrowUp", 38, ""),
        "arrowdown": ("ArrowDown", "ArrowDown", 40, ""), "arrowleft": ("ArrowLeft", "ArrowLeft", 37, ""),
        "arrowright": ("ArrowRight", "ArrowRight", 39, ""), "home": ("Home", "Home", 36, ""), "end": ("End", "End", 35, ""),
        "pageup": ("PageUp", "PageUp", 33, ""), "pagedown": ("PageDown", "PageDown", 34, "")}
KEYS["esc"] = KEYS["escape"]
MODS = {"alt": 1, "control": 2, "ctrl": 2, "meta": 4, "cmd": 4, "shift": 8}


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()


def serve(port: int = 0) -> tuple[http.server.ThreadingHTTPServer, str]:
    h = functools.partial(Quiet, directory=str(ROOT / "testapp"))
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", port), h)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, f"http://127.0.0.1:{srv.server_port}"


class Browser:
    def __init__(self, cfg, args=()):
        self.cfg, self.args = cfg, list(args)

    async def __aenter__(self):
        self.pw = await async_playwright().start()
        self.chromium = await self.pw.chromium.launch(headless=self.cfg.headless, args=self.args)
        self.page = await self.chromium.new_page(viewport={"width": self.cfg.width, "height": self.cfg.height})
        self.cdp = await self.page.context.new_cdp_session(self.page)
        await self.cdp.send("Page.enable")
        await self.cdp.send("Runtime.enable")
        await self.cdp.send("Runtime.addBinding", {"name": "rxPush"})
        await self.cdp.send("Page.addScriptToEvaluateOnNewDocument",
                            {"source": (ROOT / "reflex/inject.js").read_text(encoding="utf-8")})
        return self

    async def __aexit__(self, *exc):
        await self.chromium.close()
        await self.pw.stop()

    async def js(self, expr: str):
        r = await self.cdp.send("Runtime.evaluate", {"expression": expr, "returnByValue": True})
        if "exceptionDetails" in r:
            raise RuntimeError(r["exceptionDetails"].get("exception", {}).get("description", "js error"))
        return r["result"].get("value")

    async def click(self, x: float, y: float):
        base = {"x": x, "y": y, "button": "left", "clickCount": 1}
        await self.cdp.send("Input.dispatchMouseEvent", {**base, "type": "mousePressed"})
        await self.cdp.send("Input.dispatchMouseEvent", {**base, "type": "mouseReleased"})

    async def type_at(self, x: float, y: float, text: str):
        """Replace the field at (x, y). Native select popups are not in the DOM, so options are set directly."""
        if await self.js(f"__rx.pick({x},{y},{json.dumps(text)})"):
            return
        await self.click(x, y)
        a = {"key": "a", "code": "KeyA", "windowsVirtualKeyCode": 65, "modifiers": 2}
        await self.cdp.send("Input.dispatchKeyEvent", {**a, "type": "rawKeyDown", "commands": ["selectAll"]})
        await self.cdp.send("Input.dispatchKeyEvent", {**a, "type": "keyUp"})
        await self.cdp.send("Input.insertText", {"text": text})

    async def key(self, combo: str):
        *mods, k = combo.split("+")
        m = sum(MODS.get(x.strip().lower(), 0) for x in mods)
        k = k.strip()
        if k.lower() in KEYS:
            key, code, vk, text = KEYS[k.lower()]
        else:
            key, code, vk, text = k, f"Key{k.upper()}", ord(k[0].upper()), "" if m & 7 else k
        ev = {"key": key, "code": code, "windowsVirtualKeyCode": vk, "modifiers": m}
        await self.cdp.send("Input.dispatchKeyEvent", {**ev, "type": "keyDown" if text else "rawKeyDown", **({"text": text} if text else {})})
        await self.cdp.send("Input.dispatchKeyEvent", {**ev, "type": "keyUp"})

    async def scroll(self, direction: str, n: int):
        await self.cdp.send("Input.dispatchMouseEvent", {
            "type": "mouseWheel", "x": self.cfg.width / 2, "y": self.cfg.height / 2,
            "deltaX": 0, "deltaY": 300 * n * (1 if direction == "down" else -1)})
