# Benchmarks

Reflex against a sequential screenshot, model, act loop on the same model (DeepSeek V4.1 Flash on Fireworks), same speech recognizer and same end-of-turn setting. 12 tasks x 3 reps x 2 modes, interleaved, run on Dec 25 2026 from India on Windows 11.

## Summary

- **Reflex misses the one second target.** Median 1119 ms from the end of speech to the first action, with 8 of 36 trials under a second. The baseline median is 1659 ms, with none under a second.
- **It is 540 ms faster at the median** (95% CI 509 to 594).
- **It completed 36 of 36 trials, the baseline 27 of 36.** All 9 baseline failures were clicks at coordinates where the page had since moved.
- **Element ids explain the reliability gap.** In the ablation run, Reflex with coordinates failed 7 of 36 trials, on three of the same tasks, and with ids it failed none.
- **The screenshot is sent only when no visible element's label was spoken.** Against sending it every time, this hybrid was 90 ms faster at the median (95% CI 14 to 158) with the same 36 of 36. These pages label everything in text, so the gain does not carry over to sites that do not.
- **Speculation is not proven to help the median.** Without it, the median was 30 ms slower (95% CI -16 to 78), measured with the screenshot always sent. It roughly doubles model calls.

![Latency distribution](docs/latency_cdf.png)

![Stage medians](docs/stages.png)

## Where the time goes

About 460 ms goes to detecting that speech has ended and about 640 ms to the rest of the model call. Local work after the model answers takes about 3 ms.

Speculation was meant to hide the model call inside the speech. It rarely can, because a command only commits when its transcript equals the final one, and the recognizer delivers the last word about 450 ms after it was spoken. On short commands the useful call therefore starts at about the same moment the turn ends.

Much of the gap to the baseline comes from streaming over a warm connection with a small prompt. The baseline opens a new client per call and sends a full resolution PNG, as a simple sequential loop would. Its median model call was 1178 ms against 681 ms.

## Image and prompt cache

From the screenshot ablation, run before the hybrid became the default. The screenshot adds about 210 prompt tokens per call and none of them were cached at the median: hits stayed at 960 tokens with or without it, which is most of the static system prompt. Uncached tokens per call fell from 408 to 205 without the image. The median model call went from 757 to 688 ms.

The hybrid sent a screenshot on 11 of 85 calls: all 3 for "scroll down the page", and 8 for "type Alice, no, type Maria in the name field", all of them speculative calls made before the word "name" had been heard.

The gain shows at the median, not in the tail. p90 was 1718 ms with the image and 1723 ms without it. The hybrid is now the default and the main results use it. The always-image numbers are kept below as an ablation row, together with the main benchmark from before the switch.

## Results

<!-- tables:start -->
### Voice to first action (ms, from the last audible sample)

| Mode | n | p50 | p90 | p99 | Under 1 s |
|---|---|---|---|---|---|
| Reflex | 36 | 1119 | 1731 | 2613 | 8/36 |
| Baseline | 36 | 1659 | 2210 | 4054 | 0/36 |

Median difference, baseline minus Reflex: **540 ms** (bootstrap 95% CI 509 to 594, 36 paired trials).

### Outcomes

| Mode | Success | Misclicks | Stale drops | Calls per task | Wasted calls per task | Prompt tokens per task | Calls with an image |
|---|---|---|---|---|---|---|---|
| Reflex | 36/36 | 0/48 (0.0%) | 0 | 2.39 | 1.31 | 2513 | 10/86 |
| Baseline | 27/36 | 9/48 (18.8%) | 0 | 1.08 | 0.00 | 1781 | 39/39 |

### By task type

| Type | Reflex success | Baseline success | Reflex p50 | Baseline p50 |
|---|---|---|---|---|
| simple | 12/12 | 12/12 | 1262 | 1829 |
| correction | 9/9 | 9/9 | 1059 | 1615 |
| multi | 9/9 | 6/9 | 1103 | 1638 |
| drift | 6/6 | 0/6 | 1132 | 1641 |

### Stage medians for the first action (ms)

| Mode | End of turn | Model time after end of turn | Screenshot, checks, dispatch | Model time hidden | Whole model call |
|---|---|---|---|---|---|
| Reflex | 457 | 644 | 3 | 3 | 681 |
| Baseline | 450 | 1178 | 40 | 0 | 1178 |

### Frames (Reflex)

