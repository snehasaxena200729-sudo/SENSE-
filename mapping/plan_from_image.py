"""A new home map from a picture of a floor plan (the guardian dashboard's "New map from a picture").

Two steps, so the guardian checks what was found before anything changes:

1. detect(jpeg_bytes) looks at the picture and returns what it found, in picture pixels:
   rooms (spaces closed in by walls), doors (gaps in a wall between two rooms, or in an
   outside wall) and any room names it could read (only when Tesseract is installed).
   Nothing is saved.

2. build(spec) takes the rooms and doors as the guardian confirmed them (with names, how
   many of the user's steps one pixel is, and which outside door is the main gate) and
   makes the two files SENSE uses:
     * a walking plan (the same format as home_plan.json): a spot in the middle of every
       room, a spot in every door, walks between them with a direction and steps, and the
       main gate. The room with the main gate is the hall; every other room is reached
       through its door (the one on the way from the hall).
     * the home's shapes (home_layout.json): each room's rectangle in steps, with the
       picture underneath so the guardian can fix things in the 2D editor.
   install(...) writes them, keeping the previous plan and map so they can be brought back.

The plan is written to home_plan.local.json next to the layout (gitignored), so
home_plan.json in the repository is never changed: deleting the local file, or restoring
"the original floor plan", goes back to it.
"""

import json
import math
import os
import re
import shutil
import time

from .floorplan import DIRS, FloorPlan, PlanError, layout_path, local_plan_path, norm

MAX_SIDE = 1000              # pixels: pictures are looked at this big at most
MAX_ROOMS = 24
_SLUG = re.compile(r"[^a-z0-9]+")
_SNAP_ID = re.compile(r"^[0-9]{10,13}$")


# ------------------------------------------------------------------ files
def plans_dir():
    return os.path.join(os.path.dirname(os.path.abspath(layout_path())), "home_plan_history")


# ------------------------------------------------------------------ 1. look at the picture
def _decode(jpeg):
    import cv2
    import numpy as np
    img = cv2.imdecode(np.frombuffer(jpeg, np.uint8), cv2.IMREAD_GRAYSCALE)
    if img is None:
        raise PlanError("the picture could not be read")
    h, w = img.shape
    k = min(1.0, MAX_SIDE / max(h, w))
    if k < 1.0:
        img = cv2.resize(img, (max(1, int(w * k)), max(1, int(h * k))), interpolation=cv2.INTER_AREA)
    return img, k


def wall_mask(gray):
    """Dark lines that are long enough to be walls (letters and small marks dropped)."""
    import cv2
    import numpy as np
    blur = cv2.GaussianBlur(gray, (3, 3), 0)
    _, dark = cv2.threshold(blur, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
    h, w = gray.shape
    n, labels, stats, _ = cv2.connectedComponentsWithStats(dark, 8)
    keep = np.zeros(n, bool)
    small = 0.06 * min(h, w)
    for i in range(1, n):
        bw, bh = stats[i, cv2.CC_STAT_WIDTH], stats[i, cv2.CC_STAT_HEIGHT]
        keep[i] = max(bw, bh) >= small
    return np.where(keep[labels], 255, 0).astype(np.uint8)


def detect(jpeg, read_names=True):
    """Rooms and doors found in a floor plan picture (pixels of the picture as sent)."""
    import cv2
    import numpy as np
    gray, k = _decode(jpeg)
    h, w = gray.shape
    walls = wall_mask(gray)
    # close the gaps of doors so each room is a closed space: join wall ends that line up
    # across a gap (a door is about a tenth of the home wide or less)
    gap = max(3, int(round(0.11 * min(h, w))))
    closed = cv2.morphologyEx(walls, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_RECT, (gap, 1)))
    closed = cv2.morphologyEx(closed, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_RECT, (1, gap)))
    closed = cv2.bitwise_or(closed, walls)
    closed = cv2.dilate(closed, cv2.getStructuringElement(cv2.MORPH_RECT, (3, 3)))
    free = cv2.bitwise_not(closed)
    n, labels, stats, _ = cv2.connectedComponentsWithStats(free, 4)
    rooms = []
    for i in range(1, n):
        x, y, bw, bh, area = stats[i]
        if x == 0 or y == 0 or x + bw >= w or y + bh >= h:
            continue                                  # outside the home
        if area < 0.006 * w * h:
            continue
        pad = 2.0
        rx, ry = max(0.0, x - pad), max(0.0, y - pad)
        rooms.append({"x": rx, "y": ry, "w": min(w, x + bw + pad) - rx, "h": min(h, y + bh + pad) - ry,
                      "fill": round(float(area) / (bw * bh), 2)})
    rooms.sort(key=lambda r: -r["w"] * r["h"])
    rooms = rooms[:MAX_ROOMS]
    doors = _find_doors(walls, rooms, max(3, int(round(0.03 * min(h, w)))))
    names = _read_names(gray, rooms) if read_names else {}
    for i, r in enumerate(rooms):
        r["name"] = names.get(i, "")
    s = 1.0 / k
    out_rooms = [{"x": round(r["x"] * s, 1), "y": round(r["y"] * s, 1), "w": round(r["w"] * s, 1),
                  "h": round(r["h"] * s, 1), "name": r["name"]} for r in rooms]
    out_doors = [{"x": round(d["x"] * s, 1), "y": round(d["y"] * s, 1), "a": d["a"], "b": d["b"],
                  "width": round(d["width"] * s, 1)} for d in doors]
    return {"width": int(round(w * s)), "height": int(round(h * s)), "rooms": out_rooms, "doors": out_doors,
            "read_names": bool(names)}


