"""Per-stage breakdown from traces, slowest first. usage: stages.py traces/<run> [label] [top n]

All times are ms after the last audible sample. Negative means it happened while the user was still speaking.
"""
import json
import statistics as st
import sys
from pathlib import Path


def load(p):
    ev = [json.loads(x) for x in open(p, encoding="utf-8")]
    return ev[0], ev[1:]


def analyse(ev):
    end = next(e["t"] for e in ev if e["ev"] == "audio_end")
    r = lambda t: round((t - end) * 1000)
    act = next((e for e in ev if e["ev"] == "action_dispatched"), None)
    eot = next((e for e in ev if e["ev"] == "end_of_turn"), None)
    if not act or not eot:
        return None
    parts = [e for e in ev if e["ev"] == "partial"]
    norm = lambda s: "".join(c for c in s.lower() if c.isalnum())
    full = next((e for e in parts if norm(e["text"]) == norm(eot["text"])), eot)
    third = next((e for e in parts if len(e["text"].split()) >= 3), eot)
    start = next(e for e in ev if e["ev"] == "infer_start" and e["gen"] == act["gen"])
    ep = next((e for e in ev if e["ev"] == "local_endpoint"), eot)
    return {"total": r(act["t"]), "third_word": r(third["t"]), "text_complete": r(full["t"]), "silence_timer": r(ep["t"]), "eot": r(eot["t"]),
            "call_start": r(start["t"]), "call_ms": round((act["t"] - start["t"]) * 1000), "why": start["why"],
            "wait_for_slot": round((start["t"] - full["t"]) * 1000), "hidden": max(0, min(r(eot["t"]), r(act["t"])) - r(start["t"])),
            "calls": sum(e["ev"] == "infer_start" for e in ev), "cancels": [e["why"] for e in ev if e["ev"] == "cancel" and e["why"] not in ("shutdown", "done")]}


if __name__ == "__main__":
    run, label, top = Path(sys.argv[1]), (sys.argv[2:] or ["reflex"])[0], int((sys.argv[3:] or ["99"])[0])
    rows = []
    for p in run.glob("*.jsonl"):
        meta, ev = load(p)
        if meta["mode"] == label and (a := analyse(ev)):
            rows.append((meta["task"], a, ev))
    rows.sort(key=lambda x: -x[1]["total"])
    cols = ("total", "third_word", "text_complete", "silence_timer", "eot", "call_start", "call_ms", "wait_for_slot", "hidden", "why", "calls", "cancels")
    print("task".ljust(15) + " ".join(c.rjust(max(len(c), 6)) for c in cols))
    for t, a, _ in rows[:top]:
        print(t.ljust(15) + " ".join(str(a[c]).rjust(max(len(c), 6)) for c in cols))
    print("median".ljust(15) + " ".join((str(round(st.median(a[c] for _, a, _ in rows))) if c not in ("why", "cancels") else "").rjust(max(len(c), 6)) for c in cols))
    if top <= 5:
        for t, a, ev in rows[:top]:
            end = next(e["t"] for e in ev if e["ev"] == "audio_end")
            print(f"\n{t}")
            for e in ev:
                if e["ev"] in ("partial", "local_endpoint", "end_of_turn", "infer_start", "first_command", "cancel", "commit", "command_discarded", "action_dispatched"):
                    print(f"  {(e['t'] - end) * 1000:7.0f}  {e['ev']:18} {e.get('gen', '')} {e.get('why', '')} {e.get('text') or e.get('transcript') or e.get('raw') or ''}")
