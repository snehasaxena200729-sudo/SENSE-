"""
household.py - Sneha's own household-object model, run BESIDE the COCO model.

The model was trained in Roboflow ("household-object-detection", YOLO26 Small,
mAP50 92.7%, Dec 2026) and downloaded as a .pt file ("Download Weights").
SENSE runs it on the same frames as yolov8s.pt, with its own ByteTrack, and the
two lists of boxes are merged before SENSE's usual checks:

  * its class names become SENSE names ("cell_phone" / "Mobile" -> "phone"),
  * its track ids are moved up by ID_OFFSET so they never clash with COCO's,
  * when both models see the same kind of thing in the same place, ONE box is
    kept, under one steady track id (see Merger), so nothing is said twice.

Where the weights are looked for, first match wins:
    --household-model PATH   (command line)
    SENSE_HOUSEHOLD_MODEL    (environment)
    models/household.pt, household.pt, models/best.pt, best.pt, weights.pt
    (in the sense folder)

SENSE works exactly as before when no file is found. YOLO26 needs Ultralytics
8.4 or newer:  pip install -U ultralytics
"""

import os
import re
from dataclasses import dataclass

HERE = os.path.dirname(os.path.abspath(__file__))
ENV_KEY = "SENSE_HOUSEHOLD_MODEL"
CANDIDATES = ("models/household.pt", "household.pt", "models/best.pt", "best.pt", "weights.pt")
ID_OFFSET = 1_000_000          # household track ids start here (COCO's are small numbers)
LINK_IOU = 0.3                 # two boxes of the same SENSE name overlapping this much are one thing
RENAME_IOU = 0.5               # different names need more overlap to be the same thing
MIN_ULTRALYTICS = (8, 4, 0)
# Things the COCO model knows well. When the household model gives the same box a
# DIFFERENT name, the COCO name stays unless the household model is much surer.
# Field test 21 Dec: a phone showing a QR code was "BP monitor" (both are small
# screens in a hand); her model's "pill bottle" over COCO's "bottle" still wins.
COCO_TRUSTED = {"phone", "laptop", "tv", "keyboard"}
TRUSTED_MARGIN = 0.25    # first version with YOLO26

# Roboflow class names -> the SENSE word (what is said, remembered and asked for).
# Anything not listed keeps its own name, cleaned up ("water_bottle" -> "water bottle").
SYNONYMS = {
    "cell phone": "phone", "cellphone": "phone", "mobile": "phone", "mobile phone": "phone",
    "smartphone": "phone", "phone": "phone",
    "tv remote": "remote", "remote control": "remote", "remote": "remote",
    "water bottle": "bottle", "bottle": "bottle",
    "mug": "cup", "glass": "cup", "cup": "cup",
    "spectacles": "glasses", "eyeglasses": "glasses", "specs": "glasses", "sunglasses": "glasses",
    "key": "keys", "keys": "keys", "keychain": "keys", "key chain": "keys",
    "purse": "wallet", "wallet": "wallet",
    "backpack": "bag", "handbag": "bag", "bag": "bag",
    "television": "tv", "tv": "tv", "monitor": "tv",
    "sofa": "couch", "settee": "couch", "couch": "couch",
    "dining table": "table", "table": "table", "desk": "table",
    "potted plant": "plant", "plant": "plant",
    "medicine": "medicine", "medicines": "medicine", "pill": "medicine", "pills": "medicine",
    "tablet strip": "medicine", "medicine bottle": "medicine",
    "laptop": "laptop", "notebook": "book", "book": "book",
    "mouse": "mouse", "computer mouse": "mouse",
    "charger": "charger", "phone charger": "charger",
    "slipper": "slippers", "slippers": "slippers", "chappal": "slippers", "shoe": "shoes", "shoes": "shoes",
    # Sneha's model (household-object-detection v1, 37 classes): one SENSE word per thing
    "earbud": "earbuds", "earbuds": "earbuds",
    "pill organizer": "pill organiser", "pill organiser box": "pill organiser", "pill organiser": "pill organiser",
    "medicine blister strip": "medicine strip", "medicine strip": "medicine strip",
    "medicine box": "medicine box", "pillbottle": "pill bottle", "pill bottle": "pill bottle",
    "l shape inhaler": "inhaler", "inhaler": "inhaler",
    "gasstove": "gas stove", "gas stove": "gas stove",
    "blood pressure monitor": "bp monitor", "celsius": "thermometer", "thermometer": "thermometer",
    "light switch": "light switch",
}
# Classes SENSE does not announce from this model: doors and stairs come from the
# door/stairs detector (hazards.py) with distance checks, and "wall" is everywhere.
IGNORE = {"wall", "door", "stairs"}


def sense_name(raw):
    """'Cell_Phone' -> 'phone', 'water-bottle' -> 'bottle', 'Hair Brush' -> 'hair brush';
    None for a class SENSE ignores ('wall')."""
    t = re.sub(r"[_\-]+", " ", str(raw)).strip().lower()
    t = re.sub(r"\s+", " ", t)
    t = SYNONYMS.get(t, t)
    return None if t in IGNORE else t