def _runs(mask_line, min_len):
    """(start, length) of runs of True at least min_len long."""
    out, start = [], None
    for i, v in enumerate(list(mask_line) + [False]):
        if v and start is None:
            start = i
        elif not v and start is not None:
            if i - start >= min_len:
                out.append((start, i - start))
            start = None
    return out


def _find_doors(walls, rooms, gap):
    """A gap in the wall between two rooms (or in an outside wall) is a door."""
    import numpy as np
    h, w = walls.shape
    band = max(2, gap)
    min_door = max(3, int(gap * 0.6))
    doors = []

    def open_along(axis, fixed, a, b):
        """Where along a wall line there is no wall: [(centre, width)]."""
        a, b = int(max(0, a)), int(min((w if axis == "x" else h), b))
        if b - a < min_door:
            return []
        lo, hi = int(max(0, fixed - band)), int(min((h if axis == "x" else w), fixed + band + 1))
        strip = walls[lo:hi, a:b] if axis == "x" else walls[a:b, lo:hi].T
        if strip.size == 0:
            return []
        no_wall = ~(strip > 0).any(axis=0)
        # a gap that is open for the whole room side is not a door, it is no wall at all
        return [(a + s + n / 2.0, n) for s, n in _runs(no_wall, min_door) if n < 0.8 * (b - a)]

    sides = []
    for i, r in enumerate(rooms):
        sides += [(i, "x", r["y"], r["x"], r["x"] + r["w"], -1), (i, "x", r["y"] + r["h"], r["x"], r["x"] + r["w"], 1),
                  (i, "y", r["x"], r["y"], r["y"] + r["h"], -1), (i, "y", r["x"] + r["w"], r["y"], r["y"] + r["h"], 1)]

    def room_beyond(i, x, y):
        """The smallest other room containing (x, y), or None (outside the home)."""
        best = None
        for j, r in enumerate(rooms):
            if j != i and r["x"] <= x <= r["x"] + r["w"] and r["y"] <= y <= r["y"] + r["h"]:
                if best is None or r["w"] * r["h"] < rooms[best]["w"] * rooms[best]["h"]:
                    best = j
        return best

    used = set()
    for si, (i, axis, fixed, a, b, out) in enumerate(sides):
        # the room on the other side of this wall, if any
        other = None
        for sj, (j, axis2, fixed2, a2, b2, _) in enumerate(sides):
            if j != i and axis2 == axis and abs(fixed2 - fixed) <= gap * 1.5 and min(b, b2) - max(a, a2) > min_door:
                other = (j, (fixed + fixed2) / 2.0, max(a, a2), min(b, b2))
                break
        if other is not None:
            j, line, lo, hi = other
            key = (min(i, j), max(i, j))
            if key in used:
                continue
            gaps = open_along(axis, line, lo, hi)
            if gaps:
                used.add(key)
                c, n = max(gaps, key=lambda g: g[1])
                x, y = (c, line) if axis == "x" else (line, c)
                doors.append({"x": x, "y": y, "a": key[0], "b": key[1], "width": n})
        else:
            for c, n in open_along(axis, fixed, a, b):
                x, y = (c, fixed) if axis == "x" else (fixed, c)
                # a room inside another one (a washroom in a bedroom) opens into that room
                px, py = (x, y + out * band * 2) if axis == "x" else (x + out * band * 2, y)
                j = room_beyond(i, px, py)
                if j is not None:
                    key = (min(i, j), max(i, j))
                    if key in used:
                        continue
                    used.add(key)
                    doors.append({"x": x, "y": y, "a": key[0], "b": key[1], "width": n})
                else:
                    doors.append({"x": x, "y": y, "a": i, "b": None, "width": n})
    return doors


