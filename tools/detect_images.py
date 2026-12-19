"""
tools/detect_images.py - REAL detector runs on photos under hard conditions.

Used by tools/stress_detection.py (areas "images" and "tracking"). Needs
ultralytics and the COCO128 photos (128 COCO pictures with their labels,
downloaded once, 7 MB, into ~/.cache/sense/coco128).

images    every photo x every CONDITION below (dark room, warm bulb, blur,
          tilt, hand over the object, far away ...). Both models run on the
          same picture: yolov8s.pt (SENSE's COCO model) and a SECOND model put
          through household.py exactly like Sneha's household model (by default
          yolov8n.pt, because the household weights are not in git; pass
          --household-model models/household.pt on the Mac to use the real one).
          Per condition and per SENSE class: recall at SENSE's own announce
          threshold, wrong boxes, and how many duplicates are left after
          household.Merger (must be 0).
tracking  short "camera" clips cut from each photo (slow pan, hand shake, zoom
          in = walking closer, a motion-blur burst, a hand passing in front).
          ByteTrack runs as in SENSE (conf 0.10, persist). For every labelled
          object: how often its track id changes, and frames with no box.
"""
import math
import os
import random
import sys
import urllib.request
import zipfile

import cv2
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import household  # noqa: E402

COCO128_URL = "https://github.com/ultralytics/assets/releases/download/v0.0.0/coco128.zip"
CACHE = os.path.join(os.path.expanduser("~"), ".cache", "sense")

# --- SENSE's own tables, read from sense_master.py (it cannot be imported
# without a camera), so these tests always use the values the app uses ---
def sense_constants(names=("ALLOWED_ITEMS", "HAZARD_ITEMS", "MIN_CONFIDENCE", "DEFAULT_MIN_CONFIDENCE",
                           "CONF_SMOOTHING", "MIN_FRAMES_TO_CONFIRM", "MIN_CLASS_SHARE")):
    import ast
    tree = ast.parse(open(os.path.join(ROOT, "sense_master.py"), encoding="utf-8").read())
    out = {}
    for node in tree.body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and \
                isinstance(node.targets[0], ast.Name) and node.targets[0].id in names:
            out[node.targets[0].id] = ast.literal_eval(node.value)
    return out


_K = sense_constants()
ALLOWED_ITEMS = dict(_K["ALLOWED_ITEMS"], **_K["HAZARD_ITEMS"])   # sense_master: ALLOWED_ITEMS.update(HAZARD_ITEMS)
HAZARD_ITEMS = _K["HAZARD_ITEMS"]
MIN_CONFIDENCE = _K["MIN_CONFIDENCE"]
DEFAULT_MIN_CONFIDENCE = _K["DEFAULT_MIN_CONFIDENCE"]
MIN_GT_PX = 24          # labelled objects smaller than this (longest side) are "too small to expect"


def to_sense(coco_name):
    return "person" if coco_name == "person" else ALLOWED_ITEMS.get(coco_name)


def announce_conf(sense):
    return MIN_CONFIDENCE.get(sense, DEFAULT_MIN_CONFIDENCE)


# ------------------------------------------------------------------ data
def coco128(path=None):
    """[(image path, [(coco class id, (x1, y1, x2, y2)), ...])]"""
    root = path or os.path.join(CACHE, "coco128")
    img_dir = os.path.join(root, "images", "train2017")
    if not os.path.isdir(img_dir):
        os.makedirs(CACHE, exist_ok=True)
        z = os.path.join(CACHE, "coco128.zip")
        print(f"Downloading COCO128 (7 MB) to {CACHE} ...")
        urllib.request.urlretrieve(COCO128_URL, z)
        with zipfile.ZipFile(z) as f:
            f.extractall(CACHE)
        root = os.path.join(CACHE, "coco128")
        img_dir = os.path.join(root, "images", "train2017")
    out = []
    for name in sorted(os.listdir(img_dir)):
        if not name.endswith(".jpg"):
            continue
        img = os.path.join(img_dir, name)
        lab = os.path.join(root, "labels", "train2017", name[:-4] + ".txt")
        h, w = cv2.imread(img).shape[:2]
        gts = []
        if os.path.isfile(lab):
            for line in open(lab):
                p = line.split()
                if len(p) != 5:
                    continue
                k, cx, cy, bw, bh = int(p[0]), *map(float, p[1:])
                gts.append((k, ((cx - bw / 2) * w, (cy - bh / 2) * h, (cx + bw / 2) * w, (cy + bh / 2) * h)))
        out.append((img, gts))
    return out


