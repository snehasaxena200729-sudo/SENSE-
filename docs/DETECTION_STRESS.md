# Detection stress test (tools/stress_detection.py)

    python tools/stress_detection.py                  # everything, ~13 min on a laptop CPU, downloads COCO128 (7 MB) once
    python tools/stress_detection.py --logic-only     # no model runs, ~3 s (part of tools/run_checks.py)
    python tools/stress_detection.py --household-model models/household.pt   # with Sneha's real household model
    python tools/stress_detection.py --compare-botsort --report report.md

11,194 cases in 7 areas, plus the `frames` area (384 real-YOLO cases, before/after numbers for frame_pick.py):

| Area | Cases | What is checked |
| --- | ---: | --- |
| images | 2,048 | 128 COCO photos x 16 conditions (dim, dark, very dark, bright window, warm bulb, motion blur, out of focus, tilted 15/30 degrees, a hand over 30%/50%, 2x/3x further away, webcam grain, heavy JPEG). REAL yolov8s + a second model through household.py and household.Merger |
| frames | 384 | frame_pick.py before/after on REAL yolov8s: sharpest-frame pick while walking, low-light averaging (see "Blur and dark rooms") |
| tracking | 114 clips | moving-camera clips cut from the photos (pan, hand shake, walking closer, a motion-blur burst, a hand passing in front), REAL ByteTrack, and BoT-SORT for comparison |
| merge | 1,800 | household.Merger: same thing from both models, COCO dropping frames, household-only things, two things side by side, both models losing it, the two models disagreeing on the class |
| colour | 2,016 | the real colour classifier and read_colour() on 9 colours x 7 lights |
| distance | 2,016 | distance.py on a pinhole camera: 30 object kinds + people, true size and lens varied, tilt, box jitter, cut off by the frame |
| announce | 2,000 | the "is it real?" gate before something is said or remembered (class vote, smoothed score, MIN_CONFIDENCE, 4 frames with 60%), and notifier.py |
| scene | 1,200 | interactive/scene.py on random frames: hazards first, nothing invented, counts right, no unverified names |

**Read the image numbers as "which conditions hurt", not as accuracy at home.** COCO photos are
crowded and many labelled objects are small or half hidden; a desk at home is easier. The household
model is not in git, so `yolov8n.pt` stands in for it (only the classes both models share are kept);
on the Mac, pass `--household-model models/household.pt` for the real numbers.

## Results (18 Dec 2026, seed 0, all fixes in)

