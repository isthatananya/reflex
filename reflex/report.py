"""Builds the tables in BENCHMARKS.md and the charts in docs/ from results/*.jsonl. python -m reflex.report"""
import json
import re

import matplotlib
import numpy as np

from .config import ROOT

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

COLOR = {"reflex": "#257de0", "baseline": "#f47230"}
STAGE = ["#257de0", "#f47230", "#00b894"]
INK, MUTED, GRID = "#191919", "#666666", "#e4e4e4"
NAMES = {"reflex": "Reflex", "baseline": "Baseline", "reflex-nospec": "Reflex, no speculation", "reflex-coords": "Reflex, coordinates",
         "reflex-noimage": "Reflex, no image"}
# The two ablation runs were made while the screenshot was still sent on every call, so "reflex" there means always-image.
ALWAYS = "Reflex, always image"


def load(name):
    p = ROOT / f"results/{name}.jsonl"
    return [json.loads(x) for x in open(p, encoding="utf-8")] if p.exists() else []


def vals(rows, key="voice_to_action_ms"):
    return np.array([r[key] for r in rows if r[key] is not None], dtype=float)


def pct(v, p):
    return f"{np.percentile(v, p):.0f}" if len(v) else "-"


def table(head, rows):
    return "\n".join(["| " + " | ".join(head) + " |", "|" + "---|" * len(head), *("| " + " | ".join(map(str, r)) + " |" for r in rows)])


def paired_ci(a, b, n=10000):
    """Bootstrap 95% CI of p50(b) - p50(a), resampling (task, rep) pairs."""
    A = {(r["task"], r["rep"]): r["voice_to_action_ms"] for r in a}
    B = {(r["task"], r["rep"]): r["voice_to_action_ms"] for r in b}
    m = np.array([(A[k], B[k]) for k in A if k in B and A[k] is not None and B[k] is not None])
    idx = np.random.default_rng(0).integers(0, len(m), (n, len(m)))
    d = np.median(m[idx, 1], axis=1) - np.median(m[idx, 0], axis=1)
    return np.median(m[:, 1]) - np.median(m[:, 0]), *np.percentile(d, [2.5, 97.5]), len(m)


def stages(rows):
    """Per trial: wait for end of turn, visible model time after it, everything else before dispatch."""
    out = []
    for r in rows:
        f = r.get("first")
        if not f or r["voice_to_action_ms"] is None:
            continue
        got = f["first_command_ms"] if r["mode"] != "baseline" else f["infer_end_ms"]
        eot, act = r["end_of_turn_ms"], r["voice_to_action_ms"]
        begin = max(f["infer_start_ms"], eot)
        model = max(0, got - begin)
        out.append((eot, model, act - eot - model, max(0, min(eot, got) - f["infer_start_ms"]), got - f["infer_start_ms"]))
    return np.array(out)


def quality(rows, label):
    n, clicks = len(rows), sum(r["clicks"] for r in rows)
    mis = sum(r["misclicks"] for r in rows)
    calls = sum(r["calls"] for r in rows)
    return [label, f"{sum(r['ok'] for r in rows)}/{n}", f"{mis}/{clicks}" + (f" ({100 * mis / clicks:.1f}%)" if clicks else ""), sum(r["stale_drops"] for r in rows),
            f"{calls / n:.2f}", f"{sum(r['wasted_calls'] for r in rows) / n:.2f}", f"{sum(r['prompt_tokens'] for r in rows) / n:.0f}"]


def model_ms(rows):
    """Request start to first complete command, for the call that produced the first action."""
    return np.array([r["first"]["first_command_ms"] - r["first"]["infer_start_ms"] for r in rows if r.get("first")])


def cache(rows, label):
    calls = [c for r in rows for c in r["per_call"] if c[0]]
    prompt, hit = sum(c[0] for c in calls), sum(c[1] or 0 for c in calls)
    return [label, len(calls), f"{np.median([c[0] for c in calls]):.0f}", f"{np.median([c[1] or 0 for c in calls]):.0f}", f"{100 * hit / prompt:.0f}%",
            f"{np.median([c[0] - (c[1] or 0) for c in calls]):.0f}", sum(not c[1] for c in calls)]


def latency(rows, label):
    v = vals(rows)
    return [label, len(v), pct(v, 50), pct(v, 90), pct(v, 99), f"{(v < 1000).sum()}/{len(v)}"]


def style(ax):
    for s in ("top", "right", "left"):
        ax.spines[s].set_visible(False)
    ax.spines["bottom"].set_color("#b5b5b5")
    ax.tick_params(colors=MUTED, length=0)
    ax.set_axisbelow(True)


