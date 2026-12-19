"""
tools/detect_logic.py - randomised cases for the parts AROUND the detector.

Used by tools/stress_detection.py. Pure logic: numpy + OpenCV, no model files.

merge     household.Merger: COCO and household boxes for the same thing, with
          jitter, dropped frames, two things side by side, household-only
          things, the two models disagreeing on the class.
colour    get_dominant_color_name() (the REAL one from sense_master.py) and
          interactive/colour.read_colour() on rendered objects: 9 colours
          x lighting (warm bulb, dim, bright, shadow, shine, grain) x
          background. Right, "A or B" with the right one in it, or WRONG.
distance  distance.py on a pinhole camera: 30 object kinds + people, true
          size and lens varying within the ranges distance.py assumes, tilt,
          box jitter, cut off by the frame edge. Is the true distance inside
          the spoken range? Is anything far away ever called "within arm's
          reach"?
announce  the "is this object real?" gate of sense_master.py (class vote,
          smoothed confidence, MIN_CONFIDENCE, 4 of the last 15 frames with a
          60% majority) on real objects and phantom boxes; plus notifier.py:
          the same thing is never said twice inside its cooldown, and safety
          never waits behind a normal message.
"""
import ast
import math
import os
import random
import sys
from collections import Counter

import cv2
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))

import distance as DI  # noqa: E402
import household  # noqa: E402
from class_vote import ClassVote  # noqa: E402
from detect_images import ALLOWED_ITEMS, DEFAULT_MIN_CONFIDENCE, MIN_CONFIDENCE, _K  # noqa: E402
from interactive.colour import read_colour  # noqa: E402
from notifier import P1, P2, Notifier  # noqa: E402


def _real_function(name):
    """A function from sense_master.py, run as written (importing it would start the app)."""
    tree = ast.parse(open(os.path.join(ROOT, "sense_master.py"), encoding="utf-8").read())
    import colour_name
    ns = {"cv2": cv2, "np": np, "colour_name": colour_name}
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name == name:
            exec(compile(ast.Module([node], []), "sense_master.py", "exec"), ns)
    return ns[name]


get_dominant_color_name = _real_function("get_dominant_color_name")
coco_to_sense = ALLOWED_ITEMS.get


# ------------------------------------------------------------------ merge
def _jit(box, r, px):
    return tuple(v + r.uniform(-px, px) for v in box)


def _rand_box(r, w=1280, h=720, lo=40, hi=300):
    bw, bh = r.uniform(lo, hi), r.uniform(lo, hi)
    x, y = r.uniform(0, w - bw), r.uniform(0, h - bh)
    return (x, y, x + bw, y + bh)


MERGE_KINDS = ("both see it", "coco drops frames", "household only", "two side by side",
               "classes disagree", "both lose it")