| Captured | Images sent to the model | Ratio | Overwritten before encoding | Frame age at inference p50 | p90 |
|---|---|---|---|---|---|
| 4945 | 10 | 494 to 1 | 0 | 26 ms | 42 ms |

### Idle

60 s with no speech: Reflex made **0** model calls while 1845 frames arrived. A loop polling at 2 FPS would make 120 (computed, not run).

### Ablations: speculation and element ids

A separate run with all three variants interleaved, so compare within this section only. It predates the hybrid default: every variant sent the screenshot on every call.

| Mode | n | p50 | p90 | p99 | Under 1 s |
|---|---|---|---|---|---|
| Reflex, always image | 36 | 1176 | 1341 | 1850 | 9/36 |
| Always image, no speculation | 36 | 1206 | 1664 | 1804 | 0/36 |
| Always image, coordinates | 36 | 1164 | 1320 | 1758 | 10/36 |

| Mode | Success | Misclicks | Stale drops | Calls per task | Wasted calls per task | Prompt tokens per task |
|---|---|---|---|---|---|---|
| Reflex, always image | 36/36 | 0/48 (0.0%) | 0 | 2.28 | 1.17 | 2853 |
| Always image, no speculation | 36/36 | 0/48 (0.0%) | 0 | 1.08 | 0.00 | 1537 |
| Always image, coordinates | 29/36 | 7/48 (14.6%) | 0 | 2.28 | 1.19 | 2607 |

Median by task type (ms):

| Mode | simple | correction | multi | drift |
|---|---|---|---|---|
| Reflex, always image | 1170 | 1180 | 1158 | 1242 |
| Always image, no speculation | 1260 | 1163 | 1229 | 1209 |
| Always image, coordinates | 1231 | 964 | 1211 | 1075 |

Always image, no speculation minus Reflex, always image, median difference: 30 ms (95% CI -16 to 78, 36 pairs).

Always image, coordinates minus Reflex, always image, median difference: -12 ms (95% CI -132 to 51, 36 pairs).

### Ablations: screenshot

A separate run with all three variants interleaved, so compare within this section only. The hybrid sends the screenshot only when no visible element's label was spoken.

| Mode | n | p50 | p90 | p99 | Under 1 s | Model call p50 |
|---|---|---|---|---|---|---|
| Reflex (hybrid, default) | 36 | 1138 | 1359 | 1722 | 10/36 | 667 |
| Reflex, always image | 36 | 1228 | 1718 | 1977 | 5/36 | 757 |
| Reflex, no image | 36 | 1106 | 1723 | 2056 | 10/36 | 688 |

| Mode | Success | Misclicks | Stale drops | Calls per task | Wasted calls per task | Prompt tokens per task | Calls with an image |
|---|---|---|---|---|---|---|---|
| Reflex (hybrid, default) | 36/36 | 0/48 (0.0%) | 0 | 2.36 | 1.28 | 2682 | 11/85 |
| Reflex, always image | 36/36 | 0/48 (0.0%) | 0 | 2.33 | 1.22 | 2815 | 84/84 |
| Reflex, no image | 36/36 | 0/48 (0.0%) | 0 | 2.31 | 1.19 | 2499 | 0/83 |

Median by task type (ms):

| Mode | simple | correction | multi | drift |
|---|---|---|---|---|
| Reflex (hybrid, default) | 1174 | 1081 | 1129 | 1141 |
| Reflex, always image | 1249 | 1156 | 1203 | 1245 |
| Reflex, no image | 1112 | 950 | 1134 | 1077 |

Reflex, always image minus hybrid, median difference: 90 ms (95% CI 14 to 158, 36 pairs).

Reflex, no image minus hybrid, median difference: -31 ms (95% CI -124 to 45, 36 pairs).

The earlier main benchmark, with the screenshot on every call and its own interleaved baseline:

| Mode | n | p50 | p90 | p99 | Under 1 s | Success |
|---|---|---|---|---|---|---|
| Reflex, always image | 36 | 1313 | 1855 | 2089 | 5/36 | 36/36 |
| Baseline | 36 | 1848 | 2369 | 3128 | 0/36 | 28/36 |

### Prompt cache

As reported by the provider, for calls that ran to completion in the image run.

| Mode | Calls | Prompt tokens p50 | Cache hit tokens p50 | Share of prompt cached | Uncached tokens p50 | Calls with no hit |
|---|---|---|---|---|---|---|
| Reflex (hybrid, default) | 78 | 1230 | 960 | 79% | 246 | 2 |
| Reflex, always image | 71 | 1434 | 960 | 70% | 408 | 1 |
| Reflex, no image | 74 | 1225 | 960 | 81% | 205 | 2 |

