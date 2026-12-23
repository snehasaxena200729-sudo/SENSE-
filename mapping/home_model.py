"""
home_model.py - the home as shapes: rooms, walls, doors and furniture. Pure Python.

The floor plan (home_plan.json) says how to WALK: spots joined by straight walks,
in the user's steps. This file turns it into a map you can LOOK at, and that
SENSE can measure: each room a rectangle, each door a gap in a wall, each place
(the stove, the bed, the mandir) a box with a size and a height.

    model = HomeModel.load()                    # plan + layout (home_layout.json)
    model.room_size("kitchen")                  -> (w_m, d_m) in metres
    model.describe_room("kitchen")              -> "The kitchen is about 4 by 2 metres. In it: ..."
    model.nearby("kitchen_5", facing=90)        -> [("stove", 1.0, "on your right"), ...]
    model.to_json()                             -> everything the dashboard draws in 2D and 3D

Coordinates are in STEPS on the sketch: x to the right, y up (towards the TV
cabinet). `step_m` turns steps into metres (0.7 by default; change it on the
dashboard). Rooms are {"x", "y", "w", "h"}: lower-left corner and size. Items
are {"x", "y", "w", "d", "h_m"}: centre, size along x and y, and height in metres.

The layout file is optional. Anything it leaves out is worked out from the plan
("auto"), so a new plan gets a 3D map at once and the guardian only fixes what
looks wrong. The walks, and so every spoken route, never change here.

    python -m mapping.home_model                # print the rooms and what is in them
"""

import json
import math
import os
import re
import tempfile
import time

from .floorplan import DIRS, MOVED_PREFIX, FloorPlan, PlanError, layout_path, norm, side_words, walk_key, wrap

STEP_M = 0.7
WALL_H_M = 2.8
PAD = 1.5                    # steps between a room's outermost spot and its wall
DOOR_W = 1.4                 # door width in steps
# Where two rooms meet: one wall between them ("shared", the default) or a wall each, side by side.
JOINS = ("shared", "side")
# Hazards the guardian marks on the map; SENSE says "Careful: <words> on the way."
HAZARDS = {"stairs": "stairs", "step": "a step", "wet": "a wet floor", "low": "a low shelf",
           "edge": "a sharp edge", "other": "something in the way"}
HAZARD_NEAR = 1.2            # steps: a hazard this close to a walk is warned about on it
MAX_HAZARDS = 40
HISTORY_KEEP = 20            # saved versions of the map kept for "go back to an earlier map"

# Furniture sizes in metres: (long side, short side, height). The long side runs along the wall.
SIZES = [
    (("washroom", "bathroom", "toilet"), (1.6, 1.4, 2.4)),
    (("bed",), (2.0, 1.6, 0.5)),
    (("sofa",), (2.0, 0.9, 0.8)),
    (("cupboard", "almirah", "wardrobe"), (1.2, 0.6, 2.0)),
    (("fridge",), (0.7, 0.7, 1.7)),
    (("stove",), (0.7, 0.5, 0.95)),
    (("slab", "counter"), (2.4, 0.6, 0.9)),
    (("sink",), (0.6, 0.5, 0.9)),
    (("tv",), (1.6, 0.45, 0.6)),
    (("mandir", "temple"), (0.8, 0.5, 1.3)),
    (("pillar", "column"), (0.45, 0.45, WALL_H_M)),
    (("dressing",), (1.0, 0.45, 1.4)),
    (("study table", "desk", "computer"), (1.2, 0.6, 0.75)),
    (("corner table",), (0.6, 0.6, 0.75)),
    (("table",), (1.2, 0.7, 0.75)),
]
DEFAULT_SIZE = (0.8, 0.6, 0.8)


def is_door_place(name, place):
    n = norm(name)
    return place.get("back_to_it") or n.endswith(" door") or n.endswith(" gate") or n == "gate"


def size_for(name):
    n = norm(name)
    for words, size in SIZES:
        if any(w in n for w in words):
            return size
    return DEFAULT_SIZE


def _vec(deg):
    r = math.radians(deg)
    return math.sin(r), math.cos(r)


def _num(v, lo, hi, what):
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) or not lo <= v <= hi:
        raise PlanError(f"{what} must be a number between {lo} and {hi}")
    return float(v)


