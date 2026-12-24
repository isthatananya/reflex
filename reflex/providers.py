"""One OpenAI-style chat interface over two providers."""
import json
import os
from collections.abc import AsyncIterator

import httpx
from dotenv import load_dotenv

from .config import ROOT

load_dotenv(ROOT / ".env")
PROVIDERS = {
    "openrouter": ("https://openrouter.ai/api/v1", "OPENROUTER_API_KEY"),
    "fireworks": ("https://api.fireworks.ai/inference/v1", "FIREWORKS_API_KEY"),
}


class ModelError(RuntimeError):
    pass


class Model:
    def __init__(self, cfg):
        self.cfg = cfg
        base, env = PROVIDERS[cfg.provider]
        key = os.environ.get(env)
        if not key:
            raise SystemExit(f"{env} is missing from .env")
        self.client = httpx.AsyncClient(
            base_url=base, http2=True, headers={"Authorization": f"Bearer {key}"},
            timeout=httpx.Timeout(30, connect=10), limits=httpx.Limits(max_keepalive_connections=4, keepalive_expiry=300))

    def body(self, messages, stream: bool) -> dict:
        c = self.cfg
        b = {"model": c.model, "messages": messages, "max_tokens": c.max_tokens, "temperature": 0, "stream": stream}
        if c.reasoning_effort:
            if c.provider == "openrouter":
                # Gemini rejects "none"; "minimal" gave zero reasoning tokens when checked.
                gemini = c.model.startswith("google/") and c.reasoning_effort == "none"
                b["reasoning"] = {"effort": "minimal" if gemini else c.reasoning_effort}
            else:
                b["reasoning_effort"] = c.reasoning_effort
        if stream:
            b["stream_options"] = {"include_usage": True}
        return b

    async def warm(self):
        """Open the TLS and HTTP/2 connection before the first real request."""
        await self.client.get("/models")

    async def stream(self, messages, usage: dict) -> AsyncIterator[str]:
        async with self.client.stream("POST", "/chat/completions", json=self.body(messages, True)) as r:
            if r.status_code != 200:
                raise ModelError(f"HTTP {r.status_code}: {(await r.aread())[:300]!r}")
            async for line in r.aiter_lines():
                if not line.startswith("data: ") or line == "data: [DONE]":
                    continue
                d = json.loads(line[6:])
                if d.get("usage"):
                    usage.update(d["usage"])
                for ch in d.get("choices", []):
                    if t := ch["delta"].get("content"):
                        yield t

    async def complete(self, messages) -> tuple[str, dict]:
        r = await self.client.post("/chat/completions", json=self.body(messages, False))
        if r.status_code != 200:
            raise ModelError(f"HTTP {r.status_code}: {r.text[:300]}")
        d = r.json()
        return d["choices"][0]["message"].get("content") or "", d.get("usage") or {}

    async def close(self):
        await self.client.aclose()