def merge_case(r, kind):
    """One clip of 6-20 frames. Returns (failures [str], facts dict)."""
    m = household.Merger(coco_to_sense)
    pairs = [("cell phone", "phone"), ("bottle", "bottle"), ("cup", "cup"), ("remote", "remote")]
    coco_name, house_name = r.choice(pairs)
    box = _rand_box(r)
    frames = r.randint(6, 20)
    cid, hid = r.randint(1, 50), household.ID_OFFSET + r.randint(1, 50)
    fails, ids, names, raw_ok = [], [], [], True
    other_box = None
    if kind == "two side by side":
        w = box[2] - box[0]
        other_box = (box[2] + w * r.uniform(0.1, 0.6), box[1], box[2] + w * r.uniform(1.1, 1.6), box[3])
    for t in range(frames):
        now = t / 15.0
        b = _jit(box, r, 6)
        cc = r.uniform(0.3, 0.9)
        hc = r.uniform(0.3, 0.95)
        coco, house = [], []
        if kind == "household only":
            house = [household.Det("keys", hid, hc, b, -1, "household")]
        elif kind == "classes disagree":
            coco = [household.Det("remote", cid, cc, b, 65, "coco")]
            house = [household.Det("phone", hid, hc, _jit(b, r, 4), -1, "household")]
        else:
            coco_on = not (kind in ("coco drops frames", "both lose it") and 3 <= t <= 6)
            house_on = not (kind == "both lose it" and 3 <= t <= 6)
            if coco_on:
                coco.append(household.Det(coco_name, cid, cc, b, 1, "coco"))
            if house_on:
                house.append(household.Det(house_name, hid, hc, _jit(b, r, 8), -1, "household"))
            if other_box is not None:
                ob = _jit(other_box, r, 6)
                coco.append(household.Det(coco_name, cid + 100, cc, ob, 1, "coco"))
                house.append(household.Det(house_name, hid + 100, hc, _jit(ob, r, 8), -1, "household"))
        out = m.merge(coco, house, now)
        main = [d for d in out if household._iou(d.xyxy, b) >= 0.3]
        if kind == "classes disagree":
            # SENSE drops the weaker of two boxes overlapping > 0.7 later on;
            # here we only record how often the two survive as two things
            names.append(len(main))
            continue
        if kind == "both lose it" and 3 <= t <= 6:
            if main:
                fails.append(f"frame {t}: a box was invented while neither model saw it")
            continue
        if len(main) != 1:
            fails.append(f"frame {t}: {len(main)} boxes for one {house_name}")
            continue
        d = main[0]
        ids.append(d.track_id)
        names.append(d.name)
        if kind != "household only":
            # the conf sense_master uses to find the detector's raw box
            raw = [c.conf for c in coco if c.track_id == d.track_id]
            if raw and abs((getattr(d, "raw_conf", None) or d.conf) - raw[0]) > 1e-4:
                raw_ok = False
            if not raw and d.conf < max(hc, 0) - 1e-6:
                fails.append(f"frame {t}: weaker score kept")
            if raw and d.conf < max(cc, hc) - 1e-6:
                fails.append(f"frame {t}: weaker score kept")
        if other_box is not None:
            side = [x for x in out if household._iou(x.xyxy, other_box) >= 0.3]
            if len(side) != 1:
                fails.append(f"frame {t}: the second {house_name} beside it: {len(side)} boxes")
    if kind not in ("classes disagree",) and len(set(ids)) > (2 if kind == "both lose it" else 1):
        fails.append(f"track id changed: {sorted(set(ids))}")
    if kind not in ("classes disagree", "household only") and len(set(names)) > 1:
        fails.append(f"name changed: {sorted(set(map(str, names)))}")
    if not raw_ok:
        fails.append("raw-box lookup broken: kept the household score, so sense_master can't find "
                     "the COCO detector's own box (falls back to the lagging tracker box)")
    return fails, {"two_left": kind == "classes disagree" and max(names) > 1}


# ------------------------------------------------------------------ colour
# BGR, picked as a person would name them (mid saturation, not neon)
COLOURS = {
    "red": [(40, 40, 200), (30, 20, 170), (60, 50, 220), (35, 30, 150)],
    "orange": [(20, 120, 240), (40, 140, 230), (10, 100, 210)],
    "yellow": [(30, 210, 230), (60, 220, 240), (20, 190, 210)],
    "green": [(60, 160, 40), (40, 120, 30), (110, 190, 90)],
    "blue": [(200, 90, 30), (170, 60, 20), (230, 140, 80)],
    "purple": [(150, 40, 120), (130, 50, 140), (160, 70, 110)],
    "white": [(235, 235, 235), (220, 225, 230), (245, 245, 240)],
    "black": [(25, 25, 25), (35, 30, 30), (15, 15, 20)],
    "gray": [(120, 120, 120), (100, 105, 105), (140, 140, 135)],
}
LIGHTS = ("daylight", "warm bulb", "dim", "bright", "shadow across", "shiny highlight", "grainy")