def solve_positions(plan, rounds=400):
    """Where every spot is, in steps, fitting ALL the walks at once (least squares).

    floorplan._layout follows one path, so a walk that doesn't quite agree with the
    others (the 7-step diagonal from the pillar) bends the map. Here every walk
    pulls a little; the main gate stays at (0, 0) when the plan has one."""
    pos = {s: list(xy) for s, xy in plan.pos.items()}
    anchor = "gate" if "gate" in pos else next(iter(pos))
    walks = []
    for a, d, n, b in plan.data.get("walks", []):
        dx, dy = _vec(DIRS[d])
        walks.append((a, b, dx * n, dy * n))
    for _ in range(rounds):
        acc = {s: [0.0, 0.0, 0] for s in pos}
        for a, b, dx, dy in walks:
            ex = pos[b][0] - pos[a][0] - dx
            ey = pos[b][1] - pos[a][1] - dy
            acc[a][0] += ex
            acc[a][1] += ey
            acc[a][2] += 1
            acc[b][0] -= ex
            acc[b][1] -= ey
            acc[b][2] += 1
        for s, (sx, sy, k) in acc.items():
            if k and s != anchor:
                pos[s][0] += 0.5 * sx / k
                pos[s][1] += 0.5 * sy / k
    ax, ay = pos[anchor]
    return {s: (round(x - ax, 2), round(y - ay, 2)) for s, (x, y) in pos.items()}


def _overlap(a, b):
    ox = min(a["x"] + a["w"], b["x"] + b["w"]) - max(a["x"], b["x"])
    oy = min(a["y"] + a["h"], b["y"] + b["h"]) - max(a["y"], b["y"])
    return ox, oy


def _r(v):
    return round(v * 2) / 2          # half-steps: what a person can tell apart