def find_weights(cli_path=None, env=None, root=HERE):
    """The weights file to load, or None."""
    env = os.environ if env is None else env
    for p in (cli_path, env.get(ENV_KEY)):
        if p:
            p = os.path.expanduser(p)
            return p if os.path.isabs(p) else os.path.join(root, p)
    for c in CANDIDATES:
        p = os.path.join(root, *c.split("/"))
        if os.path.isfile(p):
            return p
    return None


def ultralytics_ok(version):
    """True when this Ultralytics version can load YOLO26 ('8.4.12' -> True)."""
    try:
        parts = tuple(int(x) for x in re.findall(r"\d+", str(version))[:3])
    except ValueError:
        return False
    return parts >= MIN_ULTRALYTICS


@dataclass
class Det:
    """One detector box, from either model, in one shape."""
    name: str          # COCO class name, or the SENSE name for household boxes
    track_id: int
    conf: float
    xyxy: tuple
    cls_id: int        # COCO class index; -1 for household boxes (no raw-box lookup)
    source: str        # "coco" or "household"
    raw_conf: float = None   # the COCO detector's own score when Merger raised `conf`
                             # (sense_master finds the raw box by class AND score)

    @property
    def lookup_conf(self):
        """The score to find this box's raw detector box with (raw_detection_box)."""
        return self.conf if self.raw_conf is None else self.raw_conf


def from_boxes(boxes, names, source="coco", id_offset=0, rename=None):
    """Ultralytics Boxes (tracked) -> [Det]. Boxes without a track id are skipped."""
    out = []
    if boxes is None or boxes.id is None:
        return out
    for box in boxes:
        k = int(box.cls[0])
        raw = names[k]
        name = rename(raw) if rename else raw
        if not name:
            continue
        out.append(Det(name, int(box.id[0]) + id_offset, float(box.conf[0]),
                       tuple(int(v) for v in box.xyxy[0]), k if source == "coco" else -1, source))
    return out


def _iou(a, b):
    ix1, iy1, ix2, iy2 = max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3])
    inter = max(0, ix2 - ix1) * max(0, iy2 - iy1)
    union = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / union if union > 0 else 0.0


class Merger:
    """COCO + household boxes, the same thing said once, with ONE steady track id.

    Field test 18 Dec: a bottle in the hand was never announced. Swapping the
    COCO box for the household box (and back) gave the object a new track id
    each time, so it never reached the 4 steady frames SENSE needs, and a weak
    household box could replace a strong COCO one. Now:
      * when both models see the same kind of thing in the same place, the COCO
        box is kept (its tracker is the steady one) with the higher of the two
        scores, and the household box is dropped;
      * the household track is linked to that COCO track, so when COCO loses
        the object for a frame (a bottle half hidden by fingers), the household
        box carries on under the SAME id and class name;
      * when the two models name the same box differently (COCO "bottle", household
        "pill bottle"), the household name wins, on the COCO track (field test 18 Dec:
        a medicine jar was called "Red Bottle");
      * things only the household model knows (keys, inhaler, ...) pass as they are.
    coco_to_sense: COCO class name -> SENSE name (or None for classes SENSE ignores)."""

    LINK_KEEP_S = 5.0

    def __init__(self, coco_to_sense):
        self.coco_to_sense = coco_to_sense
        self.links = {}      # household track id -> (coco id, name to use, coco cls id, time)
        self.renames = {}    # coco track id -> (household name, time)

    def _sense(self, d):
        return "person" if d.name == "person" else self.coco_to_sense(d.name)

    def merge(self, coco, house, now=0.0):
        out = list(coco)
        senses = [self._sense(c) for c in coco]
        taken = set()                    # COCO boxes already matched by a household box
        rest = []
        for h in house:                  # 1) same kind of thing in the same place
            best = self._best(out, senses, h, taken, same=True)
            if best is None:
                rest.append(h)
                continue
            c = out[best]
            taken.add(best)
            self.links[h.track_id] = (c.track_id, c.name, c.cls_id, now)
            if h.conf > c.conf:
                # keep the stronger score, and the COCO score beside it: the raw-box
                # lookup in sense_master matches on the detector's own score (stress
                # test 18 Dec: without it every merged box fell back to ByteTrack's
                # lagging Kalman box)
                out[best] = Det(c.name, c.track_id, h.conf, c.xyxy, c.cls_id, c.source,
                                raw_conf=c.lookup_conf)
        for h in rest:                   # 2) same place, different name: the household name wins
            best = self._best(out, senses, h, taken, same=False)
            if best is not None:         # ("bottle" -> "pill bottle": trained on this home)
                c = out[best]
                taken.add(best)
                # the COCO detector's own score stays findable (raw_conf, see step 1)
                out[best] = Det(h.name, c.track_id, max(h.conf, c.conf), c.xyxy, c.cls_id, "household",
                                raw_conf=c.lookup_conf)
                self.renames[c.track_id] = (h.name, now)
                self.links[h.track_id] = (c.track_id, h.name, c.cls_id, now)
                continue
            if any(s in COCO_TRUSTED and _iou(out[i].xyxy, h.xyxy) >= RENAME_IOU
                   for i, s in enumerate(senses)):
                continue                 # COCO's phone kept: no second "bp monitor" box on it
            link = self.links.get(h.track_id)
            if link and now - link[3] <= self.LINK_KEEP_S and link[0] not in {c.track_id for c in coco}:
                out.append(Det(link[1], link[0], h.conf, h.xyxy, -1, "household"))
            else:
                out.append(h)
        for i, c in enumerate(out[:len(coco)]):   # COCO alone for a moment: keep the better name
            r = self.renames.get(c.track_id)
            if i not in taken and r and now - r[1] <= self.LINK_KEEP_S:
                out[i] = Det(r[0], c.track_id, c.conf, c.xyxy, c.cls_id, c.source, raw_conf=c.raw_conf)
        if len(self.links) > 500 or len(self.renames) > 500:
            self.links = {k: v for k, v in self.links.items() if now - v[3] <= self.LINK_KEEP_S}
            self.renames = {k: v for k, v in self.renames.items() if now - v[1] <= self.LINK_KEEP_S}
        return out

    def _best(self, out, senses, h, taken, same):
        best, best_iou = None, LINK_IOU if same else RENAME_IOU
        for i, s in enumerate(senses):
            if i in taken or s == "person" or (s == h.name) != same:
                continue
            if not same and s in COCO_TRUSTED and h.conf < out[i].conf + TRUSTED_MARGIN:
                continue
            ov = _iou(out[i].xyxy, h.xyxy)
            if ov >= best_iou:
                best, best_iou = i, ov
        return best