def render_object(r, bgr, light):
    """A 60-200 px crop: object shape over a background, like a YOLO box."""
    h, w = r.randint(60, 200), r.randint(60, 200)
    bg = r.choice([(200, 200, 200), (180, 190, 205), (90, 110, 140), (60, 60, 60), (215, 220, 225)])
    img = np.full((h, w, 3), bg, np.uint8)
    # the object fills 70-95% of its box (boxes are tight but not perfect)
    fx, fy = r.uniform(0.70, 0.95), r.uniform(0.70, 0.95)
    x1, y1 = int(w * (1 - fx) / 2), int(h * (1 - fy) / 2)
    body = np.zeros((h, w), np.uint8)
    if r.random() < 0.5:
        cv2.rectangle(body, (x1, y1), (w - x1, h - y1), 255, -1)
    else:
        cv2.ellipse(body, (w // 2, h // 2), (int(w * fx / 2), int(h * fy / 2)), 0, 0, 360, 255, -1)
    var = np.array(bgr, np.float32) * r.uniform(0.9, 1.1)
    img[body > 0] = np.clip(var, 0, 255).astype(np.uint8)
    # shading from the top (objects are rounded)
    grad = np.linspace(1.08, 0.88, h, dtype=np.float32)[:, None, None]
    img = np.clip(img.astype(np.float32) * grad, 0, 255)
    if light == "warm bulb":
        img = img * np.array([0.70, 0.93, 1.08], np.float32)
    elif light == "dim":
        img = img * 0.45
    elif light == "bright":
        img = img * 1.25 + 20
    elif light == "shadow across":
        img[:, : w // 2] *= 0.5
    elif light == "shiny highlight":
        cv2.ellipse(img, (int(w * 0.35), int(h * 0.3)), (max(4, w // 8), max(4, h // 10)), 0, 0, 360,
                    (250, 250, 250), -1)
    elif light == "grainy":
        img = img + np.random.default_rng(r.randint(0, 10**6)).normal(0, 14, img.shape)
    return np.clip(img, 0, 255).astype(np.uint8)


LIGHT_TINT = {"warm bulb": (0.70, 0.93, 1.08), "dim": (0.45,) * 3, "bright": (1.25,) * 3}


def frame_cast(r, light):
    """The whole frame's average colour under this light: a roughly grey room
    (each channel +-8%, rooms are never exactly grey) times the light."""
    room = np.array([140, 140, 140], np.float32) * np.array([r.uniform(0.92, 1.08) for _ in range(3)])
    return tuple(float(v) for v in room * np.array(LIGHT_TINT.get(light, (1.0, 1.0, 1.0))))


def colour_case(r, colour, light, white_balance=None):
    """white_balance: None = as configured, True/False = force it for this case."""
    import interactive.config as IC
    crop = render_object(r, r.choice(COLOURS[colour]), light)
    name = get_dominant_color_name(crop)
    saved = IC.COLOUR_WHITE_BALANCE
    if white_balance is not None:
        IC.COLOUR_WHITE_BALANCE = white_balance
    try:
        rd = read_colour(crop, get_dominant_color_name, None, None, None, None, frame_cast(r, light))
    finally:
        IC.COLOUR_WHITE_BALANCE = saved
    if light == "dim" and colour in ("black", "gray"):
        ok_names = {colour, "black", "gray"}       # a dim grey IS dark grey or black
    elif colour in ("white", "gray") and light in ("dim", "bright", "shadow across"):
        ok_names = {"white", "gray"}               # lighting moves white <-> grey for people too
    else:
        ok_names = {colour}
    spoken_ok = rd.status in ("too_dark", "too_small", "none") or rd.name in ok_names or \
        (rd.status == "ambiguous" and rd.alternative in ok_names)
    return {"colour": colour, "light": light, "name": name, "ok_name": name in ok_names,
            "spoken": rd.name if rd.status != "ambiguous" else f"{rd.name} or {rd.alternative}",
            "status": rd.status, "ok_spoken": spoken_ok}


# ------------------------------------------------------------------ distance
DIST_CLASSES = ["phone", "remote", "bottle", "cup", "laptop", "book", "mouse", "chair", "couch", "bed",
                "table", "plant", "tv", "suitcase", "bicycle", "glasses", "keys", "wallet", "bag",
                "slippers", "shoes", "plate", "bowl", "pillow", "gas stove", "inhaler", "jug",
                "pill bottle", "medicine box", "thermometer"]


# (height, width) in metres, seen from the front
FURNITURE = {"chair": (0.90, 0.50), "couch": (0.85, 1.90), "bed": (0.60, 2.00), "table": (0.75, 1.20),
             "tv": (0.60, 1.00), "bicycle": (1.00, 1.70), "gas stove": (0.15, 0.70)}


def distance_case(r, cls, frame=(1280, 720)):
    """A pinhole camera with a lens near the assumed 65 degrees. Returns a dict."""
    W, H = frame
    hfov = r.uniform(58, 72)
    f_true = (W / 2) / math.tan(math.radians(hfov) / 2)
    f_used = DI.focal_px(W)
    if cls == "person":
        real = DI.PERSON_STANDING[0] * (1 + r.gauss(0, 0.06))
        sitting = r.random() < 0.25
        h_m = real * (0.76 if sitting else 1.0)   # seated: floor to the top of the head
        w_m = 0.45 * (1 + r.gauss(0, 0.15))
    else:
        size, unc = DI.OBJECT_SIZES[cls]
        real = size * max(0.4, 1 + r.gauss(0, unc / 2))   # within the range distance.py assumes
        if cls in FURNITURE:            # furniture stands one way up: its real height and width
            hh, ww = FURNITURE[cls]
            h_m = hh * max(0.5, 1 + r.gauss(0, 0.1))
            w_m = ww * max(0.5, 1 + r.gauss(0, 0.1)) * r.choice([1.0, r.uniform(0.5, 1.0)])  # turned
        else:
            h_m, w_m = (real, real * r.uniform(0.3, 0.9)) if r.random() < 0.5 else (real * r.uniform(0.3, 0.9), real)
        # tilted / turned: the longest side looks shorter than it is
        if r.random() < 0.4:
            tilt = math.cos(math.radians(r.uniform(0, 50)))
            h_m, w_m = (h_m * tilt, w_m) if h_m >= w_m else (h_m, w_m * tilt)
    d = r.uniform(0.4, 6.0)
    pw, ph = f_true * w_m / d, f_true * h_m / d
    lateral = r.uniform(-0.45, 0.45) * W
    cy = H * r.uniform(0.35, 0.75)
    cx = W / 2 + lateral
    jit = r.uniform(0.0, 0.08)
    pw *= 1 + r.uniform(-jit, jit)
    ph *= 1 + r.uniform(-jit, jit)
    box = (cx - pw / 2, cy - ph / 2, cx + pw / 2, cy + ph / 2)
    clipped = (max(0, box[0]), max(0, box[1]), min(W, box[2]), min(H, box[3]))
    if clipped[2] - clipped[0] < 3 or clipped[3] - clipped[1] < 3:
        return None
    if cls == "person":
        est = DI.person_distance(clipped, W, H, f_used)
    else:
        est = DI.object_distance(cls, clipped, W, H, f_used)
    words = DI.phrase(est)
    inside = est.known and (est.upper_bound_only and d <= est.high * 1.0001 or
                            not est.upper_bound_only and est.low <= d <= est.high)
    arm_wrong = words == "within arm's reach" and d > 1.2
    far_wrong = words == "far away" and d < 2.5
    return {"cls": cls, "true_m": round(d, 2), "words": words, "known": est.known,
            "upper": est.upper_bound_only, "cut": clipped != box, "inside": bool(inside),
            "arm_wrong": arm_wrong, "far_wrong": far_wrong,
            "err": (abs(math.log(est.metres / d)) if est.metres else None)}


# ------------------------------------------------------------------ announce
MIN_FRAMES = _K["MIN_FRAMES_TO_CONFIRM"]
MIN_SHARE = _K["MIN_CLASS_SHARE"]
SMOOTH = _K["CONF_SMOOTHING"]


class Gate:
    """sense_master.py's lock-on path for ONE track, step by step as in the loop:
    class vote -> ALLOWED_ITEMS -> smoothed confidence vs MIN_CONFIDENCE ->
    duplicate check -> track_votes (last 15) -> MIN_FRAMES / MIN_SHARE."""

    def __init__(self):
        self.votes = ClassVote()
        self.track_conf = {}
        self.track_votes = {}

    def frame(self, tid, coco_name, conf, now):
        name = self.votes.update(tid, coco_name, conf, now, fresh=True)
        if name == "person":
            entity = "person"
        elif name in ALLOWED_ITEMS:
            entity = ALLOWED_ITEMS[name]
        else:
            return None
        prev = self.track_conf.get(tid, conf)
        self.track_conf[tid] = (1 - SMOOTH) * prev + SMOOTH * conf
        if self.track_conf[tid] < MIN_CONFIDENCE.get(entity, DEFAULT_MIN_CONFIDENCE):
            return None
        v = self.track_votes.setdefault(tid, [])
        v.append(entity)
        if len(v) > 15:
            v.pop(0)
        winner, n = Counter(v).most_common(1)[0]
        if len(v) >= MIN_FRAMES and n / len(v) >= MIN_SHARE:
            return winner
        return None


ANNOUNCE_KINDS = ("real object, steady", "real object, flickering class", "real object, missed frames",
                  "phantom, low score", "phantom, one strong frame", "class swap after lock")


def announce_case(r, kind):
    g = Gate()
    pairs = [("cell phone", "remote", "phone"), ("cup", "bowl", "cup"), ("bottle", "vase", "bottle"),
             ("laptop", "tv", "laptop"), ("chair", "couch", "chair"), ("book", "laptop", "book")]
    main, other, sense = r.choice(pairs)
    floor = MIN_CONFIDENCE.get(sense, DEFAULT_MIN_CONFIDENCE)
    frames = r.randint(10, 30)
    first, said = None, set()
    for t in range(frames):
        now = t / 10.0
        if kind == "real object, steady":
            name, conf = main, r.uniform(floor + 0.05, 0.95)
        elif kind == "real object, flickering class":
            name = other if r.random() < 0.3 else main
            conf = r.uniform(floor, 0.9)
        elif kind == "real object, missed frames":
            if r.random() < 0.35:
                continue
            name, conf = main, r.uniform(floor + 0.02, 0.9)
        elif kind == "phantom, low score":
            if r.random() < 0.4:
                continue
            name, conf = main, r.uniform(0.10, floor - 0.03)
        elif kind == "phantom, one strong frame":
            name, conf = main, (0.9 if t == 2 else r.uniform(0.10, floor * 0.6))
        else:   # "class swap after lock": the object really is replaced by another kind
            name, conf = (main, 0.85) if t < frames // 2 else (other, 0.85)
        got = g.frame(7, name, conf, now)
        if got:
            said.add(got)
            if first is None:
                first = t
    fails = []
    real = kind.startswith("real") or kind == "class swap after lock"
    if real and first is None:
        fails.append(f"a real {sense} was never confirmed in {frames} frames")
    if real and first is not None and first > 8:
        fails.append(f"a real {sense} took {first + 1} frames to confirm")
    if not real and said:
        fails.append(f"a phantom {sense} was confirmed")
    if kind == "real object, flickering class" and len(said) > 1:
        fails.append(f"one object was confirmed as {sorted(said)}")
    return fails, first


def notifier_case(r):
    """Random pushes on a fake clock for 120 s; returns failures."""
    clock = [0.0]
    spoken = []
    busy = [0.0]
    n = Notifier(lambda t: spoken.append((clock[0], t)), lambda: clock[0] < busy[0], clock=lambda: clock[0])
    keys = [f"item{i}" for i in range(5)]
    pushed_p1 = []
    while clock[0] < 120:
        clock[0] += r.uniform(0.03, 0.4)
        if r.random() < 0.2:
            k = r.choice(keys)
            n.push(P2, k, f"{k} moved")
        if r.random() < 0.03:
            if n.push(P1, "near:chair", "Careful, a chair in front of you"):
                pushed_p1.append(clock[0])
        said = n.tick()
        if said:
            busy[0] = clock[0] + r.uniform(0.5, 2.0)
    fails = []
    last = {}
    for t, text in spoken:
        key = text
        cd = Notifier.P1_COOLDOWN_S if text.startswith("Careful") else Notifier.PER_ITEM_COOLDOWN_S
        if key in last and t - last[key] < cd - 1e-6:
            fails.append(f"'{text}' said twice {t - last[key]:.1f}s apart")
        last[key] = t
    p1_times = [t for t, x in spoken if x.startswith("Careful")]
    for t in pushed_p1:
        nxt = [s for s in p1_times if s >= t - 1e-9]
        if nxt and nxt[0] - t > 2.5:
            fails.append(f"safety warning waited {nxt[0] - t:.1f}s")
    return fails


# ------------------------------------------------------------------ scene
SCENE_CLASSES = ["cup", "bottle", "phone", "laptop", "book", "remote", "chair", "table", "couch", "bed",
                 "plant", "person", "bag", "tv", "dog"]


def scene_case(r, detail):
    """A random frame for interactive/scene.py. Returns failures [str]."""
    import re
    from interactive import scene as SC
    from interactive import text as TX
    from interactive.snapshot import SnapshotBuilder
    W, H = 1280, 720
    b = SnapshotBuilder()
    truth = []
    for k in range(r.randint(0, 9)):
        cls = r.choice(SCENE_CLASSES)
        big = cls in ("chair", "table", "couch", "bed", "person", "tv")
        bw, bh = (r.uniform(150, 600), r.uniform(200, 600)) if big else (r.uniform(30, 150), r.uniform(30, 160))
        x, y = r.uniform(0, W - bw), r.uniform(0, H - bh)
        dist = r.choice([None, r.uniform(0.5, 6.0)])
        person = r.choice([None, None, "Sneha"]) if cls == "person" else None
        label = person or ("My " + cls.title() if r.random() < 0.15 and cls != "person" else cls.title())
        phrase = f"about {max(1, round(dist * 3.28))} feet away" if dist else "distance unclear"
        b.see(k + 1, cls, label, person, (x, y, x + bw, y + bh), None, phrase, dist, W, H)
        truth.append((cls, person, dist, (x + bw / 2) / W * 65 - 32.5))
    b.frame_done(100.0, W, H)
    stairs = r.uniform(-30, 30) if r.random() < 0.08 else None
    try:
        s = SC.build(b.current, 100.1, None, detail, (), stairs)
    except Exception as e:      # noqa: BLE001
        return [f"exception: {type(e).__name__}: {e}"]
    fails = []
    hazard = stairs is not None and abs(stairs) <= 35 or any(
        c in SC.WALK_INTO and d is not None and d <= SC.HAZARD_M and abs(a) <= SC.AHEAD_DEG for c, _, d, a in truth)
    if hazard and not s.startswith("Careful"):
        fails.append("hazard not said first")
    if not hazard and "Careful" in s:
        fails.append("'Careful' without a hazard")
    if "Sneha" in s and not any(p == "Sneha" for _, p, _, _ in truth):
        fails.append("a name nobody verified")
    seen = {c for c, _, _, _ in truth} | {"stairs"}
    for w in re.findall(r"[a-z]+", s.lower()):
        c = TX.CLASS_WORDS.get(w)
        if c and c in TX.DETECTABLE and c not in seen and w not in ("people", "person") and \
                not (c == "person" and any(t[0] == "person" for t in truth)):
            fails.append(f"mentions a {c} that is not there")
    for num, word in re.findall(r"\b(two|three|four|five|six|seven|eight|nine) ([a-z]+)", s.lower()):
        c = TX.CLASS_WORDS.get(word) or TX.CLASS_WORDS.get(word.rstrip("s"))
        if c and sum(1 for t in truth if t[0] == c) < ["two", "three", "four", "five", "six", "seven",
                                                       "eight", "nine"].index(num) + 2:
            fails.append(f"counted {num} {word}, fewer are there")
    if detail == "concise" and len(s.split()) > 70:
        fails.append(f"concise answer is {len(s.split())} words")
    return fails