def _read_names(gray, rooms):
    """Room names written on the plan, when Tesseract is installed ({} otherwise)."""
    try:
        from ocr.config import OCRConfig
        from ocr.ocr_engine import OCREngine
        engine = OCREngine(OCRConfig())
        if not engine.available:
            return {}
        res = engine.read_blocking(gray, psm=11)
        engine.close()
    except Exception:                                  # noqa: BLE001  names are optional
        return {}
    if not res.ok:
        return {}
    names = {}
    for word in res.words:
        t = re.sub(r"[^A-Za-z' ]", "", word.text).strip()
        if len(t) < 3 or word.conf < 50:
            continue
        cx, cy = word.left + word.width / 2.0, word.top + word.height / 2.0
        for i, r in enumerate(rooms):
            if r["x"] <= cx <= r["x"] + r["w"] and r["y"] <= cy <= r["y"] + r["h"]:
                names[i] = (names.get(i, "") + " " + t.lower()).strip()[:30]
                break
    return names


# ------------------------------------------------------------------ 2. build the plan
def _dir_and_steps(ax, ay, bx, by):
    dx, dy = bx - ax, by - ay
    deg = (round(math.degrees(math.atan2(dx, dy)) / 45.0) * 45) % 360
    name = next(n for n, d in DIRS.items() if d == deg)
    return name, max(0.5, min(60.0, round(math.hypot(dx, dy) * 2) / 2))


def _slug(name):
    return _SLUG.sub("_", norm(name)).strip("_") or "room"


def _num(v, what, lo=-1e6, hi=1e6):
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) or not lo <= v <= hi:
        raise PlanError(f"{what} must be a number")
    return float(v)


