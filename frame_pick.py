"""
frame_pick.py - give the detector better pictures in the two conditions where
tools/stress_detection.py measured it failing most (18 Dec): motion blur
(25% of objects found, against 53% in a sharp picture) and dark rooms (30%).
All are off by default. StillSkip, below, saves work instead.

SharpPicker  (SENSE_SHARP_PICK=on)
    Without an NVIDIA card (hardware.py; with one, YOLO looks at every frame),
    SENSE runs YOLO on every 3rd frame (frame_count % 3) while the camera moves,
    whatever that frame looks like. Walking makes the blur change from frame to
    frame (head bob, steps), so a fixed choice often lands on the most blurred
    one. SharpPicker keeps the same budget - one run per 3 frames - but within
    each group of 3 it runs on the first frame that is at least as sharp as
    the median of the last 9 frames, and on the 3rd frame if none was.
    Sharpness = variance of the Laplacian of a 320x180 grey copy (~1 ms).
    Stress test (128 photos, blur changing per frame): 27% -> 37% of objects
    found (choosing the sharpest of 3 with hindsight would give 42%).

LowLight  (SENSE_LOWLIGHT=on)
    Brightening a dark picture (gamma, CLAHE) did NOT help YOLO in the stress
    test - it brightens the sensor noise too (dark room 41% -> 36-40%).
    What helps is less noise: while the camera is still and the room is dark,
    the detector gets the average of the last 4 frames (noise drops by half),
    then a gentle automatic gamma. Dark room 41% -> 44%, very dark 29% -> 33%.
    Only while still (averaging a moving picture smears it), only when the
    frame is dark, and the crops SENSE keeps (colour, faces) still come from
    the real frame.

StillSkip  (SENSE_STILL_SKIP=on)
    While the camera is still SENSE runs YOLO on every frame, even when nothing in
    the picture changes. StillSkip leaves out runs while the picture looks the same
    as the one YOLO last saw. It compares small grey copies in 8x8 blocks, so
    something small or slow still counts as a change. YOLO always runs
    for SETTLE_RUNS frames after a change (names need several frames to settle), at
    least every REFRESH_S, and on every frame while a person is in view or SENSE is
    busy with something that needs fresh boxes. Numbers: docs/OBJECT_SPEED.md.
"""
import os
from collections import deque

import numpy as np

try:
    import cv2
except Exception:          # pragma: no cover
    cv2 = None


def _on(name, env=None):
    env = os.environ if env is None else env
    return str(env.get(name, "off")).strip().lower() in ("1", "on", "yes", "true")


def sharpness(gray):
    """Variance of the Laplacian on a small copy (higher = sharper)."""
    small = cv2.resize(gray, (320, 180), interpolation=cv2.INTER_AREA)
    return float(cv2.Laplacian(small, cv2.CV_32F).var())


class SharpPicker:
    WINDOW = 3
    HISTORY = 9

    def __init__(self, enabled=None, every_frame=False):
        self.enabled = _on("SENSE_SHARP_PICK") if enabled is None else enabled
        self.every_frame = every_frame    # an NVIDIA card is fast enough to look at all of them
        self.hist = deque(maxlen=self.HISTORY)
        self.pos = 0              # place in the current group of WINDOW frames
        self.ran = False          # YOLO already ran in this group
        self.last = None

    def should_run(self, gray, frame_count, stable):
        """True when YOLO should run on this frame. Disabled: SENSE's old rule."""
        if not self.enabled:
            return stable or self.every_frame or frame_count % self.WINDOW == 0
        s = sharpness(gray)
        self.last = s
        if stable:
            self.hist.append(s)
            self.pos, self.ran = 0, False
            return True
        med = float(np.median(self.hist)) if len(self.hist) >= 3 else None
        self.hist.append(s)
        last_of_group = self.pos == self.WINDOW - 1
        run = not self.ran and (last_of_group or (med is not None and s >= med))
        self.ran = self.ran or run
        self.pos += 1
        if self.pos >= self.WINDOW:
            self.pos, self.ran = 0, False
        return run


class LowLight:
    FRAMES = 4
    DARK_V = 70            # median grey level below this counts as a dark room
    TARGET = 0.40          # gamma lifts the median to about 40% grey

    def __init__(self, enabled=None):
        self.enabled = _on("SENSE_LOWLIGHT") if enabled is None else enabled
        self.buf = deque(maxlen=self.FRAMES)
        self.active = False

    def frame_for_detector(self, frame, gray, stable):
        """The picture YOLO should look at (the same frame when not needed)."""
        if not self.enabled:
            return frame
        v = float(np.median(gray[::8, ::8]))
        if not stable or v >= self.DARK_V or (self.buf and self.buf[-1].shape != frame.shape):
            self.buf.clear()
            self.active = False
            return frame
        self.buf.append(frame)
        self.active = True
        out = frame if len(self.buf) == 1 else \
            np.mean(np.stack(self.buf).astype(np.float32), axis=0).astype(np.uint8)
        g = min(1.0, max(0.35, np.log(self.TARGET) / np.log(max(v, 1.0) / 255.0)))
        if g < 0.98:
            lut = np.clip(((np.arange(256) / 255.0) ** g) * 255, 0, 255).astype(np.uint8)
            out = cv2.LUT(out, lut)
        return out


class StillSkip:
    SIZE = (320, 176)      # small copy, a multiple of BLOCK
    BLOCK = 8
    CHANGE = 5.0           # grey levels one block may differ (sensor noise averages out to < 1)
    SETTLE_RUNS = 15       # sense_master keeps the last 15 votes per track
    REFRESH_S = 0.5        # answers count a sighting as "now" for 1.2 s (interactive/config.py)

    def __init__(self, enabled=None):
        self.enabled = _on("SENSE_STILL_SKIP") if enabled is None else enabled
        self.seen = None          # small copy of the last picture YOLO looked at
        self.settled = 0          # runs in a row on an unchanged picture
        self.last_run = -1e9

    def _changed(self, small):
        if self.seen is None:
            return True
        d = small - self.seen
        d -= np.median(d)         # the camera's exposure drifts a little all the time
        h, w = small.shape
        blocks = d.reshape(h // self.BLOCK, self.BLOCK, w // self.BLOCK, self.BLOCK).mean(axis=(1, 3))
        return float(np.abs(blocks).max()) > self.CHANGE

    def skip(self, gray, stable, now, busy=False):
        """True when YOLO can be left out on this frame. Call it only for frames YOLO would run on."""
        if not self.enabled:
            return False
        if not stable or busy:
            self.seen, self.settled = None, 0
            return False
        small = cv2.resize(gray, self.SIZE, interpolation=cv2.INTER_AREA).astype(np.float32)
        changed = self._changed(small)
        if not changed and self.settled >= self.SETTLE_RUNS and now - self.last_run < self.REFRESH_S:
            return True
        self.settled = 0 if changed else self.settled + 1
        self.seen, self.last_run = small, now
        return False
