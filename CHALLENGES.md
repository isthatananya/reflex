# Challenges log

Running log: what broke, what we tried, what fixed it.

## Model probe
- Only Fireworks and AssemblyAI keys were on hand, so both candidates came from Fireworks. 5 labelled calls per mode.
- Measured from India: DeepSeek V4.1 Flash ultrafast p50 895 ms to the first command (max 1526), GLM 5.3 Flash ultrafast p50 1023 ms (max 6545). Both 5/5 correct with ids and with pixel coordinates. Picked DeepSeek.
- A call costs about 0.9 s, so waiting for the end of speech before calling can never act in under a second. Speculation has to hide the call inside the speech.

## Screencast rate
- Page.startScreencast only sends a frame when the page repaints, so a static page gives almost no frames. The test app has a small live strip that repaints constantly, which gave 60 fps. We take every second frame for a 30 fps stream.