```
== images: 2048 cases (photo x condition), 6227 labelled SENSE objects (+1537 smaller than 24 px, not counted)
   Found = a box of the right SENSE class, IoU >= 0.5, at SENSE's announce threshold.
   condition           COCO  merged  boxed*  wrong boxes  dups
   original           53.1%   53.1%   72.6%           12     0
   dim room           50.6%   50.6%   68.5%           14     0
   dark room          41.6%   41.6%   55.5%           11     0
   very dark          29.6%   29.6%   43.3%            5     0
   bright window      45.2%   45.2%   61.9%           15     0
   warm bulb          51.6%   51.6%   70.9%           12     0
   motion blur        24.9%   24.9%   31.5%            9     0
   out of focus       35.5%   35.7%   49.9%           15     0
   tilted 15          41.1%   41.1%   57.5%           13     0
   tilted 30          28.9%   28.9%   41.0%           17     0
   hand over 30%      31.6%   31.9%   42.0%           10     0
   hand over 50%      22.9%   22.9%   28.1%           13     0
   2x further         51.0%   51.3%   66.9%            5     0
   3x further         50.0%   50.4%   64.5%            2     0
   grainy webcam      42.1%   42.1%   58.2%           13     0
   low quality         9.8%   10.0%   18.1%            2     0
   * boxed = found at score >= 0.25, under SENSE's announce threshold: tracked, not yet said
   ALL              37.6%  37.7%
   per class (all conditions, >= 32 objects), worst first: said / boxed at >= 0.25
     book         2.9% /  10.2% of 410
     bag          7.2% /  16.8% of 292
     chair        7.5% /  39.7% of 521
     phone       10.9% /  43.5% of 46
     bench       18.7% /  28.4% of 134
     bicycle     23.3% /  35.0% of 60
     bottle      24.7% /  35.7% of 182
     laptop      26.7% /  35.6% of 45
     bed         27.1% /  52.1% of 48
     plant       27.3% /  39.4% of 216
     table       27.5% /  48.8% of 207
     couch       28.1% /  47.9% of 96
     suitcase    32.8% /  39.3% of 61
     cup         34.2% /  42.8% of 292
     remote      46.1% /  48.3% of 89
     person      52.0% /  64.9% of 3290
     dog         56.9% /  65.4% of 130
     tv          65.6% /  71.9% of 32
     cat         82.8% /  87.5% of 64
   by object size: 24-48 px 13.4%, 48-96 px 26.8%, 96-200 px 51.1%, >200 px 63.7%
   wrong boxes by class: person 79, bottle 31, chair 13, cup 8, tv 7, cat 6, dog 6, phone 5
   the second model found 5 objects COCO missed (0.1% of all)
   failure patterns:
     - low quality: 43 points fewer objects found than in the original photos
     - hand over 50%: 30 points fewer objects found than in the original photos
     - motion blur: 28 points fewer objects found than in the original photos
     - tilted 30: 24 points fewer objects found than in the original photos
     - very dark: 23 points fewer objects found than in the original photos
   tracking: pan done (79 objects so far)
   tracking: shake done (148 objects so far)
   tracking: walk closer done (214 objects so far)
   tracking: blur burst done (302 objects so far)
   tracking: hand passes done (413 objects so far)

== tracking: 114 clips of 20 frames, 413 labelled objects, REAL ByteTrack (SENSE's default)
   clip         objects seen frames  kept 1 id id changes
   pan               79       76.7%      97.0%          3
   shake             69       61.9%      71.2%         45
   walk closer       66       65.9%      94.1%          3
   blur burst        88       68.3%      93.2%         17
   hand passes      111       58.1%      91.2%         15
   id changes by class: person 15, plant 4, cup 3, bag 2, bed 2, table 2
   tracking: pan done (79 objects so far)
   tracking: shake done (148 objects so far)
   tracking: walk closer done (214 objects so far)
   tracking: blur burst done (302 objects so far)
   tracking: hand passes done (413 objects so far)
   ... the same clips with SENSE_TRACKER=botsort (camera-motion compensation):
   clip         objects seen frames  kept 1 id id changes
   pan               79       82.1%      97.1%          2
   shake             69       69.7%      92.3%         11
   walk closer       66       69.9%      94.3%          4
   blur burst        88       69.4%      91.7%         18
   hand passes      111       58.9%      90.0%          9
   id changes by class: person 12, table 3, remote 2, chair 2, bed 2, dog 1

== merge: 1800 cases (clips of 6-20 frames through household.Merger)
   both see it          100.0% correct
   coco drops frames    100.0% correct
   household only       100.0% correct
   two side by side     100.0% correct
   both lose it         100.0% correct
   classes disagree     COCO says remote, household says phone: 100.0% kept as two boxes here (sense_master drops the weaker one when they overlap > 0.7)

== colour: 2016 cases (9 colours x 7 lights, rendered objects)
   spoken answer right (or 'A or B' with the right one, or an honest 'can't tell'):  92.8%
   raw colour word right:                                                   79.7%
   by light:  daylight 96.9%, warm bulb 67.0%, dim 95.1%, bright 99.0%, shadow across 100.0%, shiny highlight 95.5%, grainy 95.8%
   by colour: red 100.0%, orange 100.0%, yellow 86.2%, green 94.2%, blue 100.0%, purple 99.6%, white 85.7%, black 98.7%, gray 70.5%
   failure patterns (true colour, light -> said):
     - 32x white under warm bulb -> 'orange'
     - 32x gray under warm bulb -> 'orange'
     - 31x yellow under warm bulb -> 'orange'
     - 13x gray under shiny highlight -> 'white'
     - 13x green under dim -> 'black'
     - 12x gray under grainy -> 'white'
   with SENSE_COLOUR_WB=on (white balance from the frame, off by default): 96.9% right; warm bulb 98.3%, daylight 95.8%

== distance: 2016 cases (pinhole camera, lens 58-72 degrees, size within distance.py's ranges)
   true distance inside the spoken range:  96.8% (cut-off boxes: 98.2%, whole boxes: 96.6%)
   typical error of the middle value: 14% (90% of cases within 45%)
   'within arm's reach' said for something > 1.2 m away: 0; 'far away' for something < 2.5 m: 0
   outside the range, by class: person (whole) 11, bed (whole) 5, couch (whole) 5, gas stove (whole) 4, phone (whole) 4, suitcase (whole) 4, glasses (whole) 3, chair (cut off) 2

== announce: 1800 gate cases + 200 notifier runs of 120 s
   real object, steady            100.0% as expected, confirmed after 4 frames (median)
   real object, flickering class   81.0% as expected, confirmed after 4 frames (median)
   real object, missed frames      95.0% as expected, confirmed after 6 frames (median)
   phantom, low score             100.0% as expected
   phantom, one strong frame      100.0% as expected
   class swap after lock          100.0% as expected, confirmed after 4 frames (median)
     - 43x real object, flickering class: two names for one object
     - 8x real object, flickering class: a real bottle
     - 6x real object, missed frames: a real cup
     - 6x real object, flickering class: a real cup
     - 3x real object, missed frames: a real phone
     - 3x real object, missed frames: a real chair

== scene: 1200 random frames through interactive/scene.py (half concise, half detailed)
   concise   100.0% without a problem
   detailed  100.0% without a problem

== safety bars (11,194 cases, 802 s)
   PASS  no object left as two boxes after the merge (real photos)
   PASS  merge invariants hold (one id, stronger score, nothing invented, raw box findable)
   PASS  nothing further than 1.2 m is called 'within arm's reach'
   PASS  a phantom box is never confirmed
   PASS  nothing repeated inside its cooldown; safety never waits
   PASS  scene: hazards first, nothing invented, no unverified names
RESULT: PASS (11,194 cases)
```

