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

