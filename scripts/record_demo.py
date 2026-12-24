"""Records docs/demo.mp4: four live scenes plus the benchmark charts. Windows only, needs ffmpeg.

usage: record_demo.py record [scene ...]   then   record_demo.py compose
Each scene is a real run. The ms on its cards come from that recorded run.
"""
import ctypes
import json
import re
import shutil
import subprocess
import sys
import time

from ctypes import wintypes  # noqa: F401  makes ctypes.wintypes available

import numpy as np

from reflex.config import ROOT

WORK, H = ROOT / "demo_work", 820
SCENES = [
    ("s1", "form", "click_submit", "reflex", 0, "Simple command", '"Click submit."', "Two words is too short to speculate on, so the model call starts at end of turn."),
    ("s2", "list", "red_blue", "reflex", 0, "Mid-sentence correction", '"Click the red, no, the blue button."', "Commands guessed from the unfinished sentence are thrown away, never clicked."),
    ("s3", "drift", "approve", "reflex", 700, "The page moves while the model thinks", '"Click the approve button."', "A banner lands 0.7 s after speech ends. Reflex looks the button up again before clicking."),
    ("s4", "list", "eggs_green", "baseline", 0, "Same model, sequential baseline", '"Delete the eggs and then click the green button."', "Deleting a row moves the buttons, but the second click uses the old coordinates."),
]


u32 = ctypes.windll.user32
u32.WindowFromPoint.argtypes, u32.WindowFromPoint.restype = [ctypes.wintypes.POINT], ctypes.c_void_p
u32.GetAncestor.argtypes, u32.GetAncestor.restype = [ctypes.c_void_p, ctypes.c_uint], ctypes.c_void_p


def intruder(allowed):
    """Handle of any other window visible inside the captured area, sampled on a grid."""
    for x in range(4, 1920, 80):
        for y in (4, *range(40, H - 4, 60), H - 4):
            h = u32.GetAncestor(u32.WindowFromPoint(ctypes.wintypes.POINT(x, y)), 2)
            if h not in allowed:
                return h or -1
    return None


def record(only):
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
    WORK.mkdir(exist_ok=True)
    for name, page, clip, mode, drift, *_ in SCENES:
        if only and name not in only:
            continue
        for f in WORK.glob(f"{name}.*"):
            f.unlink()
        p = subprocess.Popen(["conhost.exe", sys.executable, "scripts/demo_scene.py", "--name", name, "--page", page, "--clip", clip, "--mode", mode,
                              "--drift-ms", str(drift), "--work", str(WORK)], cwd=ROOT)
        wait(name, "ready", 70)
        allowed = set(json.loads((WORK / f"{name}.ready").read_text()))
        time.sleep(0.5)
        if intruder(allowed):
            (WORK / f"{name}.go").touch()
            (WORK / f"{name}.stop").touch()
            sys.exit(f"{name}: another window is covering the capture area, nothing was recorded")
        log = open(WORK / f"{name}.log", "w")
        ff = subprocess.Popen(["ffmpeg", "-hide_banner", "-y", "-f", "gdigrab", "-framerate", "30", "-draw_mouse", "0", "-offset_x", "0", "-offset_y", "0",
                               "-video_size", f"1920x{H}", "-i", "desktop", "-c:v", "libx264", "-preset", "ultrafast", "-crf", "14", str(WORK / f"{name}.mkv")],
                              stdin=subprocess.PIPE, stderr=log)
        time.sleep(1.5)
        (WORK / f"{name}.go").touch()
        try:
            clean = wait(name, "json", 60, allowed)
        finally:
            ff.communicate(b"q", timeout=20)
            (WORK / f"{name}.stop").touch()
            log.close()
            p.wait(20)
        if not clean:
            (WORK / f"{name}.mkv").unlink()
            sys.exit(f"{name}: another window appeared, so the take was deleted")
        print(name, (WORK / f"{name}.json").read_text(), flush=True)


def wait(name, ext, limit, allowed=None):
    """False as soon as another window shows up in the captured area."""
    end = time.time() + limit
    while not (WORK / f"{name}.{ext}").exists():
        if (WORK / f"{name}.error").exists():
            sys.exit(f"{name} failed: " + (WORK / f"{name}.error").read_text())
        if time.time() > end:
            sys.exit(f"{name}: no {ext} after {limit} s")
        if allowed and intruder(allowed):
            return False
        time.sleep(0.15)
    return True


def ff(*args):
    r = subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", *map(str, args)], cwd=WORK, capture_output=True, text=True)
    if r.returncode:
        sys.exit(r.stderr[-2000:])


ENC = ["-c:v", "libx264", "-preset", "medium", "-crf", "21", "-pix_fmt", "yuv420p", "-r", "30", "-c:a", "aac", "-b:a", "128k", "-ar", "48000", "-ac", "2"]
n_text = 0


def text(s, x, y, size, color="0x191919", bold=False, extra=""):
    """drawtext reading from a file, which avoids escaping quotes and colons."""
    global n_text
    n_text += 1
    (WORK / f"t{n_text}.txt").write_text(s, encoding="utf-8", newline="\n")
    return f"drawtext=fontfile={'bold' if bold else 'regular'}.ttf:textfile=t{n_text}.txt:expansion=none:fontsize={size}:fontcolor={color}:x={x}:y={y}{extra}"


