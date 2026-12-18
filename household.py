"""
household.py - Sneha's own household-object model, run BESIDE the COCO model.

The model was trained in Roboflow ("household-object-detection", YOLO26 Small,
mAP50 92.7%, Dec 2026) and downloaded as a .pt file ("Download Weights").
SENSE runs it on the same frames as yolov8s.pt, with its own ByteTrack, and the
two lists of boxes are merged before SENSE's usual checks:

  * its class names become SENSE names ("cell_phone" / "Mobile" -> "phone"),
  * its track ids are moved up by ID_OFFSET so they never clash with COCO's,
  * when both models see the same kind of thing in the same place, ONE box is
    kept (this model's: it was trained on this home), so nothing is said twice.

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
SAME_THING_IOU = 0.5           # two boxes of the same SENSE name overlapping this much are one thing
MIN_ULTRALYTICS = (8, 4, 0)    # first version with YOLO26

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
        p = os.path.join(root, c)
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


def merge(coco, house, coco_to_sense):
    """COCO + household boxes, without the same thing twice: a COCO box is dropped
    when a household box of the same SENSE name overlaps it (SAME_THING_IOU).
    coco_to_sense: COCO class name -> SENSE name (or None for classes SENSE ignores)."""
    keep = []
    for c in coco:
        s = "person" if c.name == "person" else coco_to_sense(c.name)
        if s and any(h.name == s and _iou(c.xyxy, h.xyxy) >= SAME_THING_IOU for h in house):
            continue
        keep.append(c)
    return keep + list(house)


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
        res = self.model.track(frame, persist=True, conf=conf, tracker="bytetrack.yaml", verbose=False)
        return from_boxes(res[0].boxes, self.raw_names, "household", ID_OFFSET, sense_name)


OFF_WORDS = {"off", "none", "no", "0", "false"}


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
