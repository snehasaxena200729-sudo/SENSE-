# Spatial sound: a ping from where the item is

While SENSE guides you ("find my bottle", "take me to the door"), a soft ping plays through your
**earphones** from the direction of the item. Turn towards the sound:

| You hear | It means |
| --- | --- |
| Ping in your left ear | Item on your left: turn left |
| Ping in the middle, bright **"ding-ding"** | Item straight ahead: walk |
| Dull, lower ping | Item is **behind** you: turn round (the left/right side still tells you which way is shorter) |
| Pings getting faster and a little louder | You are getting closer (0.3 s apart at arm's length, 1.1 s from 3.5 m) |
| Slow, soft pings (every 1.6 s) | SENSE can't see it now; this is where it **last saw** it |
| No pings | SENSE doesn't know a direction yet: turn slowly, words will tell you when it sees it |

The spoken cues still come ("a little to your left, close", "within reach"). Pings only fill the
silence between them. Say **"pings off"** (or "turn off the beeps", "spatial sound off") for words
only, **"pings on"** to bring them back. The setting is remembered.

Code: `spatial_audio.py` (sound and pacing), `FindGuide.ping_target()` in `guidance.py` (where the
item is now) and the guidance block of the main loop in `sense_master.py`.
Tests: `tests/test_spatial_audio.py`, and 10,000 randomised cases in `tools/stress_spatial_audio.py`.

## How the direction is made

Ears locate sound with two differences between them (Rayleigh's *duplex theory*):

1. **Time (ITD).** The far ear hears it later. Woodworth's formula for a head of radius 8.75 cm:
   `ITD = (a / c)(θ + sin θ)`, up to 0.66 ms (29 samples at 44.1 kHz) at the side.
2. **Level (ILD).** The head shadows the far ear, mostly at high frequencies: an equal-power pan
   (the far ear never drops below about −13 dB, so the sound is "out there", not "inside one ear"),
   and a low-pass on the far ear going from 9 kHz ahead to 1.6 kHz at the side.

Those two cues can't tell 30° left from 150° left (the *cone of confusion*). Real ears use the outer
ear, which dulls sounds from behind. SENSE exaggerates that on purpose: behind = low-passed at
1.2 kHz and a musical fifth lower. Ahead (within 10°) = higher note and a double "ding-ding".

The direction comes from the guide's **world angle minus the heading now**, so between detections
the ping stays on the item while you turn (the same dead reckoning as the spoken "keep turning").

## Safety and timing rules

- Same rule as the spoken guidance: never while SENSE speaks or listens, never while a hazard alert
  is waiting or was said in the last 2 s. A cue that is about to be spoken stops a ping.
- At least 0.35 s after any speech ends, so a ping never sits on a word.
- One ping at once when the item is first seen ("there it is").
- No direction known, or "it should be in front of you but I can't see it" → no pings.

## Audio output (no new package)

PyAudio is already installed for the microphone. One PortAudio output stream opens on the first
ping, and its callback copies the ping's samples (no Python thread is added). If that fails, `afplay`
(macOS) plays a cached WAV; with no audio at all, pings stay off and words work as before.
Pings are cached at 5° steps (people can't hear finer than about 1–2° ahead and 10° at the side).

## The 10,000 test cases

```bash
python tools/stress_spatial_audio.py            # 10,000 cases, about a minute
python -m unittest tests.test_spatial_audio     # unit tests
```

| Suite | Cases | Checks on every case |
| --- | --- | --- |
| A Render | 2,500 | finite, no clipping, no click; louder ear and first ear on the item's side; time difference = Woodworth ±1 sample; behind duller than its front mirror; ahead = 2 bursts, else 1 |
| B Pacing | 2,500 | random 20 s timelines with speech / hazards blocking: never a ping while blocked or < 0.35 s after speech, no direction, or switched off; gaps ≥ the interval; closer = faster and louder |
| C Listener | 1,500 | a simulated listener that hears **only the samples** (cross-correlation for time, brightness for behind), turns with ±25 % error and ±4° noise; item anywhere, including behind; must face it (±10°) within 12 pings. Slowest: 5–6 pings |
| D Guide | 1,000 | real `FindGuide` sessions, noisy and missed detections, drifting heading: ping on the true side, "guide" while seen, "memory" while remembered, none when nothing is known |
| E Voice | 1,000 | "pings off / on" in many wordings; "find my phone", "stop looking", "turn on the light" never toggle pings; Hindi and Hinglish too; questions and "don't turn off" are not orders |
| F Player | 1,500 | pings, stops and new pings at random moments while the sound card asks for samples: no click, no lost start, silent soon after a stop, opens again when the earphones went away |

Result on seeds 1–3 (24 Dec): 10,000 / 10,000 passed each time.

**Full app, headless:** `python tools/spatial_sound_e2e.py` runs the real `sense_master.py` loop on
synthetic clips (fake YOLO, no camera) and records every ping. Bottle on the left → all pings from
−22°; right → +22°; ahead → 0°; "pings off" first → none; no "find" → none; never a ping in a frame
where SENSE spoke. 5 / 5 pass.

## Limits (say these in a demo)

- Connect the earphones **before** starting SENSE. If the sound output stops, SENSE opens it again at the next ping.
- Needs **earphones** (or headphones). Laptop speakers are too close together for left/right.
- Front/back comes from brightness, which takes a few pings to learn.
- Height is ignored, as in the spoken guidance.
- The direction is only as good as the heading estimate, which drifts after a lot of turning.
- Not yet checked by ear on the Mac: see `docs/PHYSICAL_TESTS.md` section 4c.