def merge(coco, house, coco_to_sense, now=0.0):
    """One-frame merge (no memory between frames); see Merger."""
    return Merger(coco_to_sense).merge(coco, house, now)


class FrameReport:
    """Prints, for the first few detector frames, how many boxes each model gave and
    how long the household model took, so a log shows at once which part is quiet."""

    def __init__(self, frames=5, printer=print):
        self.left = frames
        self.printer = printer

    def report(self, coco, house, house_ms):
        if self.left <= 0:
            return
        self.left -= 1
        h = "off" if house is None else f"{len(house)} boxes in {house_ms:.0f} ms"
        names = sorted({d.name for d in coco} | {d.name for d in (house or [])})
        self.printer(f"🔎 Detector check: standard model {len(coco)} boxes, household model {h}"
                     + (f" ({', '.join(names[:8])})" if names else ""))


class HouseholdDetector:
    """The loaded model; track(frame) -> [Det] with SENSE names and offset ids."""

    def __init__(self, model, path=""):
        self.model = model
        self.path = path
        self.names = {int(k): sense_name(v) for k, v in dict(model.names).items() if sense_name(v)}
        self.raw_names = dict(model.names)

    def classes(self):
        return sorted(set(self.names.values()))

    def track(self, frame, conf=0.10):
        res = self.model.track(frame, persist=True, conf=conf, tracker=tracker_config(), verbose=False)
        return from_boxes(res[0].boxes, self.raw_names, "household", ID_OFFSET, sense_name)


OFF_WORDS = {"off", "none", "no", "0", "false"}

# Which Ultralytics tracker SENSE uses, for both models. SENSE_TRACKER=botsort
# uses BoT-SORT with camera-motion compensation (sparse optical flow, no ReID
# model): in tools/stress_detection.py's hand-shake clips it kept one track id for
# 92% of objects instead of 71% with ByteTrack. Default: ByteTrack, as before.
TRACKERS = {"bytetrack": "bytetrack.yaml", "botsort": "botsort.yaml"}


def tracker_config(env=None):
    env = os.environ if env is None else env
    name = str(env.get("SENSE_TRACKER", "bytetrack")).strip().lower().replace(".yaml", "")
    return TRACKERS.get(name, "bytetrack.yaml")


def create(cli_path=None, loader=None, env=None):
    """(HouseholdDetector or None, message to print). Never raises.
    --household-model off (or SENSE_HOUSEHOLD_MODEL=off) turns the model off."""
    env = os.environ if env is None else env
    if str(cli_path or env.get(ENV_KEY, "")).strip().lower() in OFF_WORDS:
        return None, "🏠🔎 Household model: off (turned off with --household-model off)."
    path = find_weights(cli_path, env)
    if path is None:
        return None, ("🏠🔎 Household model: none (put your Roboflow weights in the sense folder as "
                      "models/household.pt to use it).")
    if not os.path.isfile(path):
        return None, f"🏠🔎 Household model: file not found: {path}"
    try:
        if loader is None:
            import ultralytics
            from ultralytics import YOLO
            if not ultralytics_ok(ultralytics.__version__):
                return None, (f"🏠🔎 Household model off: Ultralytics {ultralytics.__version__} cannot load "
                              f"YOLO26. Run: pip install -U ultralytics")
            loader = YOLO
        det = HouseholdDetector(loader(path), path)
    except Exception as e:  # noqa: BLE001
        return None, f"🏠🔎 Household model off ({e}). If it is a YOLO26 model: pip install -U ultralytics"
    return det, f"🏠🔎 Household model on: {os.path.basename(path)}, classes: {', '.join(det.classes())}"
