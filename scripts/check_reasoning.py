"""Which reasoning settings does each OpenRouter model accept, and do they really stop thinking tokens?"""
import asyncio, sys, time
from reflex.config import Config
from reflex.providers import Model

async def one(model, effort):
    m = Model(Config(provider="openrouter", model=model, reasoning_effort=effort))
    t = time.perf_counter()
    try:
        text, u = await m.complete([{"role": "user", "content": "Reply with only: CLICK 4"}])
        print(model, effort, repr(text), f"{(time.perf_counter() - t) * 1000:.0f} ms", "reasoning tokens", (u.get("completion_tokens_details") or {}).get("reasoning_tokens"))
    except Exception as e:
        print(model, effort, repr(e)[:250])
    await m.close()

async def main():
    await asyncio.gather(*(one(m, e) for m in ("google/gemini-3.5-flash-lite", "google/gemini-3.8-flash") for e in ("none", "minimal")))
asyncio.run(main())