def build(spec):
    """(plan, layout) from the rooms and doors the guardian confirmed.

    spec = {"width": px, "height": px, "steps_per_px": f,
            "rooms": [{"name", "x", "y", "w", "h"}],                      picture pixels, y down
            "doors": [{"x", "y", "a": room index, "b": room index or None, "name": for outside doors}],
            "gate": index into doors (an outside door of the hall)}"""
    if not isinstance(spec, dict):
        raise PlanError("send the rooms and doors")
    W, H = _num(spec.get("width"), "width", 1, 20000), _num(spec.get("height"), "height", 1, 20000)
    spp = _num(spec.get("steps_per_px"), "the scale", 1e-4, 10)
    rooms_in, doors_in = spec.get("rooms"), spec.get("doors")
    if not isinstance(rooms_in, list) or not 1 <= len(rooms_in) <= MAX_ROOMS:
        raise PlanError(f"give between 1 and {MAX_ROOMS} rooms")
    if not isinstance(doors_in, list) or len(doors_in) > 80:
        raise PlanError("doors must be a list")
    rooms, seen = [], set()
    for i, r in enumerate(rooms_in, 1):
        if not isinstance(r, dict):
            raise PlanError(f"room {i} must be an object")
        name = re.sub(r"\s+", " ", str(r.get("name") or "")).strip().lower()
        if not re.fullmatch(r"[a-z][a-z0-9' ]{1,28}[a-z0-9']", name or ""):
            raise PlanError(f"room {i}: give it a name of 3 to 30 letters, like kitchen")
        if norm(name) in seen:
            raise PlanError(f"two rooms are called '{name}'")
        seen.add(norm(name))
        x, y = _num(r.get("x"), f"{name} x", -W, 2 * W), _num(r.get("y"), f"{name} y", -H, 2 * H)
        w, h = _num(r.get("w"), f"{name} width", 1, 2 * W), _num(r.get("h"), f"{name} depth", 1, 2 * H)
        # to steps, y up the sketch (like home_plan.json)
        rooms.append({"name": name, "key": norm(name), "slug": _slug(name),
                      "x": x * spp, "y": (H - y - h) * spp, "w": w * spp, "h": h * spp})
    doors = []
    for i, d in enumerate(doors_in, 1):
        if not isinstance(d, dict):
            raise PlanError(f"door {i} must be an object")
        a, b = d.get("a"), d.get("b")
        if not isinstance(a, int) or not 0 <= a < len(rooms) or (b is not None and (not isinstance(b, int)
                                                                                     or not 0 <= b < len(rooms) or b == a)):
            raise PlanError(f"door {i} must name the rooms it joins")
        doors.append({"x": _num(d.get("x"), f"door {i} x", -W, 2 * W) * spp,
                      "y": (H - _num(d.get("y"), f"door {i} y", -H, 2 * H)) * spp, "a": a, "b": b,
                      "name": str(d.get("name") or "").strip().lower()[:30]})
    gate = spec.get("gate")
    if not isinstance(gate, int) or not 0 <= gate < len(doors) or doors[gate]["b"] is not None:
        raise PlanError("pick the main gate: a door in an outside wall")
    hub = doors[gate]["a"]

    # every room is reached from the hall through one door: a tree over the doors
    parent, via, order = {hub: None}, {}, [hub]
    todo = [hub]
    while todo:
        cur = todo.pop(0)
        for di, d in enumerate(doors):
            if d["b"] is None or cur not in (d["a"], d["b"]):
                continue
            nxt = d["b"] if d["a"] == cur else d["a"]
            if nxt not in parent:
                parent[nxt], via[nxt] = cur, di
                order.append(nxt)
                todo.append(nxt)
    lost = [rooms[i]["name"] for i in range(len(rooms)) if i not in parent]
    if lost:
        raise PlanError(f"no door leads into: {', '.join(lost)}. Add a door to each room")

    def centre(r):
        return r["x"] + r["w"] / 2.0, r["y"] + r["h"] / 2.0

    spot_at, walks = {}, []

    def walk(a, b):
        (ax, ay), (bx, by) = spot_at[a], spot_at[b]
        d, n = _dir_and_steps(ax, ay, bx, by)
        walks.append([a, d, n, b])

    # every room is open floor: each of its spots (middle, doors, outside doors) is joined
    # straight to every other, so "from the main gate to the bedroom door" is one walk
    group = {i: [] for i in order}
    for i in order:
        spot_at[f"{rooms[i]['slug']}_c"] = centre(rooms[i])
        group[i].append(f"{rooms[i]['slug']}_c")
    plan_rooms, places = {}, {}
    for i in order:
        r = rooms[i]
        if i == hub:
            plan_rooms[r["name"]] = {"stand": f"{r['slug']}_c", "door": None}
            continue
        d = doors[via[i]]
        door = f"{r['slug']}_door"
        spot_at[door] = (d["x"], d["y"])
        group[parent[i]].append(door)
        group[i].append(door)
        plan_rooms[r["name"]] = {"stand": f"{r['slug']}_c", "door": door}
    # outside doors: the main gate, and others (a balcony door) as places to go to
    used_names = {r["key"] for r in rooms}
    for di, d in enumerate(doors):
        if d["b"] is not None:
            continue
        r = rooms[d["a"]]
        cx, cy = centre(r)
        # straight out through the nearest wall of the room
        edges = [(abs(d["x"] - r["x"]), "left", (1, 0)), (abs(d["x"] - r["x"] - r["w"]), "right", (-1, 0)),
                 (abs(d["y"] - r["y"]), "down", (0, 1)), (abs(d["y"] - r["y"] - r["h"]), "up", (0, -1))]
        _, out_dir, (ix, iy) = min(edges, key=lambda e: e[0])
        if di == gate:
            name, spot = "main gate", "gate"
        else:
            name = d["name"] or f"{r['name']} outside door"
            if not name.endswith(("door", "gate")):
                name += " door"
            spot = f"{_slug(name)}_spot"
        if norm(name) in used_names:
            continue
        used_names.add(norm(name))
        # stand one step inside the door, then the walk to the middle of the room
        spot_at[spot] = (d["x"] + ix, d["y"] + iy)
        group[d["a"]].append(spot)
        places[name] = {"stand": spot, "side": out_dir, "back_to_it": True} if di == gate else \
            {"stand": spot, "side": out_dir}
    def bend(a, b):
        """How far (degrees) the straight line a-b is from the nearest of the 8 directions."""
        (ax, ay), (bx, by) = spot_at[a], spot_at[b]
        deg = math.degrees(math.atan2(bx - ax, by - ay)) % 45
        return min(deg, 45 - deg)

    for i in order:
        spots = group[i]
        for k, a in enumerate(spots):
            for b in spots[k + 1:]:
                if bend(a, b) <= 8:
                    walk(a, b)            # close enough to one of the 8 directions: walk straight
                else:
                    # along one wall direction, then the other (the corner is inside the room)
                    (ax, ay), (bx, by) = spot_at[a], spot_at[b]
                    corner = f"{rooms[i]['slug']}_{a}_{b}"
                    r = rooms[i]

                    def depth(p):          # how far inside the room a point is (negative: outside)
                        return min(p[0] - r["x"], r["x"] + r["w"] - p[0], p[1] - r["y"], r["y"] + r["h"] - p[1])
                    spot_at[corner] = max(((bx, ay), (ax, by)), key=depth)
                    walk(a, corner)
                    walk(corner, b)
    plan = {"_about": ["Made on the guardian dashboard from a picture of the floor plan "
                       f"({time.strftime('%d %b %Y')}). Distances are in the user's steps.",
                       "Directions are as on the picture: up = the top of the picture.",
                       "Change it on the dashboard's Home Map page, or go back to the previous plan there."],
            "walks": walks, "rooms": plan_rooms, "places": places, "ambiguous": {}}
    fp = FloorPlan(plan)                               # raises PlanError if it doesn't hold together
    # the map is drawn where SENSE's walks put the spots: move the rooms (and the picture)
    # by the average difference between the two
    from .home_model import solve_positions
    pos = solve_positions(fp)
    common = [k for k in spot_at if k in pos]
    ox = sum(pos[k][0] - spot_at[k][0] for k in common) / len(common)
    oy = sum(pos[k][1] - spot_at[k][1] for k in common) / len(common)
    for r in rooms:
        r["x"] += ox
        r["y"] += oy
    layout = {"step_m": float(spec.get("step_m") or 0.7) if isinstance(spec.get("step_m"), (int, float)) else 0.7,
              "wall_height_m": 2.7,
              "rooms": {r["key"]: {"x": round(r["x"], 2), "y": round(r["y"], 2), "w": round(max(1.0, r["w"]), 2),
                                   "h": round(max(1.0, r["h"]), 2)} for r in rooms},
              "items": {},
              "background": {"x": round(ox, 2), "y": round(oy, 2), "w": round(W * spp, 2), "h": round(H * spp, 2), "opacity": 0.35,
                             "version": int(_num(spec.get("version", 1), "picture version", 0, 1e12))}}
    return plan, layout