def charts(rx, bl):
    plt.rcParams.update({"font.family": "sans-serif", "font.sans-serif": ["Segoe UI", "DejaVu Sans"], "font.size": 11, "text.color": INK, "axes.labelcolor": MUTED})
    fig, ax = plt.subplots(figsize=(8, 4.4), dpi=150)
    top = 0
    for rows, k in ((rx, "reflex"), (bl, "baseline")):
        v = np.sort(vals(rows))
        top = max(top, v[-1])
        ax.step(np.r_[v[0], v], np.r_[0, np.arange(1, len(v) + 1) / len(v) * 100], where="post", color=COLOR[k], lw=2, label=f"{NAMES[k]} (median {np.median(v):,.0f} ms)")
    ax.axvline(1000, color=MUTED, lw=1, ls=(0, (4, 3)))
    ax.text(1000, 103, "1 second target", color=MUTED, ha="center", fontsize=9)
    ax.set(xlim=(0, top * 1.03), ylim=(0, 101), xlabel="Time from end of speech to first action (ms)", ylabel="Share of trials (%)")
    ax.xaxis.set_major_formatter(lambda x, _: f"{x:,.0f}")
    ax.grid(color=GRID, lw=0.8)
    style(ax)
    ax.legend(frameon=False, loc="lower right")
    fig.tight_layout()
    fig.savefig(ROOT / "docs/latency_cdf.png")
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(8, 2.9), dpi=150)
    med = [np.median(stages(r), axis=0)[:3] for r in (rx, bl)]
    for y, m in enumerate(med):
        left = 0
        for v, c in zip(m, STAGE):
            ax.barh(y, v, left=left, height=0.46, color=c, edgecolor="white", linewidth=2)
            if v > 130:
                ax.text(left + v / 2, y, f"{v:,.0f}", ha="center", va="center", color="white" if c == STAGE[0] else INK, fontsize=10)
            left += v
    ax.set_yticks([0, 1], ["Reflex", "Baseline"], color=INK)
    ax.set_ylim(1.5, -0.5)
    ax.set_xlabel("Median time per stage after speech ends (ms)")
    ax.xaxis.set_major_formatter(lambda x, _: f"{x:,.0f}")
    ax.grid(axis="x", color=GRID, lw=0.8)
    style(ax)
    fig.legend([plt.Rectangle((0, 0), 1, 1, color=c) for c in STAGE], ["Waiting for end of turn", "Model, not hidden by speech", "Screenshot, checks, dispatch"],
               ncol=3, frameon=False, loc="upper center")
    fig.tight_layout(rect=(0, 0, 1, 0.9))
    fig.savefig(ROOT / "docs/stages.png")
    plt.close(fig)


