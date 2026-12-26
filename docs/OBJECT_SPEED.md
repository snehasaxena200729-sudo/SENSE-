# Faster object finding

Finding objects (`yolov8s.pt`) was 61% of SENSE's working time per camera picture. This page
says what makes it faster, how much, and what each step costs in missed objects.

## Turn it on

    python tools/speed_objects.py          # once, a few minutes, with SENSE closed
    python tools/speed_objects.py --off    # back to the normal model

It runs the **same model** on every fast engine that works on this computer, compares each with the
normal one on 128 photos, and turns on the fastest that is at least 1.3x faster, finds at most 1%
fewer objects and draws hardly more wrong boxes. The engines:

- **mps:** the graphics chip of an Apple Mac. Nothing to install.
- **coreml:** the Neural Engine of an Apple Mac. Needs `pip install coremltools` on Python 3.13 or
  older. On newer Python versions pip installs it without its compiled part ("BlobWriter not loaded"),
  so it is skipped.
- **openvino:** the processor of any computer. Needs `pip install openvino`.
 After an Ultralytics
update SENSE goes back to the normal model and asks for a new check. `SENSE_FAST_OBJECTS=off`
turns it off for one start. With an NVIDIA card nothing changes (`hardware.py`).

`SENSE_STILL_SKIP=on` (off by default) also leaves out detector runs while the camera is still and
nothing in the picture changes (`StillSkip` in `frame_pick.py`). It still looks twice a second, at
once when something changes, and on every frame while a person is in view, during "find my ...",
while learning a face and while the gas is on.

## Per picture: how fast is one look? (measured 26 Dec 2026)

Cloud computer, 4 Xeon cores with AMX, no graphics card. Time: 1280x720 pictures. Objects: 400
COCO val2017 photos the model was not trained on, 1,364 labelled SENSE objects, at SENSE's own
announce thresholds. "Newly missed" = of the 756 objects found today, how many are no longer found.

| Model, picture size, engine | ms | Speedup | Found | Newly missed | Wrong boxes |
| --- | ---: | ---: | ---: | ---: | ---: |
| yolov8s 640, PyTorch (today) | 73.9 | 1x | 756 | 0 | 60 |
| **yolov8s 640, OpenVINO** | **14.1** | **5.2x** | **752** | **7** | **59** |
| yolov8s 480, OpenVINO | 9.9 | 7.5x | 678 | 118 | 50 |
| yolov8n 640, OpenVINO | 8.8 | 8.4x | 583 | 198 | 37 |
| yolov8s 320, OpenVINO | 6.4 | 11.5x | 561 | 230 | 29 |
| yolov8n 480, OpenVINO | 6.7 | 11.1x | 535 | 240 | 29 |
| yolov8n 320, OpenVINO | 4.8 | 15.5x | 414 | 365 | 15 |
| yolov8n 160, OpenVINO | 2.9 | 25.4x | 222 | 537 | 6 |

Only the second row is used. Every step after it misses at least 118 objects that SENSE finds today
(16%), and the fastest one misses 71%. 100x would need 0.7 ms per picture.

## Per camera frame: how much work in the real loop?

The real `sense_master.py` loop on a 35-second made-up clip (520 frames at 15 per second: 8 s
walking, then standing still, a bottle appears at 20 s). Cost = all object finding divided by all frames.

| | Detector runs | ms per run | ms per frame | Less work |
| --- | ---: | ---: | ---: | ---: |
| today | 432 | 50.5 | 43.0 | 1x |
| fast engine | 432 | 16.8 | 14.9 | 2.9x |
| fast engine + `SENSE_STILL_SKIP=on` | 119 | 16.9 | 5.1 | 8.4x |

SENSE gave the same answers to "what do you see" with the fast engine. With skipping it saw the
same things, but called the new bottle white instead of brown: colours are voted over fewer looks.

The saving from skipping depends on how still the scene is. While nothing changes it is 2 runs a
second instead of 15, so about 22x less work together with the fast engine (calculated). While
walking it saves nothing.

What skipping missed: in 80 still clips with an object pasted in at a random moment, every-frame
detection found 28 of the new objects; skipping found the same 28, none later. Between looks, 3.5%
of single-frame sightings (124 of 3,571) were not in the newest result; part of that is the detector
itself flickering. These clips are photos with camera noise, not real video, which is why it is off
by default.

## On the Mac

Not measured yet: CoreML and the graphics chip (mps) work only on macOS. SENSE uses the Mac's processor today, because
Ultralytics never picks the Mac's graphics or Neural Engine by itself. Ultralytics' own source
says the Neural Engine is about 5x faster than the processor. `tools/speed_objects.py` prints the
real numbers for that Mac.
