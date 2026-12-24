"""Benchmark harness. python -m reflex.bench --mode both --reps 3 [--no-speculation] [--coords] [--idle]"""
import argparse
import asyncio
import json
import random
import time

from .baseline import Baseline
from .browser import Browser, serve
from .config import ROOT, Config
from .execute import Executor
from .infer import Infer
from .listen import ClipSource, Listener
from .observe import Observer
from .providers import Model
from .state import State, Trace, now
from .tasks import TASKS

TIMEOUT = 20.0  # seconds after speech ends


def drift_delay(task: str, rep: int) -> float:
    """Banner time relative to the end of speech, uniform over 0 to 2 s. Same draw for every mode."""
    return random.Random(f"{task}-{rep}").uniform(0, 2)


class Bench:
    def __init__(self, cfg, run_id):
        self.cfg, self.run_id = cfg, run_id

    async def trial(self, task, mode, rep, label):
        s, b, cfg = self.s, self.b, self.cfg
        cfg.speculation, cfg.coords = "nospec" not in label, "coords" in label
        cfg.image = "never" if "noimage" in label else "always" if "alwaysimage" in label else "fallback"
        clip = ROOT / f"clips/{task.name}.wav"
        speech = self.src.speech_seconds(clip)
        s.reset(Trace(cfg.trace_dir / self.run_id / f"{label}-{task.name}-{rep}.jsonl", task=task.name, mode=label, rep=rep), task.expect)
        query = ""
        if task.kind == "drift":
            query = f"?delay={round((speech + 0.5 + drift_delay(task.name, rep)) * 1000)}"
        await b.page.goto("about:blank")
        if mode == "reflex":
            await self.obs.start_cast()
        await b.page.goto(f"{self.base}/{task.page}.html{query}")
        t_load = now()
        await self.listener.connected.wait()
        if mode == "reflex":
            inf = Infer(s, self.model)
            loops = [self.obs.run(), inf.run(), Executor(s, b, inf).run()]
        else:
            loops = [Baseline(s, b).run()]
        tasks = [asyncio.create_task(x) for x in loops]
        await asyncio.sleep(max(0, t_load + 0.45 - now()))
        end = await self.src.play(clip) + speech
        s.trace.log("audio_end", t=end)
        deadline, ok_at = end + TIMEOUT, None
        while now() < deadline:
            await asyncio.sleep(0.05)
            if now() > end + 0.6 and s.idle.is_set() and s.final is not None and any(e["ev"] == "intent_done" for e in s.trace.events):
                break
        timed_out = now() >= deadline
        await asyncio.sleep(0.5)  # let late effects land before judging
        ok = bool(await b.js(task.ok))
        page = await b.js("S")
        for t in tasks:
            t.cancel()
        crash = [repr(r) for r in await asyncio.gather(*tasks, return_exceptions=True) if isinstance(r, Exception)]
        if mode == "reflex":
            await self.obs.stop_cast()
        ev = s.trace.events
        acts = [e for e in ev if e["ev"] == "action_dispatched"]
        aimed = [e for e in acts if e["hit"] is not None]
        used = {e["gen"] for e in acts} | {e["gen"] for e in ev if e["ev"] == "commit"}
        starts = [e for e in ev if e["ev"] == "infer_start"]
        ends = [e for e in ev if e["ev"] == "infer_end"]
        first = lambda name: next((e for e in ev if e["ev"] == name), None)
        eot, act = first("end_of_turn"), acts[0] if acts else None
        ms = lambda a, z: None if a is None or z is None else round((z - a) * 1000, 1)
        row = {
            "run": self.run_id, "mode": label, "task": task.name, "kind": task.kind, "rep": rep, "ok": ok, "timed_out": timed_out, "crash": crash,
            "model": cfg.model, "transcript": eot and eot["text"], "actions": [a["raw"] for a in acts], "page": page,
            "voice_to_action_ms": ms(end, act and act["t"]),
            "voice_to_done_ms": ms(end, acts[-1]["t"] if acts else None),
            "stt_word_end_to_action_ms": ms(s.last_word_end, act and act["t"]),
            "end_of_turn_ms": ms(end, eot and eot["t"]),
            "clicks": len(aimed), "misclicks": sum(not e["hit"] for e in aimed),
            "stale_drops": sum(e["ev"] == "stale_drop" for e in ev), "moved_targets": sum(e.get("now_on", 0) != e.get("made_on", 0) for e in aimed),
            "calls": len(starts), "wasted_calls": sum(e["gen"] not in used for e in starts) if mode == "reflex" else 0,
            "cancels": sum(e["ev"] == "cancel" for e in ev), "errors": [e["error"] for e in ev if e["ev"] == "infer_error"],
            "unparsed": [e["line"] for e in ev if e["ev"] == "unparsed"],
            "prompt_tokens": sum(e.get("prompt_tokens") or 0 for e in ends), "completion_tokens": sum(e.get("completion_tokens") or 0 for e in ends),
            "cached_tokens": sum(e.get("cached_tokens") or 0 for e in ends), "finished_calls": len(ends), "images_sent": sum(e.get("image", True) for e in starts),
            "per_call": [[e.get("prompt_tokens"), e.get("cached_tokens")] for e in ends],
            "frames_captured": s.captured, "frames_overwritten": s.dropped, "frames_consumed": s.consumed if mode == "reflex" else len(starts),
            "frame_age_ms": [e["frame_age_ms"] for e in starts],
        }
        if act:
            g = act["gen"]
            of = lambda name: next((e["t"] for e in ev if e["ev"] == name and e.get("gen") == g), None)
            row["first"] = {"infer_start_ms": ms(end, of("infer_start")), "infer_end_ms": ms(end, of("infer_end")),
                            "first_command_ms": ms(end, of("first_command")), "speculative": any(e["gen"] == g and e["why"] == "speculative" for e in starts)}
        s.trace.close()
        return row

    async def run(self, modes, reps, out, only):
        srv, self.base = serve()
        self.src, self.model = ClipSource(self.cfg), Model(self.cfg)
        self.s = State(self.cfg)
        self.listener = Listener(self.s, self.src)
        lt = asyncio.create_task(self.listener.run())
        try:
            async with Browser(self.cfg) as self.b:
                self.obs = Observer(self.s, self.b)
                await self.obs.attach()
                await self.model.warm()
                await asyncio.wait_for(self.listener.connected.wait(), 40)
                with open(out, "a", encoding="utf-8") as f:
                    for rep in range(reps):
                        for i, task in enumerate(TASKS):
                            if only and task.name not in only:
                                continue
                            # Rotate which mode goes first so drift in network speed hits both equally.
                            k = (rep + i) % len(modes)
                            for mode, label in modes[k:] + modes[:k]:
                                r = await self.trial(task, mode, rep, label)
                                f.write(json.dumps(r) + "\n")
                                f.flush()
                                v = r["voice_to_action_ms"]
                                print(f"{rep} {task.name:14}{label:16}{'ok  ' if r['ok'] else 'FAIL'} {v and round(v)!s:>6} ms  calls {r['calls']}  mis {r['misclicks']}  "
                                      f"stale {r['stale_drops']}  {r['transcript']!r} {r['actions']} {r['errors'] or ''}{r['crash'] or ''}", flush=True)
        finally:
            lt.cancel()
            await asyncio.gather(lt, return_exceptions=True)
            await self.model.close()
            srv.shutdown()

    async def idle(self, seconds, out):
        """Everything running, nobody speaking. Counts model calls against a computed 2 FPS polling loop."""
        srv, base = serve()
        src, model, s = ClipSource(self.cfg), Model(self.cfg), State(self.cfg)
        async with Browser(self.cfg) as b:
            obs, inf, lis = Observer(s, b), Infer(s, model), Listener(s, src)
            await obs.start()
            await b.page.goto(f"{base}/list.html")
            tasks = [asyncio.create_task(x) for x in (obs.run(), inf.run(), Executor(s, b, inf).run(), lis.run())]
            await asyncio.wait_for(lis.connected.wait(), 40)
            await asyncio.sleep(seconds)
            r = {"run": self.run_id, "mode": "idle", "seconds": seconds, "calls": s.calls, "frames_captured": s.captured,
                 "naive_2fps_calls_computed": seconds * 2}
            for t in tasks:
                t.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
        await model.close()
        srv.shutdown()
        with open(out, "a", encoding="utf-8") as f:
            f.write(json.dumps(r) + "\n")
        print(r)