# ------------------------------------------------------------------ 3. use it, and go back
def _snapshot(label):
    """Keep the plan and map in use now (the original plan has no local file)."""
    folder = os.path.join(plans_dir(), str(int(time.time() * 1000)))
    os.makedirs(folder, exist_ok=True)
    for src, name in ((local_plan_path(), "plan.json"), (layout_path(), "layout.json")):
        if os.path.isfile(src):
            shutil.copyfile(src, os.path.join(folder, name))
    with open(os.path.join(folder, "about.json"), "w", encoding="utf-8") as f:
        json.dump({"label": label, "at": time.time(), "original": not os.path.isfile(local_plan_path())}, f)
    return os.path.basename(folder)


def _write(path, data):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1, ensure_ascii=False)
        f.write("\n")
    os.replace(tmp, path)


def install(plan, layout, label="before the map from a picture"):
    """Use a new plan and map; the ones in use now are kept (plans())."""
    from .home_model import HomeModel
    _snapshot(label)
    _write(local_plan_path(), plan)
    model = HomeModel(FloorPlan(plan), {})
    return model.save(layout)


def plans():
    """Plans that can be brought back, newest first: [{"id", "at", "label", "original"}]."""
    folder = plans_dir()
    if not os.path.isdir(folder):
        return []
    out = []
    for n in sorted(os.listdir(folder), reverse=True):
        p = os.path.join(folder, n, "about.json")
        if _SNAP_ID.match(n) and os.path.isfile(p):
            with open(p, encoding="utf-8") as f:
                about = json.load(f)
            out.append({"id": n, "at": about.get("at"), "label": about.get("label", ""),
                        "original": bool(about.get("original"))})
    return out[:20]


def restore(snap_id):
    """Bring back a kept plan and map (the ones in use now are kept too)."""
    if not isinstance(snap_id, str) or not _SNAP_ID.match(snap_id):
        raise PlanError("that plan was not found")
    folder = os.path.join(plans_dir(), snap_id)
    if not os.path.isdir(folder):
        raise PlanError("that plan was not found")
    _snapshot("before going back to an earlier plan")
    plan, lay = os.path.join(folder, "plan.json"), os.path.join(folder, "layout.json")
    if os.path.isfile(plan):
        shutil.copyfile(plan, local_plan_path())
    elif os.path.isfile(local_plan_path()):
        os.remove(local_plan_path())                   # back to home_plan.json
    if os.path.isfile(lay):
        shutil.copyfile(lay, layout_path())
    elif os.path.isfile(layout_path()):
        os.remove(layout_path())
