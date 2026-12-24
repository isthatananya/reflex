# Challenges log

Running log: what broke, what we tried, what fixed it.

## Model probe
- Only Fireworks and AssemblyAI keys were on hand, so both candidates came from Fireworks. 5 labelled calls per mode.
- Measured from India: DeepSeek V4.1 Flash ultrafast p50 895 ms to the first command (max 1526), GLM 5.3 Flash ultrafast p50 1023 ms (max 6545). Both 5/5 correct with ids and with pixel coordinates. Picked DeepSeek.
- A call costs about 0.9 s, so waiting for the end of speech before calling can never act in under a second. Speculation has to hide the call inside the speech.

## Screencast rate
- Page.startScreencast only sends a frame when the page repaints, so a static page gives almost no frames. The test app has a small live strip that repaints constantly, which gave 60 fps. We take every second frame for a 30 fps stream.

- Second probe round: Qwen4 Max on Fireworks serverless (no model named VL is offered there) took p50 1380 ms to the first command, 5/5 correct in both modes, no prompt caching. Gemini Flash-Lite and Flash on OpenRouter are not probed yet, no key.

## End of speech
- The recognizer's word-end timestamps grow with the silence threshold (about 300 ms late at 100 ms, 570 ms late at 450 ms). Measuring from them would flatter our latency, so benchmarks measure from the last audible sample of the clip.
- Short thresholds cut corrections in half: "click the red, no" ended the turn and would have clicked red. The clips pause for up to 400 ms inside a sentence.
- Server end of turn at 450 ms arrived about 1000 ms after speech ended. Fix: request the text after 200 ms of silence, decide the turn locally at 450 ms, and join segments if speech resumes. End of turn now lands around 520 to 560 ms. Both modes use it.

## Hanging connections
- Some AssemblyAI handshakes hang until timeout (1 of 6 in a test) while the next opens in about 1 s. Fix: 4 s open timeout and retry.

## Third probe round, with an OpenRouter key
- Gemini rejects reasoning effort "none" (HTTP 400). "minimal" works and reported zero reasoning tokens.
- p50 to the first command with ids: Gemini 3.5 Flash-Lite 1379 ms, Gemini 3.8 Flash 2466 ms, DeepSeek V4.1 Flash 839 ms in the same run. DeepSeek stays.
- Gemini scored 1/5 with coordinates because it answered on a 0 to 1000 scale despite the prompt asking for pixels. With ids it scored 5/5. DeepSeek scored 5/5 in both, so the baseline is not handicapped by the coordinate format.

## Why speculation hid so little of the model call
- First pass, 12 tasks: the full transcript arrived a median 417 ms after speech ended, end of turn fired at 500 ms, and the call that produced the action took 784 ms. Only a median 72 ms of it was hidden.
- Cause: a command commits only if its transcript equals the final one, so the useful call cannot start until the recognizer has delivered the last word. It starts late. The silence timer was not the limit, and an outdated request holding the slot cost time on only 2 of 12 tasks (62 and 271 ms).
- Sweep on all clips, 2 reps each: ending the turn after 300, 350 and 400 ms of silence split 9, 8 and 6 of 24 instructions. 450 ms split none. One 450 ms config lost 2 of 24 instructions to the ghost fragment bug below, not to the threshold. We use text at 150 ms and end of turn at 450 ms.
- Opening eight recognizer sessions at once left three that never connected. Sweeps now use four.

## Ghost fragments from the recognizer
- After a forced endpoint the recognizer sometimes sends a leftover partial ("Delete.") with no new speech behind it. We opened a new turn for it, the turn never closed, and the next instruction was merged into it and ignored.
- It showed up as 20 s timeouts a few trials into the first full benchmark. That run was stopped and its 5 rows discarded.
- Fix: once a flush has been answered, recognizer messages are ignored until the local silence detector hears speech again. Five listener tests cover it.

## An ablation that misled us
- The first no-speculation run came after the main benchmark and looked faster than Reflex (1230 ms against 1313 ms). Model latency drifts over minutes, so runs at different times cannot be compared.
- Fix: rerun with all variants interleaved. Without speculation the median was 30 ms slower, 95% CI -16 to 78. The typical benefit is not proven, and speculation roughly doubles model calls.

## Pages that move
- In the first full benchmark all 8 baseline failures were clicks on a point where the target used to be. Three came from the agent's own first click: deleting a row moved the button it wanted next.
- Fix in Reflex: commands name an element id, and the element is looked up in the live page right before the click. 0 misclicks in 48 clicks. With coordinates instead of ids, Reflex failed the same way in 7 of 36 trials.

## Is the screenshot worth its cost?
- The image costs about 210 uncached prompt tokens per call, because only the static system prompt was hitting the cache.
- Interleaved test, 36 trials each: no image was 122 ms faster at the median (95% CI 23 to 207), and sending it only when no element label was spoken was 90 ms faster (95% CI 14 to 158). All passed 36 of 36.
- The hybrid is now the default, because it still has the screenshot when nothing matches. The test pages label every control in text, so they cannot show what is lost on other sites.
- Rerun of the main benchmark with it: median 1119 ms against 1659 ms for the baseline, 36/36 against 27/36. Before the switch it was 1313 ms against 1848 ms. Both modes were faster on the rerun, so only part of the change comes from the hybrid.

## Still open
- The median is 1.1 s, not under 1 s. The model call (about 680 ms, of which about 150 ms is network) and end-of-turn detection (about 460 ms) are both hard floors with this setup. A model hosted closer or a faster recognizer would help most.
- Not measured with a real voice.