if __name__ == "__main__":
    p = argparse.ArgumentParser(prog="reflex.bench")
    p.add_argument("--mode", default="both", choices=["both", "reflex", "baseline", "ablation", "image"], help="ablation and image interleave Reflex with its variants")
    p.add_argument("--reps", type=int, default=3)
    p.add_argument("--tasks", nargs="*")
    p.add_argument("--no-speculation", action="store_true")
    p.add_argument("--coords", action="store_true")
    p.add_argument("--no-image", action="store_true", help="never send the screenshot")
    p.add_argument("--always-image", action="store_true", help="send it on every call, not only when no element label is in the transcript")
    p.add_argument("--idle", type=int, nargs="?", const=60, help="idle test for N seconds")
    p.add_argument("--out", help="results file, default results/<run id>.jsonl")
    a = p.parse_args()
    cfg = Config(headless=True)
    label = "reflex" + ("-nospec" if a.no_speculation else "") + ("-coords" if a.coords else "") + ("-noimage" if a.no_image else "-alwaysimage" if a.always_image else "")
    run_id = time.strftime("%m%d-%H%M%S")
    out = a.out or ROOT / f"results/{run_id}.jsonl"
    bench = Bench(cfg, run_id)
    if a.idle:
        asyncio.run(bench.idle(a.idle, out))
    else:
        modes = {"both": [("reflex", label), ("baseline", "baseline")], "reflex": [("reflex", label)], "baseline": [("baseline", "baseline")],
                 "ablation": [("reflex", "reflex"), ("reflex", "reflex-nospec"), ("reflex", "reflex-coords")],
                 "image": [("reflex", "reflex"), ("reflex", "reflex-noimage"), ("reflex", "reflex-alwaysimage")]}[a.mode]
        asyncio.run(bench.run(modes, a.reps, out, a.tasks))
    print("wrote", out)