# ------------------------------------------------------------------ conditions
def _affine_boxes(gts, M, w, h, keep=False):
    """Labels moved with the picture. keep=True keeps one entry per label, with
    box None when it left the frame (tracking needs the labels in order)."""
    out = []
    for k, (x1, y1, x2, y2) in gts:
        pts = np.array([[x1, y1, 1], [x2, y1, 1], [x1, y2, 1], [x2, y2, 1]], np.float32) @ M.T
        bx = (max(0, pts[:, 0].min()), max(0, pts[:, 1].min()), min(w, pts[:, 0].max()), min(h, pts[:, 1].max()))
        inside = bx[2] - bx[0] > 2 and bx[3] - bx[1] > 2
        if inside or keep:
            out.append((k, bx if inside else None))
    return out


def _gamma(img, g):
    lut = np.clip(((np.arange(256) / 255.0) ** g) * 255, 0, 255).astype(np.uint8)
    return cv2.LUT(img, lut)


def _noise(img, sigma, rng):
    n = rng.normal(0, sigma, img.shape).astype(np.int16)
    return np.clip(img.astype(np.int16) + n, 0, 255).astype(np.uint8)


def _motion_blur(img, k, angle):
    ker = np.zeros((k, k), np.float32)
    ker[k // 2, :] = 1.0 / k
    R = cv2.getRotationMatrix2D((k / 2 - 0.5, k / 2 - 0.5), angle, 1.0)
    ker = cv2.warpAffine(ker, R, (k, k))
    ker /= max(ker.sum(), 1e-6)
    return cv2.filter2D(img, -1, ker)


def _rotate(img, gts, deg):
    h, w = img.shape[:2]
    M = cv2.getRotationMatrix2D((w / 2, h / 2), deg, 1.0)
    return cv2.warpAffine(img, M, (w, h), borderMode=cv2.BORDER_REFLECT), _affine_boxes(gts, M, w, h)


def _shrink(img, gts, s):
    """Same room, s times further away: the picture shrinks into the middle of a
    wall-coloured frame (a real camera would see more room, not grey; the box
    sizes are what matter here)."""
    h, w = img.shape[:2]
    small = cv2.resize(img, (int(w * s), int(h * s)), interpolation=cv2.INTER_AREA)
    canvas = np.full_like(img, tuple(int(v) for v in img.reshape(-1, 3).mean(0)))
    ox, oy = (w - small.shape[1]) // 2, (h - small.shape[0]) // 2
    canvas[oy:oy + small.shape[0], ox:ox + small.shape[1]] = small
    M = np.array([[s, 0, ox], [0, s, oy]], np.float32)
    return canvas, _affine_boxes(gts, M, w, h)


def _occlude(img, gts, frac, rng):
    """A hand-coloured block over `frac` of every SENSE object's box (from one side)."""
    out = img.copy()
    skin = (90, 125, 190)
    vis = []
    for k, (x1, y1, x2, y2) in gts:
        bw, bh = x2 - x1, y2 - y1
        if rng.random() < 0.5:
            left = rng.random() < 0.5
            xa = x1 if left else x2 - bw * frac
            cv2.rectangle(out, (int(xa), int(y1)), (int(xa + bw * frac), int(y2)), skin, -1)
            vis.append((k, (x1 + bw * frac, y1, x2, y2) if left else (x1, y1, x2 - bw * frac, y2)))
        else:
            top = rng.random() < 0.5
            ya = y1 if top else y2 - bh * frac
            cv2.rectangle(out, (int(x1), int(ya)), (int(x2), int(ya + bh * frac)), skin, -1)
            vis.append((k, (x1, y1 + bh * frac, x2, y2) if top else (x1, y1, x2, y2 - bh * frac)))
    # later blocks can cover earlier objects too; the label is the part left visible
    # by its OWN block, which is what a detector can still box
    return out, vis


def _warm(img):
    """Yellow 2700 K bulb: blue down, red up, a bit dim."""
    f = np.array([0.62, 0.92, 1.12], np.float32)
    return np.clip(img.astype(np.float32) * f * 0.85, 0, 255).astype(np.uint8)


CONDITIONS = {
    "original":      lambda im, g, r: (im, g),
    "dim room":      lambda im, g, r: (_gamma(im, 1.8), g),
    "dark room":     lambda im, g, r: (_noise(_gamma(im, 2.8), 6, r), g),
    "very dark":     lambda im, g, r: (_noise((_gamma(im, 3.5) * 0.6).astype(np.uint8), 8, r), g),
    "bright window": lambda im, g, r: (cv2.convertScaleAbs(im, alpha=1.6, beta=60), g),
    "warm bulb":     lambda im, g, r: (_warm(im), g),
    "motion blur":   lambda im, g, r: (_motion_blur(im, 15, r.uniform(0, 180)), g),
    "out of focus":  lambda im, g, r: (cv2.GaussianBlur(im, (0, 0), 3.0), g),
    "tilted 15":     lambda im, g, r: _rotate(im, g, r.choice([-15, 15])),
    "tilted 30":     lambda im, g, r: _rotate(im, g, r.choice([-30, 30])),
    "hand over 30%": lambda im, g, r: _occlude(im, g, 0.30, r),
    "hand over 50%": lambda im, g, r: _occlude(im, g, 0.50, r),
    "2x further":    lambda im, g, r: _shrink(im, g, 0.5),
    "3x further":    lambda im, g, r: _shrink(im, g, 0.33),
    "grainy webcam": lambda im, g, r: (_noise(im, 18, r), g),
    "low quality":   lambda im, g, r: (cv2.imdecode(cv2.imencode(".jpg", im, [cv2.IMWRITE_JPEG_QUALITY, 8])[1], 1), g),
}


# ------------------------------------------------------------------ models
def load_models(coco_path="yolov8s.pt", house_path="yolov8n.pt"):
    from ultralytics import YOLO
    coco = YOLO(os.path.join(ROOT, coco_path) if not os.path.isabs(coco_path) else coco_path)
    house = household.HouseholdDetector(YOLO(os.path.join(ROOT, house_path) if not os.path.isabs(house_path)
                                             else house_path), house_path)
    return coco, house


# What Sneha's household model and COCO BOTH know (household-object-detection v1):
# the stand-in second model only keeps these, so it overlaps COCO like hers does.
SHARED_WITH_HOUSEHOLD = {"phone", "remote", "bottle", "cup"}


def predict(model, img, names, source, id_offset=0, rename=None, keep=None):
    """One untracked prediction as household.Det boxes (ids = box index)."""
    res = model.predict(img, conf=0.10, verbose=False)[0].boxes
    out = []
    for i in range(len(res)):
        k = int(res.cls[i])
        n = rename(names[k]) if rename else names[k]
        if n and (keep is None or n in keep):
            out.append(household.Det(n, i + id_offset, float(res.conf[i]),
                                     tuple(float(v) for v in res.xyxy[i]), k if source == "coco" else -1, source))
    return out


def _sense_of(d):
    return to_sense(d.name) if d.source == "coco" or d.cls_id >= 0 else d.name


def score_image(gts, coco_dets, house_dets, merged):
    """Per labelled SENSE object: found by COCO at the announce threshold? by the
    merged list? Plus wrong boxes (a SENSE-class box at announce confidence that
    matches no label of that class) and duplicates left after the merge."""
    rows = []
    gt_s = [(to_sense(COCO_NAMES[k]), b) for k, b in gts if to_sense(COCO_NAMES[k])]

    def best_match(dets, sense, box, floor=None):
        best = 0.0
        for d in dets:
            if _sense_of(d) == sense and d.conf >= (announce_conf(sense) if floor is None else floor):
                best = max(best, household._iou(d.xyxy, box))
        return best

    for sense, box in gt_s:
        size = max(box[2] - box[0], box[3] - box[1])
        rows.append({"cls": sense, "size": round(float(size)), "small": bool(size < MIN_GT_PX),
                     "coco": bool(best_match(coco_dets, sense, box) >= 0.5),
                     "house": bool(best_match(house_dets, sense, box) >= 0.5),
                     "merged": bool(best_match(merged, sense, box) >= 0.5),
                     # boxed, but under SENSE's announce threshold (what a lower threshold would gain)
                     "seen": bool(best_match(merged, sense, box, floor=0.25) >= 0.5)})
    wrong, dups = [], 0
    strong = [d for d in merged if _sense_of(d) and d.conf >= announce_conf(_sense_of(d))]
    for d in strong:
        s = _sense_of(d)
        if not any(gs == s and household._iou(d.xyxy, gb) >= 0.3 for gs, gb in gt_s):
            # COCO labels miss many things in the background; only call it wrong
            # when no label of ANY class sits there
            if not any(household._iou(d.xyxy, gb) >= 0.3 for _, gb in gts):
                wrong.append(s)
    for i in range(len(strong)):
        for j in range(i + 1, len(strong)):
            # only pairs the MERGE could have prevented: one of them from the second model
            # (two COCO boxes of one class that overlap are often two real people)
            if "household" in (strong[i].source, strong[j].source) and \
                    _sense_of(strong[i]) == _sense_of(strong[j]) and \
                    household._iou(strong[i].xyxy, strong[j].xyxy) >= household.LINK_IOU:
                dups += 1
    return rows, wrong, dups


COCO_NAMES = {}


def run_images(photos, coco, house, rng, limit=None, log=print, standin=True):
    """[case dict] - one per (photo, condition)."""
    COCO_NAMES.update(dict(coco.names))
    coco_to_sense = lambda n: ALLOWED_ITEMS.get(n)  # noqa: E731  same as sense_master.py
    cases = []
    conds = list(CONDITIONS.items())
    total = len(photos) * len(conds)
    for pi, (path, gts) in enumerate(photos[:limit] if limit else photos):
        base = cv2.imread(path)
        for cname, fn in conds:
            img, g = fn(base, gts, rng)
            c = predict(coco, img, COCO_NAMES, "coco")
            h = predict(house.model, img, house.raw_names, "household", household.ID_OFFSET, household.sense_name,
                        keep=SHARED_WITH_HOUSEHOLD if standin else None)
            merged = household.Merger(coco_to_sense).merge(c, h, 0.0)
            rows, wrong, dups = score_image(g, c, h, merged)
            cases.append({"photo": os.path.basename(path), "cond": cname, "objects": rows,
                          "wrong": wrong, "dups": dups, "boxes": len(merged)})
        if (pi + 1) % 16 == 0:
            log(f"   images: {len(cases)}/{total} cases")
    return cases


# ------------------------------------------------------------------ tracking clips
def _clip(base, gts, kind, rng, frames=20, out_w=640, out_h=480):
    """[(frame, [(coco id, box)])] - a moving camera over one photo."""
    h, w = base.shape[:2]
    seq = []
    for t in range(frames):
        u = t / (frames - 1)
        s, dx, dy, ang = 0.85, 0.0, 0.0, 0.0
        if kind == "pan":
            dx = (u - 0.5) * 0.25 * w
        elif kind == "shake":
            dx, dy, ang = rng.gauss(0, 0.02 * w), rng.gauss(0, 0.02 * h), rng.gauss(0, 2.0)
        elif kind == "walk closer":
            s = 0.75 + 0.5 * u
        elif kind in ("blur burst", "hand passes"):
            dx = (u - 0.5) * 0.08 * w
        M = cv2.getRotationMatrix2D((w / 2, h / 2), ang, s)
        M[0, 2] += dx + (out_w - w) / 2
        M[1, 2] += dy + (out_h - h) / 2
        img = cv2.warpAffine(base, M, (out_w, out_h), borderMode=cv2.BORDER_REFLECT)
        if kind == "blur burst" and 8 <= t <= 10:
            img = _motion_blur(img, 25, 0)
        if kind == "hand passes" and 6 <= t <= 13:
            x = int((t - 6) / 7 * (out_w + 200)) - 200
            cv2.rectangle(img, (x, 0), (x + 180, out_h), (90, 125, 190), -1)
        seq.append((img, _affine_boxes(gts, M, out_w, out_h, keep=True), kind == "hand passes" and 6 <= t <= 13))
    return seq


CLIP_KINDS = ("pan", "shake", "walk closer", "blur burst", "hand passes")


def run_tracking(photos, coco, rng, clips_per_kind=24, log=print, tracker="bytetrack.yaml", kinds=CLIP_KINDS):
    """[clip dict]: per labelled SENSE object, id switches and missed frames."""
    from household import from_boxes
    COCO_NAMES.update(dict(coco.names))
    usable = [(p, g) for p, g in photos if any(to_sense(COCO_NAMES[k]) for k, _ in g)]
    out = []
    for kind in kinds:
        for ci in range(clips_per_kind):
            path, gts = usable[(ci * 7 + CLIP_KINDS.index(kind)) % len(usable)]
            gts = [(k, b) for k, b in gts if to_sense(COCO_NAMES[k])
                   and max(b[2] - b[0], b[3] - b[1]) >= 40]
            if not gts:
                continue
            seq = _clip(cv2.imread(path), gts, kind, rng)
            coco.predictor = None                        # fresh ByteTrack per clip
            ids = {i: [] for i in range(len(gts))}       # gt index -> [track id or None per frame]
            for img, g, covered in seq:
                res = coco.track(img, persist=True, conf=0.10, tracker=tracker, verbose=False)
                dets = from_boxes(res[0].boxes, COCO_NAMES)
                for gi, (k, b0) in enumerate(gts):
                    gb = g[gi][1]
                    want = to_sense(COCO_NAMES[k])
                    best, tid = 0.4, None
                    if gb is not None:
                        for d in dets:
                            if to_sense(d.name) == want and household._iou(d.xyxy, gb) > best:
                                best, tid = household._iou(d.xyxy, gb), d.track_id
                    ids[gi].append(tid)
            for gi, (k, _) in enumerate(gts):
                inside = sum(1 for _, g, _c in seq if g[gi][1] is not None)
                seen = [t for t in ids[gi] if t is not None]
                switches = sum(1 for a, b in zip(seen, seen[1:]) if a != b)
                out.append({"clip": f"{kind} #{ci}", "kind": kind, "cls": to_sense(COCO_NAMES[k]),
                            "frames": inside, "found": len(seen), "switches": switches,
                            "ids": len(set(seen))})
        log(f"   tracking: {kind} done ({len(out)} objects so far)")
    return out


# ------------------------------------------------------------------ frame_pick.py before/after
def _found(coco, img, gts):
    d = predict(coco, img, COCO_NAMES, "coco")
    rows, _, _ = score_image(gts, d, [], d)
    rows = [r for r in rows if not r["small"]]
    return sum(r["coco"] for r in rows), len(rows)


def run_frame_pick(photos, coco, seed=0, log=print):
    """Before/after numbers for frame_pick.py, with the REAL SharpPicker and LowLight.

    blur:  per photo a 15-frame walk whose motion blur changes every frame
           (1 to 27 px, as head bob does); YOLO on every 3rd frame (old rule)
           vs the frame SharpPicker chooses in each group of 3 (same budget).
    dark:  per photo 4 still frames of a dark room, each with its own sensor
           noise; YOLO on the newest frame (old) vs LowLight's output."""
    import frame_pick
    COCO_NAMES.update(dict(coco.names))
    rng = np.random.default_rng(seed)
    cache = {}
    out = {"blur_old": [0, 0], "blur_new": [0, 0]}
    for pi, (p, g) in enumerate(photos):
        base = cv2.imread(p)
        ang = rng.uniform(0, 180)
        ks = rng.choice([1, 5, 9, 15, 21, 27], 15)
        frames = [_motion_blur(base, int(k), ang) if k > 1 else base for k in ks]
        picker = frame_pick.SharpPicker(enabled=True)
        old = frame_pick.SharpPicker(enabled=False)
        for i, f in enumerate(frames):
            gray = cv2.cvtColor(f, cv2.COLOR_BGR2GRAY)
            for key, pk in (("blur_new", picker), ("blur_old", old)):
                if pk.should_run(gray, i, False) and i >= 3:      # first group only fills the history
                    if (pi, i) not in cache:
                        cache[(pi, i)] = _found(coco, f, g)
                    a, b = cache[(pi, i)]
                    out[key][0] += a
                    out[key][1] += b
        if (pi + 1) % 32 == 0:
            log(f"   frame pick: blur {pi + 1}/{len(photos)} photos")
    for cond in ("dark room", "very dark"):
        o, n = [0, 0], [0, 0]
        for pi, (p, g) in enumerate(photos):
            base = cv2.imread(p)
            ll = frame_pick.LowLight(enabled=True)
            det = None
            for k in range(4):
                f, _ = CONDITIONS[cond](base, g, np.random.default_rng(seed * 7919 + 1000 * pi + k))
                det = ll.frame_for_detector(f, cv2.cvtColor(f, cv2.COLOR_BGR2GRAY), True)
            for acc, img in ((o, f), (n, det)):
                a, b = _found(coco, img, g)
                acc[0] += a
                acc[1] += b
        out[f"{cond}_old"], out[f"{cond}_new"] = o, n
        log(f"   frame pick: {cond} done")
    return out
