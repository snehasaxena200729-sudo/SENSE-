# Scene descriptions ("What do you see?", "Describe the room in detail")

Everything here is **off by default**. With no flags set, SENSE answers exactly as before.

| Flag (environment) | Default | What it does |
| --- | --- | --- |
| `SENSE_SCENE=on` | off | "What do you see?", "Describe the room", "What's around me?" get a scene answer from `interactive/scene.py` (below) instead of the old list |
| `SENSE_SCENE_DETAIL=detailed` | concise | The level used when the question does not say ("in detail", "briefly") |
| `SENSE_VISION=on` | off | An offline picture model through Ollama describes the camera picture for "describe ... in detail" |
| `SENSE_VISION_MODEL` | moondream | Any Ollama model that takes images: `moondream`, `llava`, `llava-phi3`, `gemma3` ... |
| `SENSE_VISION_ALWAYS=on` | off | Use the picture model for every scene question, not only "in detail" |
| `SENSE_VISION_TIMEOUT` | 10 | Seconds to wait for the picture model before saying the YOLO description |
| `SENSE_COLOUR_WB=on` | off | Correct a warm bulb's tint before naming colours (see "Colour" below) |
| `SENSE_TRACKER=botsort` | bytetrack | BoT-SORT with camera-motion compensation: steadier track ids while the camera shakes |
| `SENSE_SHARP_PICK=on` | off | While walking, YOLO runs on the sharpest frame of each group of 3 (same budget): blur 30.6% -> 38.4% found |
| `SENSE_LOWLIGHT=on` | off | In a dark room with a still camera, YOLO sees the average of 4 frames: dark 41.6% -> 44.0%, very dark 29.8% -> 33.0% |
| `SENSE_CONF_PROFILE=recall` | (none) | Lower thresholds for books, tables, plants, bags, cups only (see docs/DETECTION_STRESS.md) |

## Try it

```bash
SENSE_SCENE=on python3 sense_master.py
#   "What do you see?"                 -> concise
#   "Describe the room in detail"      -> detailed
#   "Tell me everything"               -> detailed

# with the offline picture model (once, with internet: ollama pull moondream)
ollama pull moondream
SENSE_SCENE=on SENSE_VISION=on python3 sense_master.py
#   start-up prints "Picture model ready: moondream (offline, via Ollama)." and loads
#   it into memory at once, so the first question does not wait for loading
```

## What the scene answer says, in this order

1. **Hazards** you could walk into: in front of you (within 20 degrees) and within about 2 m,
   nearest first, or stairs anywhere ahead. "Careful: a chair in front of you, about 4 feet away."
2. **People**: names only for faces SENSE verified (never guessed), then "two people on your left".
3. **Furniture with what is on it**: "a table in front of you, with two cups and a laptop on it".
4. **Everything else**, grouped and counted, each with one relation to something bigger next to it:
   "a bottle left of the laptop", "two books on your left and in front of you".

**Concise** (default): hazards plus at most 3 more groups, about 3 seconds of speech.
**Detailed**: up to 8 groups, distances, the colour of small things, and doors.

Relations come from the boxes alone and are said from your point of view: "left of the laptop" means
further to your left than the laptop. "On" needs the object's base inside the top part of a table,
bed, couch, chair or bench box. These are image relations; SENSE cannot see depth, so a cup just
behind a table can be called "on" it.

## The picture model, and why it can't make things unsafe

- YOLO's hazard sentence is said **first, at once**, whatever the picture model will say.
- The model's text is cut to three short sentences (45 words). Sentences that say the way is
  "safe" or "clear", that name people, or that read text are dropped: SENSE never says "safe",
  never guesses names, and reads text only through the OCR path.
- After 1.5 s SENSE says "One moment, I'm looking." If the model is missing, fails, or takes
  longer than `SENSE_VISION_TIMEOUT`, SENSE says the YOLO description instead.
- Like the text model, it runs as a separate `curl` process polled once per frame: no new thread,
  the main loop never waits, and the picture goes only to Ollama on this computer.
- Warm-up: both models are loaded at start-up with the **same options** as a real question. Before,
  the text model's warm-up had no `num_ctx`, and Ollama reloads a model when `num_ctx` changes, so the
  first question paid for a second load and could time out.

## Colour under a warm bulb

`tools/stress_detection.py` found white, grey and yellow things called **orange** under a yellow
2700 K bulb in about 2 of 3 cases. With `SENSE_COLOUR_WB=on`, the frame's average colour is used as
the light's colour (most rooms average out to grey) and divided out before the colour is named
(gains limited to 0.6 to 1.7, and only when the frame has a clear tint). In the simulation this
lifted warm-bulb answers from 67% to 95% right without hurting daylight. It is off by default because
a room dominated by one strongly coloured wall can fool it; try it at home before the demo.
