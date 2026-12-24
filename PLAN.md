# Reflex plan

Due: email out Fri Dec 25 5:30 PM IST. Started 2:05 AM IST.

## Layout
```
reflex/
  config.py      model, thresholds, sizes
  state.py       shared State, latest-frame box, element table, JSONL trace, clock
  browser.py     Chromium + CDP session, input dispatch, test app server
  inject.js      element tagging, debounced MutationObserver
  observe.py     loop 1: screencast, encode, element table, change detector
  listen.py      loop 2: mic or clip -> AssemblyAI streaming
  prompt.py      static system prompts, message layout
  grammar.py     command parser, transcript comparison
  providers.py   openrouter / openai / fireworks behind one interface
  infer.py       loop 3: speculation, cancellation, generation ids
  execute.py     loop 4: commit gate, stale check, dispatch
  baseline.py    sequential screenshot -> model -> act on the same model
  hud.py         terminal HUD
  __main__.py    live agent
  tasks.py       12 benchmark tasks
  bench.py       ABAB harness, ablations, idle test
  report.py      tables and charts
testapp/         form, list, modal, scroll, drift
scripts/         probe_models.py, make_clips.py, make_docx.py
clips/           synthetic TTS wavs (committed, not a real voice)
tests/           offline tests for grammar, gate, stale check
```

## Checkpoints
| Phase | Target | Check |
|---|---|---|
| 0 | 4 AM | frames flow, drop ratio shown, probe table printed |
| 1 | 5 AM | "click submit" end to end, HUD live |
| 2 | 7 AM | one pass of 12 tasks in both modes |
| 3 | 10 AM | full 3 rep run, two ablations, report and charts |
| 4 | 1 PM | README, ARCHITECTURE, BENCHMARKS, CHALLENGES, docx |
| Buffer | 1 to 5 PM | demo video, live mic check, submission |

## Scope decisions
- Time box beats the longer spec: 2 models x 5 calls, 12 tasks x 3 reps x 2 modes, ablations --no-speculation and --coords only.
- Only Fireworks and AssemblyAI keys are available, so both probe candidates are on Fireworks. The other adapters exist but are untested.
- The drift banner on benchmark trials fires at a seeded random time 0 to 2 s after speech ends, identical for both modes in a pair.