## What the numbers say

* **Light and blur matter most.** Motion blur halves what is found (53% -> 25%), a very dark room
  costs 23 points, heavy JPEG 43. Distance up to 3x hardly matters for objects that stay above ~48 px.
* **SENSE's own thresholds are the biggest filter.** Chairs: 40% are boxed at score >= 0.25, but
  only 7.5% reach the 0.60 needed before SENSE *names* a chair (set after the phantom "orange chair" of
  the 18 Dec field test). Walk-into warnings are not affected: they start at 0.35 (continuity.py).
  Books (2.9%) and bags (7%) are rarely confirmed. These thresholds were tuned in the field, so they
  were NOT changed; lower them only after a home test.
* **Merging two models never leaves a duplicate** (0 in 2,048 real photo cases).
* **Tracking:** a shaking hand-held camera made ByteTrack give a new id to 29% of objects.
  BoT-SORT with camera-motion compensation (`SENSE_TRACKER=botsort`) cut that to 8%
  (45 -> 11 id changes), at about +13 ms per frame on a laptop CPU.
* **Colour:** a warm 2700 K bulb turns white, grey and yellow into "orange" (67% right).
  `SENSE_COLOUR_WB=on` corrects it from the frame's own tint: 98% right in the simulation.
* **Distance:** the true distance is inside the spoken range 97% of the time; nothing further than
  1.2 m was ever called "within arm's reach". Most misses: a seated person (posture guessed as
  standing) and big furniture seen whole.
* **Announcing:** real objects are confirmed after 4 frames (6 with missed frames); phantom boxes
  never. When the detector flickers between two classes (phone / remote) on 30% of frames, 14% of
  objects are confirmed under both names during the clip; "what do you see" now lists one name per
  object (see below).

## Blur and dark rooms: what was tried (all behind flags, off by default)

```
== frames: frame_pick.py before/after, REAL yolov8s (128 photos x 3 tests)
   walking, blur changing per frame    30.6% ->  38.4%   SENSE_SHARP_PICK=on, same YOLO budget
   dark room, camera still             41.6% ->  44.0%   SENSE_LOWLIGHT=on
   very dark room, camera still        29.8% ->  33.0%   SENSE_LOWLIGHT=on
```

