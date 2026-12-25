# Reflex

A voice-driven browser agent that watches the page, listens and acts at the same time. Four loops run concurrently (observe, listen, infer, execute) instead of the usual screenshot, model, act sequence.

Measured on 12 voice tasks x 3 repetitions, same model in both modes:

| | Reflex | Sequential baseline |
|---|---|---|
| End of speech to first action, median | 1119 ms | 1659 ms |
| Under 1 second | 8/36 | 0/36 |
| Tasks passed | 36/36 | 27/36 |
| Clicks on the wrong element | 0/48 | 9/48 |

The one second target is not met at the median. Voices are synthetic and the pages are our own; see the limits in BENCHMARKS.md.

- Demo video (90 seconds, synthetic voice commands, narrated by me): [docs/demo.mp4](docs/demo.mp4)
- Design: [ARCHITECTURE.md](ARCHITECTURE.md)
- Measurements against a sequential baseline on the same model: [BENCHMARKS.md](BENCHMARKS.md)
- What broke and how it was fixed: [CHALLENGES.md](CHALLENGES.md)

## Setup

Needs [uv](https://docs.astral.sh/uv/), a microphone, and keys for Fireworks (model) and AssemblyAI (speech).

```
git clone https://github.com/isthatananya/reflex reflex && cd reflex
uv sync
uv run playwright install chromium
cp .env.example .env        # then fill in FIREWORKS_API_KEY and ASSEMBLYAI_API_KEY
uv run python -m reflex     # opens the form page; say "click submit"
```

`OPENROUTER_API_KEY` is only needed to probe or use OpenRouter models.

## Use

```
uv run python -m reflex --page list                    # form, list, modal, scroll, drift
uv run python -m reflex --url https://example.com      # any page
uv run python -m reflex --mode baseline                # the sequential loop, for comparison
uv run python -m reflex --clip clips/red_blue.wav --page list   # no microphone needed
```

The terminal shows the partial transcript, generation id, frame counts and per-stage times. Each run writes a trace to `traces/`, which is ignored by git because it contains what you said.

## Reproduce the benchmark

```
uv run python -m reflex.bench --mode both --reps 3 --out results/main.jsonl
uv run python -m reflex.bench --mode ablation --reps 3 --out results/ablation.jsonl
uv run python -m reflex.bench --mode image --reps 3 --out results/image.jsonl
uv run python -m reflex.bench --idle 60 --out results/idle.jsonl
uv run python -m reflex.report
```

The voice clips are synthetic (Windows offline voice, `scripts/make_clips.ps1`) and committed. Results append, so remove old result files before a fresh run.

## Other scripts

- `scripts/probe_models.py`: speed and accuracy of candidate models
- `scripts/tune_endpoint.py`: end-of-turn threshold sweep
- `scripts/stages.py traces/<run>`: per-stage timeline of each trial, slowest first
- `scripts/make_docx.py`: builds `challenges.docx`
- `uv run pytest`: offline tests against a real headless page with a scripted model

Tested on Windows 11 with Python 3.11.
