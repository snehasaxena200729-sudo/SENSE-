# Demo script (about 5 minutes)

This is a run sheet for showing SENSE to judges or visitors. Each step lists
what to say, what SENSE should answer, and what to do if it doesn't. Every
step works offline.

## The day before

- [ ] `git pull`. Back up `sense_memory.db` first: see "Private data" in the README.
- [ ] `python tools/doctor.py`. Fix every **FAIL**. Read the **WARN**s: a dark
      room and a missing Lekha voice matter most.
- [ ] Run SENSE once **with internet**, so every model is on disk. Then switch
      Wi-Fi off and run it again. Everything must still work.
- [ ] Teach the props:
      - "This is my phone", then turn the phone over and say "this is the other side of my phone".
      - "This is my bottle".
      - "This is <your name>": look at the camera for about 2 seconds.
- [ ] Teach the demo room by sight. Stand in the middle, say "this room is the
      kitchen" (or whichever room it is), and turn slowly once.
- [ ] Optional: a guardian Telegram chat, set up in the dashboard, so the SOS
      step really sends a message.
- [ ] `python tools/accuracy_report.py --cases 2000`. Keep the numbers ready for
      the "how accurate is it?" question (see `docs/ACCURACY.md`).

## On the table

A phone, a bottle and a cup, about 1 to 1.5 m from the camera, in good light.
A chair 3 to 4 m away, in the walking direction for step 6.

## The run (say each line after the beep: press space, wait for the beep)

| # | Say | SENSE should say | If not |
| --- | --- | --- | --- |
| 1 | "What do you see?" | The phone, bottle and cup, with rough distances | Move closer, switch the light on. YOLO struggles with small things far away |
| 2 | "Where is my phone?" | "Your phone is ... on your left/right/in front" | Hold the phone flat and fully in view, then ask again |
| 3 | Put the phone face down, then: "Where is my phone?" | Still "your phone" (it was taught from both sides) | Say "this is the other side of my phone" and repeat |
| 4 | Turn about 90° away. "Find my bottle." | The memory sentence: "I last saw it ... Turn about 90 degrees to your right" | Turn back slowly. It switches to live cues when the bottle is in view |
| 5 | Turn slowly toward it, then walk up | "Keep turning", "Straight ahead, a few steps away", "within reach" | Say "stop looking" and start again closer |
| 6 | Walk toward the chair | **One** warning, about 1.5 to 2 m before it: "Careful, a chair in front of you ..." | Point out that hazards always come first, even during guidance |
| 7 | "Where am I?" | "You are in the kitchen" (or "I think ...") | Explain it needs teaching once per room, and it says "not sure" rather than guess |
| 8 | "Take me to the mandir" (or any place on your plan) | "Where are you now?". Answer "at the main gate". Then "Stand with your back to the main gate. Then say ready." | Say "stop", then use the full sentence: "take me to the mandir from the main gate" |
| 9 | "Ready", then walk and turn as told | Each straight stretch, and the next one by itself when you turn | Say "next" if a turn isn't noticed |
| 10 | "Hindi mode", then "मेरा फोन कहाँ है?" | The answer in Hindi (Lekha's voice) | "English mode" switches back. Without Lekha it answers in English |
| 11 | "English mode", then "Help me" | "Sending an alert to your guardian ..." and it says whether it was sent | Without Telegram set up, it says honestly that nothing was sent |
| 12 | "Who was here today?" | Names people recognised **by face** today | — |

## What to say about it (30 seconds)

- **Private and offline.** Camera, speech recognition and all AI run on the
  laptop. Only an SOS goes out, and only to the guardian you chose.
- **It remembers, it doesn't just detect.** It remembers where things were and
  who was there, and in which room, across restarts.
- **Honest.** It says "I think" or "I'm not sure" instead of guessing.
  - In 10,000 simulated homes it never told anyone they were in the wrong room.
  - Another phone was never called "my phone".
- **Safety first.** Hazard warnings interrupt everything else.

## Questions you may get

- **"Is it 100% accurate?"** No camera system is. SENSE keeps a label steady
  across frames: the detector alone gets about 79% of frames right, SENSE gets
  98% in the simulation. It also says when it is unsure. Real-camera numbers:
  `python tools/accuracy_report.py clip ...`.
- **"Why not a cloud model?"** Privacy (a home camera), no internet needed, and
  no per-use cost.
- **"How does it know which way I turned?"** The camera's optical flow. It
  drifts, so SENSE says "about" and re-measures while you walk straight.

## If something goes wrong on stage

- **No answer after speaking:** wait for the beep before you talk. The terminal
  shows what Whisper heard.
- **Everything is transcribed in Hindi:** say "English mode".
- **Frozen or laggy:** press **q** and run `python sense_master.py` again. The
  memory is kept in the database.
- **Camera picture black:** another app is using the camera. Close Zoom or
  FaceTime.