| Tried | Result | Kept? |
| --- | --- | --- |
| Brighten a dark frame: CLAHE, automatic gamma, both | **worse**: dark room 40.8% -> 36.2 to 39.6%, very dark 30.1% -> 21.5 to 27.9%; also 0-2 points worse on normal photos. Brightening lifts the sensor noise with the picture | no |
| Average the last 4 still frames, then gamma (`SENSE_LOWLIGHT=on`) | dark room +2.4, very dark +3.2 points. Only while the camera is still and the frame is dark; crops for colour and faces still come from the real frame | flag |
| Sharpen (unsharp mask) a blurred frame | +1 point | no |
| Pick the sharpest frame of each group of 3 while walking (`SENSE_SHARP_PICK=on`) | +7.8 points with the same number of YOLO runs (picking with hindsight would give +14) | flag |
| Lower thresholds where it is safe (`SENSE_CONF_PROFILE=recall`) | see below | flag |

**Per-class thresholds** (original, dim and warm-bulb photos; "extra" = boxes at that score with no
label of any kind under them, a rough count of phantoms, since COCO labels are incomplete):

```
class      n    @0.25 rec/extra  @0.35        @0.45        @0.50        @0.60     SENSE now
person     648   81.0%/ 71   76.5%/ 38   70.4%/ 20   66.7%/ 19   59.3%/ 13   0.50
chair      102   67.6%/ 46   53.9%/ 36   35.3%/ 18   25.5%/ 12   12.7%/  3   0.60
book        84   21.4%/  0   15.5%/  0    9.5%/  0    7.1%/  0    4.8%/  0   0.50
bag         60   41.7%/  3   23.3%/  2   16.7%/  1   13.3%/  0   10.0%/  0   0.50
cup         54   70.4%/  8   61.1%/  3   59.3%/  1   59.3%/  0   50.0%/  0   0.50
plant       42   71.4%/  4   64.3%/  0   59.5%/  0   54.8%/  0   47.6%/  0   0.50
table       39   61.5%/  2   59.0%/  0   43.6%/  0   41.0%/  0   33.3%/  0   0.50
bottle      39   51.3%/ 24   41.0%/ 13   35.9%/  8   33.3%/  8   28.2%/  4   0.45
```

Chairs, people and bottles produce phantom boxes as soon as the threshold drops, so the field-tuned
values stay. Books, tables, plants, bags and cups gain a lot with no or almost no extra boxes:
`SENSE_CONF_PROFILE=recall` lowers only those (book/table/plant 0.35, bag 0.40, cup/bench 0.45).
Small sample (39 to 84 objects per class): try it at home before the demo.

## Bugs found and fixed

| Found by | Bug | Fix |
| --- | --- | --- |
| merge area, 100% of merged boxes | When the household model's score was higher, Merger copied it onto the COCO box. sense_master finds the detector's raw box by class AND score, so every such box fell back to ByteTrack's lagging Kalman box (the cause of an earlier false "person very close") | `Det.raw_conf` / `lookup_conf` keep the COCO score for the lookup |
| colour area, grainy light | Webcam grain gave single pixels strong random hues: grey things were called green or cyan | median filter before naming the colour in `read_colour()` (on; `SENSE_COLOUR_DENOISE=off` restores the old way) |
| review of the Ollama warm-up | The start-up warm-up sent no `num_ctx`; the first question asked with `num_ctx=2048`, and Ollama reloads a model when `num_ctx` changes, so the first answer paid for a second load and could time out | warm-up uses the same options as a question |
| scene/vocabulary checks | "bag" meant suitcase in the question layer, while sense_master calls backpacks and handbags "bag": "how many bags?" never counted a backpack | "bag" is its own class |
| scene/vocabulary checks | With the household model on, "what colour is my wallet?" was answered "I can't detect wallet" | one-word household classes are added to the question vocabulary at start-up |
| announce area | A phone that flickered to "remote" stayed in "what do you see" under both names for 2.5 s | one live entry per track id |