Clicks where the element table had changed between the model's view and the dispatch: 4 of 48 (Reflex, main run).

### Every failed trial

| Mode | Task | Rep | Heard | Actions | Misclicks | Errors |
|---|---|---|---|---|---|---|
| Baseline | eggs_green | 0 | Delete the eggs and then click the green button. | CLICK 986 235; CLICK 425 437 | 1 |  |
| Baseline | approve | 0 | Click the approve button. | CLICK 301 135 | 1 |  |
| Baseline | archive | 0 | Click the archive button. | CLICK 297 197 | 1 |  |
| Baseline | eggs_green | 1 | Delete the eggs and then click the green button. | CLICK 986 235; CLICK 425 437 | 1 |  |
| Baseline | approve | 1 | Click the approve button. | CLICK 300 135 | 1 |  |
| Baseline | archive | 1 | Click the archive button. | CLICK 297 197 | 1 |  |
| Baseline | eggs_green | 2 | Delete the eggs and then click the green button. | CLICK 986 235; CLICK 425 437 | 1 |  |
| Baseline | approve | 2 | Click the approve button. | CLICK 300 135 | 1 |  |
| Baseline | archive | 2 | Click the archive button. | CLICK 297 196 | 1 |  |
| Always image, coordinates | eggs_green | 0 | Delete the eggs and then click the green button. | CLICK 590 141; CLICK 255 263 | 1 |  |
| Always image, coordinates | approve | 0 | Click the Approve button. | CLICK 180 80 | 1 |  |
| Always image, coordinates | archive | 0 | Click the archive button. | CLICK 180 118 | 1 |  |
| Always image, coordinates | eggs_green | 1 | Delete the eggs and then click the green button. | CLICK 590 141; CLICK 255 264 | 1 |  |
| Always image, coordinates | approve | 1 | Click the Approve button. | CLICK 180 80 | 1 |  |
| Always image, coordinates | eggs_green | 2 | Delete the eggs and then click the green button. | CLICK 590 141; CLICK 255 263 | 1 |  |
| Always image, coordinates | approve | 2 | Click the Approve button. | CLICK 180 82 | 1 |  |
<!-- tables:end -->

## Method

- **Clock.** Latency runs from the last audible sample of the clip to just before the input event is sent. The recognizer's own word-end times are not used, because they run late and grow with the silence threshold.
- **First action.** Latency covers the first action whether or not the trial succeeded.
- **Misclick.** The element under the pointer just before dispatch is not one the task allows.
- **Success.** Read from page state 0.5 s after the agent finishes.
- **Confidence intervals.** 10,000 bootstrap resamples of (task, rep) pairs.
- **Tokens.** Cancelled requests report no usage, so Reflex token counts are a lower bound.

## Limits

- 36 trials per mode is small. p99 is close to the single worst trial.
- Every control on the test pages has a text label, which favors the no-image and hybrid modes. Icon-only buttons, canvas content and instructions about appearance were not tested. The hybrid also skips the image when a label matches by accident.
- All runs were made overnight on a steady connection. The next afternoon, with pings to 1.1.1.1 averaging 374 ms and 1 of 15 lost, 15 of 42 test commands got no transcript before the next one was spoken, across three speech regions and two speech models. Reflex does nothing when no transcript arrives, so the command has to be repeated.
- Voices are synthetic and the audio is clean. A real voice in a real room was not measured.
- The pages are our own and simple. A live strip on each page keeps the screencast busy, since a static page sends almost no frames.
- On drift tasks the banner time is random, uniform over about 0 to 2 s after speech ends, and the same for both modes. All six draws fell between about 0.5 and 1.4 s, which is when the baseline is waiting on the model. Its 0 of 6 there is probably worse than typical.
- No element vanished between inference and dispatch, so the stale drop path shows 0 here. It is covered by an offline test.
- Speech thresholds were tuned on the same clips used for the benchmark. Both modes share them.
- The speculation and element id ablations used the always-image setting and were not repeated after the default changed. The idle test was not repeated either, since it makes no model calls.
- Those two ablations were first run after the main benchmark instead of interleaved with it. Those files are kept as `results/*_sequential.jsonl`. There, speculation looked 83 ms worse than the main run of that time. The tables use the interleaved rerun.
