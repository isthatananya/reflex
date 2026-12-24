# Architecture

```
   Chromium                                                microphone or clip
      |  screencast 30 fps, element table                        |  16 kHz PCM
      v                                                          v
 +-----------+                                             +-----------+
 |  observe  |                                             |  listen   |
 | 1-slot box|                                             | STT socket|
 +-----------+                                             +-----------+
      | latest encoded frame                                     | partial, final
      | latest element table, change signal                      | end of turn
      v                                                          v
 +---------------------------------------------------------------------+
 |                            shared State                             |
 +---------------------------------------------------------------------+
      |  frame + table + transcript                 ^
      v                                             | stale drop, more steps
 +-----------+   commands tagged with         +-----------+
 |   infer   |   generation, table version,   |  execute  |
 | 1 in      | -----------------------------> | gate,     |
 | flight    |   frame, transcript            | live check|
 +-----------+                                +-----------+
                                                    | CDP mouse and key events
                                                    v
                                                Chromium
```

All four are asyncio tasks in one process and share one `State` object. Only JPEG encoding leaves the event loop, on a thread.

## The loops

**observe** (`observe.py`, `inject.js`). `Page.startScreencast` pushes JPEG frames, each acknowledged at once. A new frame overwrites the one in the box. An encoder keeps a 768 px copy ready to send. Injected JS gives each visible interactive element a permanent `data-agent-id` and pushes a new versioned table 50 ms after the DOM settles. Elements hidden behind something else are left out.

**listen** (`listen.py`). Audio streams over one persistent websocket. A local silence detector asks for the text after 150 ms of quiet and ends the turn after 450 ms, or 900 ms after an open word such as "no" or "and". If speech resumes in between, the pieces are joined into one instruction.

**infer** (`infer.py`). Runs only while an instruction is active. It starts on a partial transcript of three or more words, with one request in flight at most. If earlier words are revised, the request is cancelled and restarted. Output is parsed line by line as it streams, and each command is queued with its generation id.

**execute** (`execute.py`). Holds speculative commands until end of turn, then looks up each target in the live page right before acting.

## The four hard parts

**1. 30 FPS screen, slow model.** The one-slot box is the back pressure. Nothing queues, so a slow model costs skipped frames and never adds delay. When a request starts, it takes the newest encoded frame and the newest element table.

**2. The page changes while the model is thinking.** Commands name an element, not a place. Right before dispatch the executor finds that element in the live DOM. If it moved, the click goes to where it is now. If it is gone, hidden or covered, the command is dropped, logged as `stale_drop`, and a new inference runs on the current page. Every command in a batch gets the same check. A small gap remains between the check and the click, a few milliseconds of local CDP traffic.

**3. The user changes the instruction mid-sentence.** Speculative output never acts on its own. At end of turn, its transcript must equal the final one, ignoring case and punctuation. If not, the batch is dropped and inference reruns on the final text. Each new generation makes older ones stale. New speech after the turn has ended replaces whatever is still running.

**4. Staying aware without spending credits.** Frames, the element table and the change signal are local and free. With no active instruction there are no model calls. During one, the screenshot is attached only when no visible element's label was spoken, because a spoken label usually makes the element table enough. The recognizer socket stays open and does bill for connected time.

## Baseline

`baseline.py` waits for end of turn, takes a full resolution PNG, opens a new client, waits for the whole reply and clicks raw coordinates, repeating until DONE. It shares the model, speech path, end-of-turn setting, prompt rules and dispatch code.

## Why a browser over CDP and not the full desktop

CDP gives three things in one place: pushed frames, a live element tree, and input events. The stale check depends on the element tree, because it needs to ask "where is this thing now" in about a millisecond.

A desktop version would need:
- Capture through Windows Graphics Capture, ScreenCaptureKit or PipeWire, with dirty rectangles as the change signal.
- An element source: UI Automation, AX or AT-SPI. These are slower and missing in many apps, so a local detector would have to fill gaps, with ids kept stable by tracking.
- For targets with no accessibility node, a check that the pixels around the target still match before clicking.
- OS input injection, plus a permission model, since a wrong click can reach anything.

The box, generation ids and commit gate would carry over unchanged.

## Limits

- Chromium only, top-level document only. Elements inside iframes and closed shadow roots are not seen.
- Dropdown options are set through the DOM, because native select popups are not part of the page.
- The silence detector uses a simple energy threshold. A loud room will delay end of turn.
- Typed text and page contents are sent to the model provider. Password field values are not.
