"""
tools/fake_yolo.py - a stand-in for ultralytics.YOLO that "detects" solid
coloured boxes drawn into synthetic clips. For checking SENSE's own logic
end to end (memory, events, whereabouts, change awareness, speech) on a
machine without real photos of the scene you need.

Each colour in MARKERS is one object class. A frame's boxes are the bounding
boxes of the pixels close to that colour, with a fixed track id
per colour (ByteTrack keeps ids for still objects, so this is realistic).

    import tools.fake_yolo; tools.fake_yolo.install()   # before sense_master imports YOLO

The scene model (doors/stairs) gets no classes, so SENSE turns it off, as it
does when that model is missing.
"""
import cv2
import numpy as np

# COCO ids and names used by SENSE (ultralytics' model.names)
NAMES = {0: "person", 39: "bottle", 56: "chair", 58: "potted plant", 59: "bed",
         60: "dining table", 62: "tv", 63: "laptop", 67: "cell phone"}

# BGR colour -> COCO class id. Picked far apart, and so that SENSE's colour
# reader gives them stable colour names.
MARKERS = {
    (200, 60, 30): 67,     # phone: blue
    (40, 90, 150): 60,     # table: brown
    (225, 225, 225): 59,   # bed: white
    (30, 150, 30): 58,     # plant: green
    (30, 30, 200): 56,     # chair: red
    (0, 200, 230): 39,     # bottle: yellow
}


class _List(list):
    def tolist(self):
        return list(self)

    def cpu(self):
        return self

    def numpy(self):
        return np.array(self)


class _Box:
    def __init__(self, cls_id, tid, conf, xyxy):
        self.cls, self.id, self.conf = [cls_id], [tid], [conf]
        self.xyxy = [xyxy]


class _Boxes:
    def __init__(self, boxes):
        self._b = boxes
        self.id = _List(b.id[0] for b in boxes) if boxes else None
        self.cls = _List(float(b.cls[0]) for b in boxes)
        self.conf = _List(b.conf[0] for b in boxes)
        self.xyxy = _List(b.xyxy[0] for b in boxes)

    def __iter__(self):
        return iter(self._b)

    def __len__(self):
        return len(self._b)


class _Result:
    def __init__(self, boxes):
        self.boxes = boxes


def detect(frame):
    out = []
    for colour, cls_id in MARKERS.items():
        # clips are video-compressed, so colours are only close, not exact
        diff = np.abs(frame.astype(np.int16) - np.array(colour, np.int16)).sum(axis=2)
        mask = (diff < 60).astype(np.uint8)
        mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))   # drop stray edge pixels
        if mask.sum() < 200:
            continue
        ys, xs = np.nonzero(mask)
        # one object per colour is enough for these scenes
        out.append(_Box(cls_id, 100 + cls_id, 0.9,
                        [float(xs.min()), float(ys.min()), float(xs.max() + 1), float(ys.max() + 1)]))
    return out


class FakeYOLO:
    def __init__(self, path="", *a, **kw):
        self.scene = "oiv7" in str(path)
        self.names = {} if self.scene else dict(NAMES)

    def add_callback(self, *a, **kw):
        pass

    def track(self, frame, *a, **kw):
        return [_Result(_Boxes([] if self.scene else detect(frame)))]

    def predict(self, frame, *a, **kw):
        return self.track(frame)

    __call__ = predict


def install():
    import ultralytics
    ultralytics.YOLO = FakeYOLO