def auto_layout(plan, pos=None):
    """A first-guess layout from the plan alone: rooms around their spots, things against walls."""
    pos = pos or solve_positions(plan)
    rooms = {}
    hall_key = next((k for k, r in plan.rooms.items() if not r.get("door")), None)
    by_room = {}
    for s, xy in pos.items():
        by_room.setdefault(plan._room_of.get(s), []).append(xy)
    for key, r in plan.rooms.items():
        pts = by_room.get(key) or [pos[r["stand"]]]
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        rect = {"x": min(xs) - PAD, "y": min(ys) - PAD, "w": max(xs) - min(xs) + 2 * PAD,
                "h": max(ys) - min(ys) + 2 * PAD}
        if r.get("door"):
            # the wall with the door runs through the doorway
            dx, dy = pos[r["door"]]
            inward = plan.door_facing(r["door"], inward=True)
            vx, vy = _vec(inward)
            if abs(vx) >= abs(vy):
                if vx > 0:
                    right = rect["x"] + rect["w"]
                    rect["x"], rect["w"] = dx, right - dx
                else:
                    rect["w"] = dx - rect["x"]
            else:
                if vy > 0:
                    top = rect["y"] + rect["h"]
                    rect["y"], rect["h"] = dy, top - dy
                else:
                    rect["h"] = dy - rect["y"]
        rooms[key] = rect
    if hall_key:
        # the hall's walls run through the doorways of the rooms off it
        hall = rooms[hall_key]
        own = [pos[s] for s in pos if plan._room_of.get(s) == hall_key and s not in
               {r.get("door") for r in plan.rooms.values()}]
        xs, ys = [p[0] for p in own], [p[1] for p in own]
        hall.update(x=min(xs) - PAD, y=min(ys) - PAD, w=max(xs) - min(xs) + 2 * PAD, h=max(ys) - min(ys) + 2 * PAD)
        sides = {}
        for key, r in plan.rooms.items():
            if r.get("door"):
                sides.setdefault(plan.door_facing(r["door"], inward=True), []).append(pos[r["door"]])
        for deg, pts in sides.items():
            vx, vy = _vec(deg)
            if abs(vx) >= abs(vy):
                edge = sorted(p[0] for p in pts)[len(pts) // 2]
                if vx > 0:
                    hall["w"] = edge - hall["x"]
                else:
                    hall["w"], hall["x"] = hall["x"] + hall["w"] - edge, edge
            else:
                edge = sorted(p[1] for p in pts)[len(pts) // 2]
                if vy > 0:
                    hall["h"] = edge - hall["y"]
                else:
                    hall["h"], hall["y"] = hall["y"] + hall["h"] - edge, edge
        for key, r in plan.rooms.items():
            # each room starts at the hall wall its door is in
            if not r.get("door"):
                continue
            rect = rooms[key]
            vx, vy = _vec(plan.door_facing(r["door"], inward=True))
            if abs(vx) >= abs(vy) and vx > 0:
                end_x = rect["x"] + rect["w"]
                rect["x"], rect["w"] = hall["x"] + hall["w"], end_x - hall["x"] - hall["w"]
            elif abs(vx) >= abs(vy):
                rect["w"] = hall["x"] - rect["x"]
            elif vy > 0:
                end_y = rect["y"] + rect["h"]
                rect["y"], rect["h"] = hall["y"] + hall["h"], end_y - hall["y"] - hall["h"]
            else:
                rect["h"] = hall["y"] - rect["y"]
    # rooms must not overlap: split each overlap down the middle of its thinner side
    keys = list(rooms)
    for i, ka in enumerate(keys):
        for kb in keys[i + 1:]:
            a, b = rooms[ka], rooms[kb]
            ox, oy = _overlap(a, b)
            if ox <= 0 or oy <= 0:
                continue
            if ox <= oy:
                left, right = (a, b) if a["x"] < b["x"] else (b, a)
                mid = (max(left["x"], right["x"]) + min(left["x"] + left["w"], right["x"] + right["w"])) / 2
                right_end = right["x"] + right["w"]
                left["w"] = mid - left["x"]
                right["x"], right["w"] = mid, right_end - mid
            else:
                low, high = (a, b) if a["y"] < b["y"] else (b, a)
                mid = (max(low["y"], high["y"]) + min(low["y"] + low["h"], high["y"] + high["h"])) / 2
                top = high["y"] + high["h"]
                low["h"] = mid - low["y"]
                high["y"], high["h"] = mid, top - mid
    rooms = {k: {n: _r(v) for n, v in r.items()} for k, r in rooms.items()}
    for r in rooms.values():
        r["w"], r["h"] = max(r["w"], 1.0), max(r["h"], 1.0)
    items = {}
    for key, p in plan.places.items():
        if is_door_place(p["name"], p):
            continue
        items[key] = _auto_item(plan, pos, rooms, key, p)
    return {"step_m": STEP_M, "wall_height_m": WALL_H_M, "rooms": rooms, "items": items}


def _auto_item(plan, pos, rooms, key, p):
    sx, sy = pos[p["stand"]]
    side = DIRS[p["side"]]
    vx, vy = _vec(side)
    long_m, short_m, h_m = size_for(p["name"])
    step_m = STEP_M
    along_x = abs(vy) >= abs(vx)                    # thing in front/behind: its long side runs along x
    w, d = (long_m / step_m, short_m / step_m) if along_x else (short_m / step_m, long_m / step_m)
    depth = d if along_x else w
    if norm(p["name"]) in ("pillar", "column") or "pillar" in norm(p["name"]):
        cx, cy = sx + vx * 0.8, sy + vy * 0.8
        return {"x": _r(cx * 2) / 2, "y": _r(cy * 2) / 2, "w": round(w, 2), "d": round(d, 2), "h_m": h_m}
    room = rooms.get(plan._room_of.get(p["stand"])) or {}
    reach = 1.0 + depth / 2
    if room:
        # against the wall on that side, if it is close
        if abs(vx) > abs(vy):
            wall = room["x"] + room["w"] if vx > 0 else room["x"]
            gap = abs(wall - sx)
        else:
            wall = room["y"] + room["h"] if vy > 0 else room["y"]
            gap = abs(wall - sy)
        if gap <= 3.5:
            reach = max(0.6, gap - depth / 2)
    cx, cy = sx + vx * reach, sy + vy * reach
    return {"x": round(cx * 4) / 4, "y": round(cy * 4) / 4, "w": round(w, 2), "d": round(d, 2), "h_m": h_m}


class HomeModel:
    def __init__(self, plan, layout=None):
        self.plan = plan
        self.pos = solve_positions(plan)
        self.auto = auto_layout(plan, self.pos)
        self.saved = layout or {}
        self.layout = self.merge(self.saved)
        self.warnings = self.check()

    # ------------------------------------------------------------ loading / saving
    @staticmethod
    def layout_path():
        return layout_path()

    @classmethod
    def load(cls, plan=None, path=None):
        path = path or cls.layout_path()
        layout = {}
        if os.path.isfile(path):
            with open(path, encoding="utf-8") as f:
                layout = json.load(f)
        plan = plan or FloorPlan.load(moved=layout.get("moved") or {}, added=layout.get("added") or {},
                                      paths=layout.get("paths") or [], steps=layout.get("steps") or {},
                                      door_walks=layout.get("door_walks") or {})
        return cls(plan, layout)

    def merge(self, layout):
        """The saved layout, checked, with everything it leaves out taken from `auto`."""
        if not isinstance(layout, dict):
            raise PlanError("the layout must be an object")
        out = {"step_m": _num(layout.get("step_m", self.auto["step_m"]), 0.3, 1.2, "step_m"),
               "wall_height_m": _num(layout.get("wall_height_m", self.auto["wall_height_m"]), 2.0, 5.0,
                                     "wall_height_m"),
               "rooms": {}, "items": {}, "moved": json.loads(json.dumps(self.plan.moved)),
               "added": json.loads(json.dumps(self.plan.added)),
               "paths": json.loads(json.dumps(self.plan.paths)),
               "steps": json.loads(json.dumps(self.plan.steps)),
               "door_walks": json.loads(json.dumps(self.plan.door_walks)), "doors": {}, "joins": {}}
        rooms = layout.get("rooms", {}) if layout.get("rooms") is not None else {}
        items = layout.get("items", {}) if layout.get("items") is not None else {}
        if not isinstance(rooms, dict) or not isinstance(items, dict):
            raise PlanError("rooms and items must be objects")
        for k in rooms:
            if norm(k) not in self.plan.rooms:
                raise PlanError(f"'{k}' is not a room in the floor plan")
        for k in items:
            if norm(k) not in self.plan.places:
                raise PlanError(f"'{k}' is not a place in the floor plan")
        rooms = {norm(k): v for k, v in rooms.items()}
        items = {norm(k): v for k, v in items.items()}
        for key, auto in self.auto["rooms"].items():
            r = rooms.get(key) or auto
            name = self.plan.rooms[key]["name"]
            if not isinstance(r, dict):
                raise PlanError(f"room {name} must be an object")
            out["rooms"][key] = {"x": _num(r.get("x"), -200, 200, f"{name} x"),
                                 "y": _num(r.get("y"), -200, 200, f"{name} y"),
                                 "w": _num(r.get("w"), 1, 80, f"{name} width"),
                                 "h": _num(r.get("h"), 1, 80, f"{name} depth")}
        doors = layout.get("doors") if layout.get("doors") is not None else {}
        if not isinstance(doors, dict):
            raise PlanError("doors must be an object")
        door_names = {norm(f"{r['name']} door") for r in self.plan.rooms.values() if r.get("door")} | \
            {norm(p["name"]) for p in self.plan.places.values() if is_door_place(p["name"], p)}
        for name, pt in doors.items():
            if norm(name) not in door_names:
                raise PlanError(f"'{name}' is not a door on the map")
            if not isinstance(pt, dict):
                raise PlanError(f"door '{name}' must be an object")
            out["doors"][norm(name)] = {"x": _num(pt.get("x"), -200, 200, f"{name} x"),
                                        "y": _num(pt.get("y"), -200, 200, f"{name} y")}
        joins = layout.get("joins") if layout.get("joins") is not None else {}
        if not isinstance(joins, dict):
            raise PlanError("joins must be an object")
        for pair, how in joins.items():
            parts = str(pair).split("|")
            if len(parts) != 2 or any(norm(p) not in self.plan.rooms for p in parts) or norm(parts[0]) == norm(parts[1]):
                raise PlanError(f"join '{pair}' must name two rooms, like 'hall|kitchen'")
            if how not in JOINS:
                raise PlanError(f"join '{pair}' must be one of: {', '.join(JOINS)}")
            out["joins"]["|".join(sorted(norm(p) for p in parts))] = how
        for key, auto in self.auto["items"].items():
            it = items.get(key) or auto
            name = self.plan.places[key]["name"]
            if not isinstance(it, dict):
                raise PlanError(f"{name} must be an object")
            out["items"][key] = {"x": _num(it.get("x"), -200, 200, f"{name} x"),
                                 "y": _num(it.get("y"), -200, 200, f"{name} y"),
                                 "w": _num(it.get("w"), 0.2, 20, f"{name} width"),
                                 "d": _num(it.get("d"), 0.2, 20, f"{name} depth"),
                                 "h_m": _num(it.get("h_m", auto["h_m"]), 0.1, 5.0, f"{name} height")}
        out["hazards"] = self._merge_hazards(layout.get("hazards"))
        out["background"] = self._merge_background(layout.get("background"))
        out["measured"] = self._merge_measured(layout.get("measured"))
        return out

    @staticmethod
    def _merge_hazards(raw):
        raw = [] if raw is None else raw
        if not isinstance(raw, list) or len(raw) > MAX_HAZARDS:
            raise PlanError(f"hazards must be a list of at most {MAX_HAZARDS}")
        out = []
        for i, hz in enumerate(raw, 1):
            if not isinstance(hz, dict) or hz.get("kind") not in HAZARDS:
                raise PlanError(f"hazard {i}: kind must be one of {', '.join(HAZARDS)}")
            note = hz.get("note") or ""
            if not isinstance(note, str) or len(note) > 60 or not re.fullmatch(r"[\w '’,.-]*", note):
                raise PlanError(f"hazard {i}: the note must be up to 60 letters")
            out.append({"kind": hz["kind"], "x": _num(hz.get("x"), -200, 200, f"hazard {i} x"),
                        "y": _num(hz.get("y"), -200, 200, f"hazard {i} y"), "note": note.strip()})
        return out

    @staticmethod
    def _merge_background(raw):
        if not raw:
            return None
        if not isinstance(raw, dict):
            raise PlanError("background must be an object")
        return {"x": _num(raw.get("x"), -400, 400, "background x"), "y": _num(raw.get("y"), -400, 400, "background y"),
                "w": _num(raw.get("w"), 1, 400, "background width"),
                "h": _num(raw.get("h"), 1, 400, "background height"),
                "opacity": _num(raw.get("opacity", 0.5), 0.05, 1.0, "background opacity"),
                "version": int(_num(raw.get("version", 1), 0, 1e12, "background version"))}

    def _merge_measured(self, raw):
        raw = {} if raw is None else raw
        if not isinstance(raw, dict):
            raise PlanError("measured must be an object")
        out = {}
        for k, m in raw.items():
            key = norm(k)
            if key not in self.plan.rooms or not isinstance(m, dict):
                raise PlanError(f"measured '{k}' is not a room on the map")
            src = m.get("source") or "sensor"
            if not isinstance(src, str) or len(src) > 40:
                raise PlanError(f"measured '{k}': source must be a short name")
            out[key] = {"w_m": _num(m.get("w_m"), 0.5, 60, f"measured {k} width"),
                        "h_m": _num(m.get("h_m"), 0.5, 60, f"measured {k} depth"),
                        "source": src, "at": _num(m.get("at", 0), 0, 1e11, f"measured {k} time")}
        return out

    def check(self):
        """Things that look wrong but don't stop the map from working (shown on the dashboard)."""
        out = []
        rooms = self.layout["rooms"]
        keys = list(rooms)
        for i, a in enumerate(keys):
            for b in keys[i + 1:]:
                ox, oy = _overlap(rooms[a], rooms[b])
                if ox > 0.25 and oy > 0.25:
                    out.append(f"{self.plan.rooms[a]['name']} and {self.plan.rooms[b]['name']} overlap.")
        for spot, (x, y) in self.pos.items():
            key = self.plan._room_of.get(spot)
            r = rooms.get(key)
            if r and spot not in self.door_spots() and not self._inside(r, x, y, 0.25):
                what = self._spot_label(spot)
                out.append(f"{what} is outside {self.plan.rooms[key]['name']}.")
        for key, it in self.layout["items"].items():
            room_key = self.plan._room_of.get(self.plan.places[key]["stand"])
            r = rooms.get(room_key)
            if r and not self._inside(r, it["x"], it["y"], 0.25):
                out.append(f"The {self.plan.places[key]['name']} is outside {self.plan.rooms[room_key]['name']}.")
        return out

    def hazard_words(self, hz):
        if hz["kind"] == "other" and hz.get("note"):
            return _thing(hz["note"]) if not hz["note"].lower().startswith(("a ", "an ", "the ")) else hz["note"]
        word = HAZARDS[hz["kind"]]
        return f"{word} ({hz['note']})" if hz.get("note") else word

    def hazard_walks(self):
        """{"a|b": ["stairs", ...]}: hazards within HAZARD_NEAR steps of each walk (navigate.Navigator)."""
        out = {}
        for hz in self.layout.get("hazards") or []:
            for a, _, _, b in self.plan.data.get("walks", []):
                if a not in self.pos or b not in self.pos:
                    continue
                if _seg_dist(hz["x"], hz["y"], *self.pos[a], *self.pos[b]) <= HAZARD_NEAR:
                    words = out.setdefault(walk_key(a, b), [])
                    w = self.hazard_words(hz)
                    if w not in words:
                        words.append(w)
        return out

    def _walks(self):
        """Every walk for the dashboard: ends, direction, steps, and where it came from."""
        drawn = {walk_key(p["from"], p["to"]) for p in self.plan.paths}
        base = {walk_key(w[0], w[3]): w[2] for w in self.plan.base_data.get("walks", [])}
        out = []
        for a, d, n, b in self.plan.data.get("walks", []):
            k = walk_key(a, b)
            out.append({"a": a, "b": b, "dir": d, "steps": n, "key": k,
                        "source": "drawn" if k in drawn else ("plan" if k in base else "thing"),
                        "plan_steps": base.get(k)})
        return out

    def spot_words(self, spot):
        """How a person would name a walking spot: 'by the sink', 'the middle of the kitchen'."""
        for p in self.plan.paths:
            if p.get("to") == spot and isinstance(p.get("name"), str) and p["name"].strip():
                return ("at the " + p["name"].strip()[:60]).replace("the my ", "my ")
        for r in self.plan.rooms.values():
            if r.get("door") == spot:
                return f"the {r['name']} door".replace("the my ", "my ")
        names = [p["name"] for p in self.plan.places.values()
                 if p["stand"] == spot and not spot.startswith(MOVED_PREFIX)]
        if names:
            return "by " + " and ".join(("" if n.lower().startswith("my ") else "the ") + n for n in names[:2])
        for r in self.plan.rooms.values():
            if r["stand"] == spot:
                return f"the middle of the {r['name']}".replace("the my ", "my ")
        return f"a point in the {self.plan.room_of(spot)}".replace("the my ", "my ")

    def _spot_label(self, spot):
        for p in self.plan.places.values():
            if p["stand"] == spot:
                return f"The spot by the {p['name']}"
        for r in self.plan.rooms.values():
            if r["stand"] == spot:
                return f"The middle of {r['name']}"
        return f"Walking spot {spot}"

    def save(self, layout, path=None):
        """Check a layout from the dashboard and write it. Returns the new model.
        layout["moved"]: things that really moved, and how to walk to them (floorplan.apply_moves)."""
        if not isinstance(layout, dict):
            raise PlanError("the layout must be an object")
        moved = layout.get("moved", self.plan.moved)
        added = layout.get("added", self.plan.added)
        paths = layout.get("paths", self.plan.paths)
        steps = layout.get("steps", self.plan.steps)
        door_walks = layout.get("door_walks", self.plan.door_walks)
        plan = FloorPlan(self.plan.base_data, moved or {}, added or {}, paths or [], steps or {}, door_walks or {})
        model = HomeModel(plan, layout)
        path = path or self.layout_path()
        data = {"_about": ["The home's shapes for the 3D map (mapping/home_model.py), in steps:",
                           "x right, y up the sketch. Saved from the guardian dashboard's Home map page.",
                           "Delete this file to go back to the shapes worked out from home_plan.json."],
                **model.layout}
        folder = os.path.dirname(os.path.abspath(path))
        _keep_version(path)
        fd, tmp = tempfile.mkstemp(prefix=".home_layout.", suffix=".json", dir=folder)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=1, ensure_ascii=False)
                f.write("\n")
            os.replace(tmp, path)
        except BaseException:
            if os.path.exists(tmp):
                os.unlink(tmp)
            raise
        model.saved = model.layout
        return model

    # ------------------------------------------------------------ geometry
    @staticmethod
    def _inside(r, x, y, margin=0.0):
        return r["x"] - margin <= x <= r["x"] + r["w"] + margin and r["y"] - margin <= y <= r["y"] + r["h"] + margin

    def door_spots(self):
        return {r["door"] for r in self.plan.rooms.values() if r.get("door")}

    def room_at(self, x, y):
        best = None
        for key, r in self.layout["rooms"].items():
            if self._inside(r, x, y):
                area = r["w"] * r["h"]
                if best is None or area < best[0]:
                    best = (area, key)
        return self.plan.rooms[best[1]]["name"] if best else None

    def doors(self):
        """Every door as a gap in a wall: {"name", "x", "y", "wall": "x"|"y", "width"} (steps).
        wall "x": the wall runs along x (a door in a top/bottom wall)."""
        out = []
        rooms = self.layout["rooms"]
        for key, r in self.plan.rooms.items():
            if not r.get("door"):
                continue
            x, y = self.pos[r["door"]]
            spot = [x, y]
            rect = rooms[key]
            over = self.layout.get("doors", {}).get(norm(f"{r['name']} door"))
            if over:
                x, y = over["x"], over["y"]
            d = self._on_wall(f"{r['name']} door", rect, x, y, key)
            d.update(spot=spot, side=None, room_key=key, door_spot=r["door"], moved=bool(over))
            out.append(d)
        hall_key = next((k for k, r in self.plan.rooms.items() if not r.get("door")), None)
        for key, p in self.plan.places.items():
            if not is_door_place(p["name"], p) or p["stand"] in self.door_spots():
                continue
            room_key = self.plan._room_of.get(p["stand"]) or hall_key
            rect = rooms.get(room_key)
            if not rect:
                continue
            x, y = self.pos[p["stand"]]
            spot = [x, y]
            vx, vy = _vec(DIRS[p["side"]])
            # the door is in the wall on that side of the spot
            if abs(vx) > abs(vy):
                x = rect["x"] + rect["w"] if vx > 0 else rect["x"]
            else:
                y = rect["y"] + rect["h"] if vy > 0 else rect["y"]
            over = self.layout.get("doors", {}).get(norm(p["name"]))
            if over:
                x, y = over["x"], over["y"]
            d = self._on_wall(p["name"], rect, x, y, room_key, outside=True)
            d.update(spot=spot, side=DIRS[p["side"]], room_key=room_key, door_spot=None, moved=bool(over))
            out.append(d)
        return out

    def _on_wall(self, name, rect, x, y, room_key, outside=False):
        walls = [("y", abs(x - rect["x"]), rect["x"], None), ("y", abs(x - rect["x"] - rect["w"]), rect["x"] + rect["w"], None),
                 ("x", abs(y - rect["y"]), None, rect["y"]), ("x", abs(y - rect["y"] - rect["h"]), None, rect["y"] + rect["h"])]
        wall, _, wx, wy = min(walls, key=lambda w: w[1])
        if wall == "y":
            x = wx
            y = min(max(y, rect["y"] + DOOR_W / 2), rect["y"] + rect["h"] - DOOR_W / 2)
        else:
            y = wy
            x = min(max(x, rect["x"] + DOOR_W / 2), rect["x"] + rect["w"] - DOOR_W / 2)
        return {"name": name, "x": round(x, 2), "y": round(y, 2), "wall": wall, "width": DOOR_W,
                "room": self.plan.rooms[room_key]["name"], "outside": outside}

    # ------------------------------------------------------------ what SENSE can ask
    def _room_key(self, room):
        k = norm(room)
        if k in self.plan.rooms:
            return k
        m = self.plan.find(room)
        if m is not None and m.kind == "room":
            return norm(m.name)
        return None

    def room_size(self, room):
        """(width, depth) of a room in metres, or None."""
        key = self._room_key(room)
        if key is None:
            return None
        r, s = self.layout["rooms"][key], self.layout["step_m"]
        return round(r["w"] * s, 1), round(r["h"] * s, 1)

    def items_in(self, room):
        key = self._room_key(room)
        if key is None:
            return []
        return [self.plan.places[k]["name"] for k in self.layout["items"]
                if self.plan._room_of.get(self.plan.places[k]["stand"]) == key]

    def describe_room(self, room):
        """One sentence for "what is in the kitchen" / "how big is this room"."""
        key = self._room_key(room)
        if key is None:
            return None
        name = self.plan.rooms[key]["name"]
        the = "the " + name if not name.lower().startswith(("my ", "the ")) else name
        if name.lower().startswith("my "):
            the = "your " + name[3:]
        w, d = self.room_size(name)
        r = self.layout["rooms"][key]
        size = (f"{the[0].upper() + the[1:]} is about {_m(max(w, d))} by {_m(min(w, d))}, "
                f"about {round(max(r['w'], r['h']))} by {round(min(r['w'], r['h']))} of your steps.")
        things = [_thing(n) for n in self.items_in(name)]
        if not things:
            return size
        return size + " In it: " + _join(things) + "."

    def nearby(self, spot, facing=0, radius=3.0):
        """Things within `radius` steps of a spot: [(name, steps, where words)], nearest first."""
        if spot not in self.pos:
            return []
        sx, sy = self.pos[spot]
        out = []
        for key, it in self.layout["items"].items():
            dx, dy = it["x"] - sx, it["y"] - sy
            dist = math.hypot(dx, dy)
            if dist > radius:
                continue
            bearing = math.degrees(math.atan2(dx, dy)) % 360
            out.append((self.plan.places[key]["name"], round(dist, 1), side_words(wrap(bearing - facing))))
        return sorted(out, key=lambda t: t[1])

    # ------------------------------------------------------------ for the dashboard
    def to_json(self):
        plan = self.plan
        return {
            "layout": self.layout,
            "auto": self.auto,
            "saved": bool(self.saved),
            "warnings": self.warnings,
            "rooms": [{"key": k, "name": r["name"], "door": bool(r.get("door")), "stand": list(self.pos[r["stand"]])}
                      for k, r in plan.rooms.items()],
            "items": [{"key": k, "name": plan.places[k]["name"], "added": bool(plan.places[k].get("added")),
                       "room": plan.room_of(plan.places[k]["stand"]),
                       "room_key": self.plan._room_of.get(plan.places[k]["stand"]),
                       "stand": list(self.pos[plan.places[k]["stand"]])} for k in self.layout["items"]],
            "doors": self.doors(),
            "spots": [{"id": s, "x": x, "y": y, "room": plan.room_of(s), "room_key": plan._room_of.get(s),
                       "door": s in self.door_spots(), "moved": s.startswith(MOVED_PREFIX),
                       "label": self.spot_words(s)} for s, (x, y) in self.pos.items()],
            "moved": self.layout["moved"],
            "walks": self._walks(),
        }


def _seg_dist(px, py, ax, ay, bx, by):
    dx, dy = bx - ax, by - ay
    t = 0.0 if dx == dy == 0 else max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy)))
    return math.hypot(px - ax - t * dx, py - ay - t * dy)


