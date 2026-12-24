"""Sweep recognizer flush time, end-of-turn silence and speech model on all clips. No LLM calls.

Every config gets its own session and hears the same clips at the same moment. usage: tune_endpoint.py [reps]
"""
import asyncio
import json
import statistics as st
import sys

from reflex.config import ROOT, Config
from reflex.grammar import words
from reflex.listen import ClipSource, Listener
from reflex.state import State
from reflex.tasks import TASKS

AGENT, PLAIN, PRO = "assemblyai-stt-3-7-realtime-agent", "assemblyai-stt-3-7-realtime", "universal-3-6-pro"
# Four sessions at most: with eight, three never opened.
CONFIGS = [(AGENT, 150, 450), (AGENT, 150, 400), (AGENT, 150, 350), (PRO, 150, 450)]
SAID = dict(x.split("|") for x in (ROOT / "clips/clips.txt").read_text().splitlines() if x)


async def session(model, flush, end, reps, ready, go):
    cfg = Config(stt_model=model, flush_ms=flush, endpoint_ms=end)
    s, src = State(cfg), ClipSource(cfg)
    lis = Listener(s, src)
    t = asyncio.create_task(lis.run())
    rows = []
    try:
        await asyncio.wait_for(lis.connected.wait(), 40)
        ready.release()
        await go.wait()
        for _ in range(reps):
            for task in TASKS:
                p, n = ROOT / f"clips/{task.name}.wav", len(s.trace.events)
                t0 = await src.play(p)
                stop = t0 + src.speech_seconds(p)
                await asyncio.sleep(stop - t0 + 1.7)
                ev = s.trace.events[n:]
                ends = [e for e in ev if e["ev"] == "end_of_turn"]
                parts = [e for e in ev if e["ev"] == "partial"]
                good = len(ends) == 1 and words(ends[0]["text"]) == words(SAID[task.name])
                full = next((e["t"] for e in parts if words(e["text"]) == words(SAID[task.name])), None)
                rows.append({"task": task.name, "cut": len(ends) != 1, "good": good, "heard": [e["text"] for e in ends],
                             "text": full and (full - stop) * 1000, "eot": (ends[-1]["t"] - stop) * 1000 if ends else None})
    finally:
        t.cancel()
        await asyncio.gather(t, return_exceptions=True)
    return rows


async def main():
    reps = int((sys.argv[1:] or [2])[0])
    ready, go = asyncio.Semaphore(0), asyncio.Event()
    jobs = [asyncio.create_task(session(*c, reps, ready, go)) for c in CONFIGS]

    async def start():
        for _ in CONFIGS:
            await ready.acquire()
        go.set()
    st_ = asyncio.create_task(start())
    done, _ = await asyncio.wait([st_, *jobs], return_when=asyncio.FIRST_EXCEPTION, timeout=42)
    if not go.is_set():
        print("some sessions never opened, running with the rest")
        go.set()
    res = await asyncio.gather(*jobs, return_exceptions=True)
    print(f"{'speech model':36}{'flush':>6}{'end':>5}{'exact':>8}{'split':>6}{'text p50':>10}{'text p90':>10}{'eot p50':>9}{'eot p90':>9}")
    out = []
    for c, r in zip(CONFIGS, res):
        if isinstance(r, BaseException):
            print(f"{c[0]:36}{c[1]:6}{c[2]:5}  failed: {r!r}")
            continue
        q = lambda k, p: (lambda v: f"{st.quantiles(v, n=10)[p] if p == 8 else st.median(v):.0f}" if len(v) > 1 else "-")([x[k] for x in r if x[k] is not None])
        print(f"{c[0]:36}{c[1]:6}{c[2]:5}{sum(x['good'] for x in r):5}/{len(r)}{sum(x['cut'] for x in r):6}{q('text', 0):>10}{q('text', 8):>10}{q('eot', 0):>9}{q('eot', 8):>9}")
        out.append({"config": c, "rows": r})
    for o in out:
        for x in o["rows"]:
            if not x["good"]:
                print("  ", o["config"][0][-14:], *o["config"][1:], x["task"], x["heard"])
    (ROOT / "results/endpoint_sweep_2.json").write_text(json.dumps(out, indent=1))

asyncio.run(main())
