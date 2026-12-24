# Benchmarks

<!-- tables:start -->
### Voice to first action (ms, from the last audible sample)

| Mode | n | p50 | p90 | p99 | Under 1 s |
|---|---|---|---|---|---|
| Reflex | 36 | 1313 | 1855 | 2089 | 5/36 |
| Baseline | 36 | 1848 | 2369 | 3128 | 0/36 |
| Reflex, no speculation | 36 | 1230 | 1473 | 1933 | 0/36 |
| Reflex, coordinates | 36 | 1201 | 1730 | 1863 | 5/36 |

Median difference, baseline minus Reflex: **535 ms** (bootstrap 95% CI 324 to 645, 36 paired trials).

### Outcomes

| Mode | Success | Misclicks | Stale drops | Calls per task | Wasted calls per task | Prompt tokens per task |
|---|---|---|---|---|---|---|
| Reflex | 36/36 | 0/48 (0.0%) | 0 | 2.25 | 1.17 | 2890 |
| Baseline | 28/36 | 8/48 (16.7%) | 0 | 1.08 | 0.00 | 1781 |
| Reflex, no speculation | 36/36 | 0/48 (0.0%) | 0 | 1.08 | 0.00 | 1536 |
| Reflex, coordinates | 29/36 | 7/48 (14.6%) | 0 | 2.47 | 1.31 | 2822 |

### By task type

| Type | Reflex success | Baseline success | Reflex p50 | Baseline p50 |
|---|---|---|---|---|
| simple | 12/12 | 12/12 | 1580 | 1888 |
| correction | 9/9 | 9/9 | 963 | 1819 |
| multi | 9/9 | 6/9 | 1322 | 1886 |
| drift | 6/6 | 1/6 | 1477 | 1901 |

### Stage medians for the first action (ms)

| Mode | End of turn | Model time after end of turn | Screenshot, checks, dispatch | Model time hidden | Whole model call |
|---|---|---|---|---|---|
| Reflex | 472 | 803 | 8 | 0 | 830 |
| Baseline | 470 | 1262 | 75 | 0 | 1262 |
| Reflex, no speculation | 448 | 763 | 6 | 0 | 763 |
| Reflex, coordinates | 457 | 720 | 5 | 25 | 741 |

### Frames (Reflex)

| Captured | Sent to the model | Ratio | Overwritten before encoding | Frame age at inference p50 | p90 |
|---|---|---|---|---|---|
| 5030 | 81 | 62 to 1 | 447 | 47 ms | 120 ms |

### Idle

60 s with no speech: Reflex made **0** model calls while 1845 frames arrived. A loop polling at 2 FPS would make 120 (computed, not run).

### Every failed trial

| Mode | Task | Rep | Heard | Actions | Misclicks | Errors |
|---|---|---|---|---|---|---|
| Baseline | eggs_green | 0 | Delete the eggs and then click the green button. | CLICK 986 235; CLICK 425 437 | 1 |  |
| Baseline | approve | 0 | Click the approve button. | CLICK 300 135 | 1 |  |
| Baseline | archive | 0 | Click the archive button. | CLICK 300 196 | 1 |  |
| Baseline | eggs_green | 1 | Delete the eggs and then click the green button. | CLICK 986 235; CLICK 425 437 | 1 |  |
| Baseline | archive | 1 | Click the archive button. | CLICK 297 196 | 1 |  |
| Baseline | eggs_green | 2 | Delete the eggs and then click the green button. | CLICK 986 235; CLICK 425 437 | 1 |  |
| Baseline | approve | 2 | Click the approve button. | CLICK 300 135 | 1 |  |
| Baseline | archive | 2 | Click the archive button. | CLICK 297 197 | 1 |  |
| Reflex, coordinates | eggs_green | 0 | Delete the eggs and then click the green button. | CLICK 590 140; CLICK 255 262 | 1 |  |
| Reflex, coordinates | approve | 0 | Click the approve button. | CLICK 180 82 | 1 |  |
| Reflex, coordinates | archive | 0 | Click the archive button. | CLICK 180 118 | 1 |  |
| Reflex, coordinates | eggs_green | 1 | Delete the eggs and then click the green button. | CLICK 590 141; CLICK 255 262 | 1 |  |
| Reflex, coordinates | approve | 1 | Click the approve button. | CLICK 180 82 | 1 |  |
| Reflex, coordinates | eggs_green | 2 | Delete the eggs and then click the green button. | CLICK 590 141; CLICK 255 262 | 1 |  |
| Reflex, coordinates | approve | 2 | Click the approve button. | CLICK 180 82 | 1 |  |
<!-- tables:end -->
