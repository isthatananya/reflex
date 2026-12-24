"""Print partial and end-of-turn timing for clips. usage: check_stt.py endpoint_ms clip [clip ...]"""
import asyncio
import sys
from reflex.config import ROOT, Config
from reflex.listen import ClipSource, Listener
from reflex.state import State


async def main():
    cfg = Config(endpoint_ms=int(sys.argv[1]))
    s, src = State(cfg), ClipSource(cfg)
    l = Listener(s, src)
    t = asyncio.create_task(l.run())
    try:
        await asyncio.wait_for(l.connected.wait(), 10)
    except TimeoutError:
        sys.exit(f"no STT session: {s.trace.events}")
    print("config", s.trace.events[0].get("config"))
    for name in sys.argv[2:]:
        p = ROOT / f"clips/{name}.wav"
        n = len(s.trace.events)
        t0 = await src.play(p)
        end = t0 + src.speech_seconds(p)
        await asyncio.sleep(end - t0 + 2.2)
        print(f"== {name} (audio ends {end - t0:.2f}s, endpoint {sys.argv[1]})")
        for e in s.trace.events[n:]:
            print(f"  {(e['t'] - end) * 1000:7.0f} ms  {e['ev']:14} {e.get('text', '')}{e.get('message', '')}")
    t.cancel()
    await asyncio.gather(t, return_exceptions=True)

asyncio.run(main())