# ------------------------------------------------------------ earlier maps
_VERSION = re.compile(r"^[0-9]{10,13}$")


def history_dir(path=None):
    """Earlier saved maps live next to the layout file, in home_layout_history/."""
    path = path or layout_path()
    return os.path.join(os.path.dirname(os.path.abspath(path)), "home_layout_history")


def _keep_version(path):
    """Before a save replaces the map, keep a copy of it (the newest HISTORY_KEEP)."""
    if not os.path.isfile(path):
        return
    folder = history_dir(path)
    os.makedirs(folder, exist_ok=True)
    stamp = str(int(time.time() * 1000))
    with open(path, "rb") as f:
        data = f.read()
    with open(os.path.join(folder, stamp + ".json"), "wb") as f:
        f.write(data)
    old = sorted(n for n in os.listdir(folder) if n.endswith(".json") and _VERSION.match(n[:-5]))
    for n in old[:-HISTORY_KEEP]:
        os.unlink(os.path.join(folder, n))


def versions(path=None):
    """Earlier maps, newest first: [{"id", "at"}]."""
    folder = history_dir(path)
    if not os.path.isdir(folder):
        return []
    ids = sorted((n[:-5] for n in os.listdir(folder) if n.endswith(".json") and _VERSION.match(n[:-5])), reverse=True)
    return [{"id": i, "at": int(i) / 1000.0} for i in ids]


