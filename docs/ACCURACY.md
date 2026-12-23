# How accurate is SENSE?

`tools/accuracy_report.py` reports SENSE's accuracy as percentages. It has two
parts.

## 1. Simulated: 10,000 cases per area (runs anywhere)

    python tools/accuracy_report.py              # about 80 seconds
    python tools/accuracy_report.py --only nav personal --cases 2000 --seed 7
    python tools/accuracy_report.py --json results.json

`tools/run_checks.py` also runs it. It fails if a safety bar breaks:
- SENSE says "You are in X" in the wrong place.
- Another phone is called "my phone" in more than 0.5% of frames.
- A simulated walk does not arrive.

Results on 16 Dec 2026 (seed 2026):

| Area | What is simulated | Result |
| --- | --- | --- |
| Object class | 10,000 tracked objects. On up to 35% of frames, the detector says the wrong class (phone/remote, cup/bowl, ...) | Detector alone: 79.0% of frames right. **SENSE's held class: 98.3%** |
| "My phone" | 10,000 cases of teaching "my phone", then 40-120 frames. The phone flips to "remote", the light drifts or changes suddenly, the camera moves, and often another phone is in view | **Your phone named in 99.6% of frames** (from the first frame in 100% of cases). **The other phone was called yours in 0 of 482,191 frames** |
| Rooms | 10,000 homes of 2-8 taught rooms, with blur, junk frames and glimpses of other rooms, plus places you never taught | In a taught room: about 80% "You are in X", 16% "I think you are in X", 4% "not sure". In an untaught place: 99.9% name no room. **"You are in X" was wrong 0 times** |
| Directions | 10,000 walks on your floor plan, with camera heading noise and drift. Also 10,000 spoken start answers ("I'm in the room on the bed", "near the temple in the hall", Whisper-style capitals) | **100% arrived. 100% of start answers understood** (or answered with "which bed?") |

**What these numbers mean.** They test SENSE's own logic on a *simulated*
camera and detector. They are not the accuracy of the camera in your house.
YOLO can miss an object completely, for example in the dark, when it is far
away, or when it is half covered. No held class can fix a frame where nothing
was detected. That is why SENSE says "I'm not sure" rather than guessing.

## 2. Your own clips on the Mac (real camera, real YOLO)

    # 1. record 20 seconds: hold your phone in view, turn it, move it, change the light
    python tools/accuracy_report.py record phone.mp4 --seconds 20

    # 2. score it
    python tools/accuracy_report.py clip phone.mp4 --expect "cell phone"
    python tools/accuracy_report.py clip phone.mp4 --expect "cell phone" --item "my phone"

The `clip` command reports:
- **found in N% of frames**: how often YOLO saw the object at all.
- **detector class right**: frames where YOLO itself said "cell phone".
- **SENSE held class right**: the same frames after SENSE holds the class steady.
- With `--item`: SENSE teaches "my phone" on the first clear frame, then
  reports how many later frames say "my phone".

To check rooms on your own photos, use `tools/mapping_eval.py TEACH_DIR QUERY_DIR`
(see the top of that file).

## What raises accuracy in practice

- **Light.** Most misses happen in dim light. Switch the room light on.
- **Teach from several sides.** "This is my phone", then turn it over and say
  "this is the other side of my phone".
- **Teach every room by sight.** Stand in the middle of the room, say "this room
  is the kitchen", and turn slowly.
- **Things you hold up to the camera** (held.py, 20 Dec). A small-object box that
  touches a person and is close to the camera counts as held: it gets a box from a
  lower score (0.28, the back of a phone scored 0.31), a squat "phone" is called a
  bottle (a jar is not phone shaped), a thin "toothbrush" is called a pen (the standard
  model has no pen class), and held things never trigger "Careful, ... right in front
  of you". The real cure for a thing the models keep misnaming is photos of it in the
  household model (Roboflow): add 30-50 photos of it, in the hand, from both sides.
- **Keep the object in the frame.** A phone held at the edge of the picture,
  or mostly covered by a hand, is hard for any detector.
