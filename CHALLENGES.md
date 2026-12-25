# Challenges and how I fixed them

So, this is kinda my report typish for what worked and what broke for Reflex. Some of it is still not fixed and I've mentioned where.

## 1. The page moves while the model is still thinking

The usual loop takes a screenshot, the model says click at this x, y, and by the time it clicks the page has already moved. It got 9 of 48 clicks wrong and all 9 were this. Lowkey funny that 3 of them it caused itself, it deleted a row, the list moved up, and then it clicked where the green button used to be.

So I stopped using coordinates. Every button gets an ID, and right before clicking Reflex looks up where that element is now. That gave 0 wrong clicks out of 48. When I ran Reflex with coordinates instead, it failed the same way in 7 of 36 runs.

## 2. Changing your mind mid-sentence

If I say "click the red, no, the blue button", there's a small pause after "no". My first silence cutoffs were too short, so it thought I was done and would have clicked red. 300 ms split 9 of 24 instructions in half and 450 ms split none, so I went with 450.

Tuff that 450 ms gets added to every single command.

## 3. Random ahh Delete

Some runs were just timing out after 20 seconds. Basically, after I force the speech recognizer to finish, it sometimes sends a leftover word like "Delete." even though nobody said anything. Reflex took it as a new command and the next real one got ignored. Now it ignores the recognizer until it actually hears sound again.

## 4. A test that fooled me

I start calling the model while the person is still talking, to save time. When I turned that off it looked faster, 1230 ms against 1313 ms, which didn't make sense to me. The problem was I ran them at different times, and the model's speed keeps changing. So I ran them again taking turns, and the difference was too small to say it really helps. It also makes around twice as many model calls.

## 5. 30 frames a second but a slow model

The model can't keep up with 30 frames a second, so I only keep the latest one. And it only sends a screenshot if the button's name wasn't in what the person said, which made it 90 ms faster. In the main benchmark it captured 4,945 frames and sent only 10. My test pages have text on every button though, so on a site with only icons this won't help as much.

## 6. It works on my real voice, but not on bad internet

The benchmark uses a synthetic voice. I also tried it with my own voice and it clicked the right button both times, but the second one took about 2.4 seconds, my internet was really bad at that point. In fact, I ran the test clips on that same connection and 15 of 42 commands got no transcript at all, so Reflex just did nothing. I tried making it ask the recognizer again but it didn't help, so for now you have to say it again.

## 7. I didn't get under 1 second

I got 1.1 seconds at the median, and 8 of 36 runs were under a second. The usual loop on the same model took 1.66 seconds and never got under.

What's left is mostly around 460 ms to know the person has stopped talking and around 640 ms for the model. My own code takes about 3 ms. If I had more time I'd try a faster speech recognizer and a model hosted closer to India.
