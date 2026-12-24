# Demo script: 2 minutes

A spoken run sheet for judges. **Bold** lines are what you say to the judges;
"quoted" lines are what you say to SENSE (press space, wait for the beep).
Every step works offline. A longer 5-minute version is at the end.

## Set up before the judges arrive (10 minutes)

- [ ] `git pull`, then back up `sense_memory.db` (see "Private data" in the README).
- [ ] Table, 1 to 1.5 m from the camera, good light: a **potted plant**
      (or a second laptop: something that rarely moves, which SENSE uses as a
      landmark), your **phone** beside it (less than a hand's width apart), and
      a **bottle**. The laptop running SENSE can't be the landmark: it holds the camera.
- [ ] A **chair** 3 to 4 m away, in the direction you will walk.
- [ ] Run `python sense_master.py`. Hold the camera still on the table for 3
      seconds: the terminal shows a line like `📍 blue phone: on the table, to
      the left of the green plant`.
- [ ] **Don't** teach the phone or the bottle as "my phone" / "my bottle" for
      this demo. After a restart SENSE only calls a taught item "a phone that
      looks like yours" until you teach it again (so it never calls someone
      else's phone yours). It still notices, but says the softer *"This
      morning, your phone was next to the plant. A phone that looks like yours
      is now ..."*. Plain "the phone" gets the clear "was moved" sentence.
- [ ] Press **q** to quit. SENSE remembers everything in the database.
- [ ] Wi-Fi off. Volume up.

Rehearsed through the real SENSE loop, with the restart, by
`python tools/demo_rehearsal.py` (synthetic clips, no camera): the 0:30, 0:50,
1:10 (one chair warning) and "what changed today?" lines come out as written.
The camera, microphone and voice still need your real test.

### Using a phone as the camera

- Pass the phone's Wi-Fi video stream URL via `--source`, e.g. `python sense_master.py --source http://192.168.1.20:8080/video`.
- Connect the laptop to the **phone's hotspot** and stream at **720p** to keep latency low. SENSE always uses the newest picture; if it still lags, lower the resolution or frame rate in the phone app.
- Re-run `tools/validate_distance.py` with the phone (`python tools/validate_distance.py --images calib --person-height 1.70 --save`) because SENSE assumes a 65° field of view by default.
- Note: heading and turn directions still come from **optical flow** because the video stream has no gyroscope.

## The 2 minutes

| Time | You do | You say / SENSE says |
| --- | --- | --- |
| 0:00 | Hand the judge your phone | **"Before I start SENSE, please move my phone anywhere else on the table. Keep it in view, away from the plant."** |
| 0:10 | Run `python sense_master.py`, camera pointed at the table, held still | **"SENSE is an assistant for blind people. It runs entirely on this laptop: no internet, no cloud. It doesn't just detect things, it remembers where they were."** |
| 0:30 | Keep the camera still for 3 s | SENSE: *"The blue phone was moved in the last ... minutes: it was next to the green plant, now it is on the table, on your right."* <br> **"It noticed my phone was moved while it was switched off. For someone who can't see, that's the difference between finding the phone and searching the whole room."** |
| 0:50 | Turn about 90° away from the table | "**Where is the bottle?**" → *"The yellow bottle was on the table, 10 seconds ago. It is probably still there, on your left. To face it, turn about 90 degrees to your left."* <br> **"It answers from memory, and tells me which way to turn."** |
| 1:10 | Walk slowly toward the chair, camera forward | SENSE: *"Careful, a chair in front of you, about ... feet away."* <br> **"Safety warnings always come first, even in the middle of another answer."** |
| 1:30 | | "**Hindi mode**", then "**मेरा फोन कहाँ है?**" → the answer in Hindi (Lekha's voice). <br> **"It speaks Hindi and Hinglish too, still offline."** Say "**English mode**" after. |
| 1:45 | | **"It also knows people by face, finds rooms, gives walking directions at home, and sends an SOS to a guardian. Everything else stays on this laptop. Thank you."** |

## If something goes wrong

- **No sentence about the phone at 0:30:** say "**What changed today?**" → "Today, one thing changed: the phone was moved, ...". If still nothing, the phone stayed close to the plant (or another phone-like thing is in view); move it further away and say "**Where is the phone?**" instead.
- **No answer after speaking:** wait for the beep, then talk. The terminal shows what it heard.
- **Answers come in Hindi:** say "English mode".
- **Frozen or slow:** press **q** and run `python sense_master.py` again. The memory is kept.
- **Black camera picture:** another app is using the camera. Close Zoom or FaceTime.

## Questions you may get

- **"How does it know the phone moved while it was off?"** It remembers each
  thing's place in words that don't depend on where you stand: on the table,
  next to the laptop, in the kitchen. When it sees the phone again, it
  compares. It only speaks when the old landmark is in the same picture and
  clearly apart, so it doesn't cry wolf. See `docs/CHANGE_AWARENESS.md`.
- **"Is it 100% accurate?"** No camera system is. SENSE votes over several
  frames before it says anything, and says "I think" or "I'm not sure" rather
  than guess.
- **"Why not a cloud model?"** Privacy (it's a camera in someone's home), no
  internet needed, and no cost per use.
- **"How does it know which way I turned?"** From how the picture moves
  (optical flow). That drifts, so it says "about" and re-measures as you walk.

## Longer version (about 5 minutes)

Add these after 1:30, before the closing line:

| Say | SENSE should say | If not |
| --- | --- | --- |
| Put the phone face down: "Where is my phone?" | Still "your phone" (teach "this is the other side of my phone" during setup) | Say that line now and ask again |
| "Find my bottle", then turn toward it and walk up | "Keep turning", "Straight ahead, a few steps away", "within reach" | Say "stop looking" and start again closer |
| "Where am I?" | "You are in the kitchen" (teach the room by sight during setup) | Explain it says "not sure" rather than guess |
| "Take me to the mandir" (or any place on your plan), answer "at the main gate", then "ready" | One straight stretch at a time; the next when you turn | Say "next" if a turn isn't noticed |
| "This is my bottle", then "Where is my bottle?" | "I see your bottle ..." (personal items: one physical bottle, never every bottle) | Hold the bottle alone in view and say it again |
| "Help me" | "Sending an alert to your guardian ..." and whether it was sent | Without Telegram set up, it says honestly nothing was sent |
| "Who was here today?" | Names people recognised by face today | — |