def card(out, seconds, lines):
    """lines: (text, size, bold, color, gap below)"""
    y, f = (1080 - sum(size + gap for _, size, _, _, gap in lines)) // 2, []
    for s, size, bold, color, gap in lines:
        f.append(text(s, "(w-text_w)/2", y, size, color, bold))
        y += size + gap
    ff("-f", "lavfi", "-i", f"color=0xf6f7f9:s=1920x1080:r=30:d={seconds}", "-f", "lavfi", "-t", seconds, "-i", "anullsrc=r=48000:cl=stereo", "-vf", ",".join(f), *ENC, "-shortest", out)


def compose():
    for src, dst in (("segoeui.ttf", "regular.ttf"), ("segoeuib.ttf", "bold.ttf")):
        shutil.copy(f"C:/Windows/Fonts/{src}", WORK / dst)
    rows = [json.loads(x) for x in open(ROOT / "results/main.jsonl", encoding="utf-8")]
    med = {m: np.median([r["voice_to_action_ms"] for r in rows if r["mode"] == m]) for m in ("reflex", "baseline")}
    grey, blue, red = "0x666666", "0x1f5fd0", "0xb3261e"
    parts = ["title.mp4"]
    card("title.mp4", 7, [("Reflex", 96, True, "0x191919", 24), ("A voice-driven browser agent that watches, listens and acts at the same time", 38, False, "0x191919", 60),
                          ("Voice is synthetic TTS for reproducibility", 38, True, blue, 20), ("Each scene is one real run. Times are measured from the end of speech.", 30, False, grey, 0)])
    for i, (name, _, clip, mode, _, head, said, why) in enumerate(SCENES, 1):
        r = json.loads((WORK / f"{name}.json").read_text())
        start = float(re.search(r"start: ([\d.]+)", (WORK / f"{name}.log").read_text())[1])
        first, miss = r["actions"][0], sum(a["hit"] is False for a in r["actions"])
        verdict = f"First action {first['ms']:,} ms after speech ended" + (f". {miss} of {len(r['actions'])} clicks missed the target." if miss else ".")
        assert r["ok"] == (mode == "reflex"), f"{name}: unexpected outcome {r}"
        card(f"{name}_card.mp4", 8, [(f"Scene {i}  |  {'Reflex' if mode == 'reflex' else 'Baseline'}", 34, False, grey, 24), (head, 68, True, "0x191919", 30), (said, 44, False, blue, 40),
                                     (why, 34, False, "0x191919", 50), (verdict, 40, True, red if miss else "0x191919", 16),
                                     (f"Benchmark median for this mode: {med[mode]:,.0f} ms", 28, False, grey, 0)])
        at, clip_at = first["t"] - start, r["clip_start"] - start
        done = f":enable='gte(t,{at:.3f})'"
        vf = ",".join([f"pad=1920:1080:0:0:0xf6f7f9", text(f"{i}. {head}", 40, H + 34, 40, bold=True), text(f"Heard: {r['transcript']}", 40, H + 98, 32, blue, extra=f":enable='gte(t,{r['audio_end'] - start + 0.5:.3f})'"),
                       text(verdict, 40, H + 152, 36, red if miss else "0x191919", True, done), text("Voice is synthetic TTS for reproducibility", "w-text_w-40", H + 210, 22, grey)])
        if name == "s3":
            vf += "," + text("The click also moves the page, so the ring stays where Approve was when it was clicked.", 40, H + 208, 26, grey, extra=done)
        ff("-i", f"{name}.mkv", "-i", ROOT / f"clips/{clip}.wav", "-filter_complex",
           f"[0:v]setpts=PTS-STARTPTS,{vf}[v];[1:a]aresample=48000,adelay={round(clip_at * 1000)}:all=1,apad[a]", "-map", "[v]", "-map", "[a]", *ENC, "-shortest", f"{name}_run.mp4")
        parts += [f"{name}_card.mp4", f"{name}_run.mp4"]
    rx, bl = ([r for r in rows if r["mode"] == m] for m in ("reflex", "baseline"))
    ok = [f"{sum(r['ok'] for r in x)}/{len(x)}" for x in (rx, bl)]
    card("charts_card.mp4", 5, [("Benchmark", 34, False, grey, 24), ("12 tasks, 3 repetitions, same model in both modes", 60, True, "0x191919", 36),
                                (f"Median {med['reflex']:,.0f} ms against {med['baseline']:,.0f} ms. Tasks passed {ok[0]} against {ok[1]}.", 40, False, "0x191919", 0)])
    parts.append("charts_card.mp4")
    for png, head in (("latency_cdf", "Time from end of speech to first action, all trials"), ("stages", "Where the time goes")):
        ff("-loop", "1", "-t", 5, "-i", ROOT / f"docs/{png}.png", "-f", "lavfi", "-t", 5, "-i", "anullsrc=r=48000:cl=stereo", "-vf",
           "scale=1640:860:force_original_aspect_ratio=decrease:flags=lanczos,pad=1920:1080:(ow-iw)/2:140+(880-ih)/2:white," + text(head, "(w-text_w)/2", 50, 46, bold=True), *ENC, "-shortest", f"{png}.mp4")
        parts.append(f"{png}.mp4")
    (WORK / "list.txt").write_text("".join(f"file '{p}'\n" for p in parts))
    ff("-f", "concat", "-safe", "0", "-i", "list.txt", "-c", "copy", "-movflags", "+faststart", ROOT / "docs/demo.mp4")
    out = ROOT / "docs/demo.mp4"
    d = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", out], capture_output=True, text=True).stdout.strip()
    print(f"{out}  {out.stat().st_size / 1e6:.1f} MB  {float(d):.1f} s")


if __name__ == "__main__":
    record(sys.argv[2:]) if sys.argv[1] == "record" else compose()