def main():
    rows, idle = load("main"), load("idle")
    rx, bl = ([r for r in rows if r["mode"] == m] for m in ("reflex", "baseline"))
    ab = load("ablation")
    abl = [(n, [r for r in ab if r["mode"] == m]) for m, n in (("reflex", ALWAYS), ("reflex-nospec", "Always image, no speculation"), ("reflex-coords", "Always image, coordinates"))] if ab else []
    d, lo, hi, n = paired_ci(rx, bl)
    P = []
    P.append("### Voice to first action (ms, from the last audible sample)\n\n" + table(
        ["Mode", "n", "p50", "p90", "p99", "Under 1 s"], [latency(rx, "Reflex"), latency(bl, "Baseline")]))
    P.append(f"Median difference, baseline minus Reflex: **{d:.0f} ms** (bootstrap 95% CI {lo:.0f} to {hi:.0f}, {n} paired trials).")
    P.append("### Outcomes\n\n" + table(["Mode", "Success", "Misclicks", "Stale drops", "Calls per task", "Wasted calls per task", "Prompt tokens per task", "Calls with an image"],
                                          [quality(r, n_) + [f"{sum(x['images_sent'] for x in r)}/{sum(x['calls'] for x in r)}"] for r, n_ in ((rx, "Reflex"), (bl, "Baseline"))]))
    kinds = ["simple", "correction", "multi", "drift"]
    P.append("### By task type\n\n" + table(["Type", "Reflex success", "Baseline success", "Reflex p50", "Baseline p50"], [
        [k, *(f"{sum(r['ok'] for r in s if r['kind'] == k)}/{sum(r['kind'] == k for r in s)}" for s in (rx, bl)),
         *(pct(vals([r for r in s if r["kind"] == k]), 50) for s in (rx, bl))] for k in kinds]))
    S = []
    for name, r in (("Reflex", rx), ("Baseline", bl)):
        m = np.median(stages(r), axis=0)
        S.append([name, *(f"{x:.0f}" for x in m)])
    P.append("### Stage medians for the first action (ms)\n\n" + table(["Mode", "End of turn", "Model time after end of turn", "Screenshot, checks, dispatch", "Model time hidden", "Whole model call"], S))
    age = [a for r in rx for a in r["frame_age_ms"]]
    cap, con = sum(r["frames_captured"] for r in rx), sum(r["frames_consumed"] for r in rx)
    P.append("### Frames (Reflex)\n\n" + table(["Captured", "Images sent to the model", "Ratio", "Overwritten before encoding", "Frame age at inference p50", "p90"],
                                                [[cap, con, f"{cap / con:.0f} to 1", sum(r["frames_overwritten"] for r in rx), f"{pct(age, 50)} ms", f"{pct(age, 90)} ms"]]))
    if idle:
        i = idle[-1]
        P.append(f"### Idle\n\n{i['seconds']} s with no speech: Reflex made **{i['calls']}** model calls while {i['frames_captured']} frames arrived. A loop polling at 2 FPS would make {i['naive_2fps_calls_computed']} (computed, not run).")
    if abl:
        P.append("### Ablations: speculation and element ids\n\nA separate run with all three variants interleaved, so compare within this section only. It predates the hybrid default: every variant sent the screenshot on every call.\n\n"
                 + table(["Mode", "n", "p50", "p90", "p99", "Under 1 s"], [latency(r, n_) for n_, r in abl]) + "\n\n"
                 + table(["Mode", "Success", "Misclicks", "Stale drops", "Calls per task", "Wasted calls per task", "Prompt tokens per task"], [quality(r, n_) for n_, r in abl])
                 + "\n\nMedian by task type (ms):\n\n" + table(["Mode", *kinds], [[n_, *(pct(vals([x for x in r if x["kind"] == k]), 50) for k in kinds)] for n_, r in abl]))
        for n_, r in abl[1:]:
            d2, lo2, hi2, k2 = paired_ci(abl[0][1], r)
            P.append(f"{n_} minus {ALWAYS}, median difference: {d2:.0f} ms (95% CI {lo2:.0f} to {hi2:.0f}, {k2} pairs).")
    im = load("image")
    img = [(n, [r for r in im if r["mode"] == m]) for m, n in (("reflex-hybrid", "Reflex (hybrid, default)"), ("reflex", ALWAYS), ("reflex-noimage", "Reflex, no image"))] if im else []
    if img:
        P.append("### Ablations: screenshot\n\nA separate run with all three variants interleaved, so compare within this section only. The hybrid sends the screenshot only when no visible element's label was spoken.\n\n"
                 + table(["Mode", "n", "p50", "p90", "p99", "Under 1 s", "Model call p50"], [latency(r, n_) + [pct(model_ms(r), 50)] for n_, r in img]) + "\n\n"
                 + table(["Mode", "Success", "Misclicks", "Stale drops", "Calls per task", "Wasted calls per task", "Prompt tokens per task", "Calls with an image"],
                         [quality(r, n_) + [f"{sum(x['images_sent'] for x in r)}/{sum(x['calls'] for x in r)}"] for n_, r in img])
                 + "\n\nMedian by task type (ms):\n\n" + table(["Mode", *kinds], [[n_, *(pct(vals([x for x in r if x["kind"] == k]), 50) for k in kinds)] for n_, r in img]))
        for n_, r in img[1:]:
            d3, lo3, hi3, k3 = paired_ci(img[0][1], r)
            P.append(f"{n_} minus hybrid, median difference: {d3:.0f} ms (95% CI {lo3:.0f} to {hi3:.0f}, {k3} pairs).")
        old = load("main_always_image")
        P.append("The earlier main benchmark, with the screenshot on every call and its own interleaved baseline:\n\n" + table(["Mode", "n", "p50", "p90", "p99", "Under 1 s", "Success"], [
            latency(r, n_) + [f"{sum(x['ok'] for x in r)}/{len(r)}"] for n_, r in ((ALWAYS, [x for x in old if x["mode"] == "reflex"]), ("Baseline", [x for x in old if x["mode"] == "baseline"]))]))
        P.append("### Prompt cache\n\nAs reported by the provider, for calls that ran to completion in the image run.\n\n"
                 + table(["Mode", "Calls", "Prompt tokens p50", "Cache hit tokens p50", "Share of prompt cached", "Uncached tokens p50", "Calls with no hit"], [cache(r, n_) for n_, r in img]))
    bad = [(n_, r) for n_, s in (("Reflex", rx), ("Baseline", bl), *abl, *img) for r in s if not r["ok"]]
    moved = [sum(r["moved_targets"] for r in s) for s in (rx,)]
    P.append(f"Clicks where the element table had changed between the model's view and the dispatch: {moved[0]} of {sum(r['clicks'] for r in rx)} (Reflex, main run).")
    if bad:
        P.append("### Every failed trial\n\n" + table(["Mode", "Task", "Rep", "Heard", "Actions", "Misclicks", "Errors"], [
            [m, r["task"], r["rep"], r["transcript"], "; ".join(r["actions"]) or "none", r["misclicks"], len(r["errors"]) or ""] for m, r in bad]))
    text = "\n\n".join(P)
    charts(rx, bl)
    p = ROOT / "BENCHMARKS.md"
    doc = p.read_text(encoding="utf-8") if p.exists() else "# Benchmarks\n\n<!-- tables:start -->\n<!-- tables:end -->\n"
    doc = re.sub(r"(<!-- tables:start -->).*?(<!-- tables:end -->)", lambda m: f"{m[1]}\n{text}\n{m[2]}", doc, flags=re.S)
    p.write_text(doc, encoding="utf-8", newline="\n")
    print(text)


if __name__ == "__main__":
    main()