def load_version(vid, path=None):
    """The layout saved as version `vid` (a string of digits), or None."""
    if not isinstance(vid, str) or not _VERSION.match(vid):
        return None
    p = os.path.join(history_dir(path), vid + ".json")
    if not os.path.isfile(p):
        return None
    with open(p, encoding="utf-8") as f:
        data = json.load(f)
    data.pop("_about", None)
    return data


# ------------------------------------------------------------ real sizes from a sensor
def record_room_size(room, width_m, depth_m, source="depth sensor", now=None, path=None):
    """The hook for a depth sensor (or a tape measure): a room's real size in metres.

    Stored under "measured" in home_layout.json. The dashboard shows it next to the
    drawn size and the guardian can apply it with one tap; nothing is resized on its own.
    width_m runs left-right on the map, depth_m up-down. Returns the saved model."""
    model = HomeModel.load(path=path)
    key = model._room_key(room)
    if key is None:
        raise PlanError(f"'{room}' is not a room on the map")
    layout = json.loads(json.dumps(model.layout))
    layout.setdefault("measured", {})[key] = {"w_m": float(width_m), "h_m": float(depth_m),
                                              "source": str(source)[:40], "at": float(now or time.time())}
    return model.save(layout, path=path)


def _m(v):
    v = round(v * 2) / 2
    return ("1 metre" if v == 1 else f"{v:g} metres")


def _thing(name):
    n = name.lower()
    if n.startswith("my "):
        return "your " + name[3:]
    if n.startswith(("parents'", "mother's", "father's")):
        return "your " + name
    return "the " + name


def _join(parts):
    return parts[0] if len(parts) == 1 else ", ".join(parts[:-1]) + " and " + parts[-1]


def _main():
    model = HomeModel.load()
    print(f"Step = {model.layout['step_m']} m. Layout file: "
          f"{model.layout_path() if model.saved else 'none, worked out from the plan'}")
    for r in model.plan.rooms.values():
        print(" ", model.describe_room(r["name"]))
    for w in model.warnings:
        print("  check:", w)
    return 0


if __name__ == "__main__":
    raise SystemExit(_main())
