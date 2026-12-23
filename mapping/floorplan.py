"""
floorplan.py - the home's floor plan in steps, and spoken routes through it. Pure Python.

The plan (mapping/home_plan.json, or the file named by SENSE_HOME_PLAN) is a list
of straight walks between named spots, each with a direction as drawn on the
sketch (up / down / left / right) and a number of the user's own steps:

    ["gate", "up", 4, "hall_pillar"]      # from the main gate, 4 steps up the sketch

Every walk can be taken both ways. Rooms and places (the stove, the mandir, ...)
each name the spot where you stand and which side of you the thing is on.

    plan = FloorPlan.load()
    plan.find("the kitchen")              -> Match(kind="room", name="kitchen", ...)
    route = plan.route("gate", "kitchen_1", start_facing="up")
    route.legs                            -> [Leg(dir=0, steps=6, ...), Leg(dir=90, steps=7, ...)]

Directions are degrees on the sketch: 0 = up, 90 = right, 180 = down, 270 = left.
A turn of +90 is "turn right", the same sign as SENSE's camera heading.

Nothing here speaks, sees or stores anything; navigate.py does the talking.
    python -m mapping.floorplan check     # validate the plan and print every room-to-room route
"""

import difflib
import heapq
import json
import os
import re
from dataclasses import dataclass, field

DIRS = {"up": 0, "up-right": 45, "right": 90, "down-right": 135, "down": 180,
        "down-left": 225, "left": 270, "up-left": 315}
DIR_NAMES = {v: k for k, v in DIRS.items()}
DEFAULT_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "home_plan.json")


class PlanError(ValueError):
    pass


DEFAULT_LAYOUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "home_layout.json")
MOVED_PREFIX = "at_"
MAX_MOVE_STEPS = 30


def local_plan_path():
    """A plan made on the dashboard from a picture (plan_from_image.py). Used instead of
    home_plan.json when it exists; it sits next to the layout file and is gitignored."""
    return os.environ.get("SENSE_HOME_PLAN_LOCAL") or os.path.join(
        os.path.dirname(os.path.abspath(layout_path())), "home_plan.local.json")


def plan_path():
    """The walking plan in use: SENSE_HOME_PLAN, else the dashboard's local plan, else home_plan.json."""
    if os.environ.get("SENSE_HOME_PLAN"):
        return os.environ["SENSE_HOME_PLAN"]
    local = local_plan_path()
    return local if os.path.isfile(local) else DEFAULT_PATH


def layout_path():
    """The guardian's saved map (home_model.py). It may also say where things were MOVED to."""
    return os.environ.get("SENSE_HOME_LAYOUT") or DEFAULT_LAYOUT


def moved_spot(name):
    return MOVED_PREFIX + re.sub(r"[^a-z0-9]+", "_", norm(name)).strip("_")


_NEW_NAME = re.compile(r"^[a-z0-9][a-z0-9' ]{1,38}[a-z0-9']$")


PATH_SPOT = re.compile(r"^path_[0-9]{1,3}$")


def walk_key(a, b):
    return "|".join(sorted((a, b)))


def apply_paths(data, paths=None, steps=None):
    """The plan with walking paths drawn on the dashboard, and step counts changed there.

    paths = [{"from": "hall_c8", "to": "path_1", "dir": "left", "steps": 3}, ...]
      "to" is a spot that exists, or a new point named path_<number>.
    steps = {"gate|hall_pillar": 5}: a new step count for a walk (either way round)."""
    if not paths and not steps:
        return data
    out = json.loads(json.dumps(data))
    walks = out.setdefault("walks", [])
    if steps:
        if not isinstance(steps, dict):
            raise PlanError("step changes must be an object")
        for k, n in steps.items():
            hit = [w for w in walks if len(w) == 4 and walk_key(w[0], w[3]) == "|".join(sorted(str(k).split("|")))]
            if not hit:
                raise PlanError(f"step change '{k}': there is no walk between those spots")
            if isinstance(n, bool) or not isinstance(n, (int, float)) or not 0.5 <= n <= 60:
                raise PlanError(f"step change '{k}': steps must be a number from 0.5 to 60")
            for w in hit:
                w[2] = round(float(n) * 2) / 2
    if paths:
        if not isinstance(paths, list):
            raise PlanError("paths must be a list")
        spots = {w[0] for w in walks} | {w[3] for w in walks}
        pairs = {walk_key(w[0], w[3]) for w in walks}
        for i, pth in enumerate(paths, 1):
            if not isinstance(pth, dict):
                raise PlanError(f"path {i} must be an object")
            a, b, d, n = pth.get("from"), pth.get("to"), pth.get("dir"), pth.get("steps")
            if a not in spots:
                raise PlanError(f"path {i}: it must start at a walking spot")
            if not isinstance(b, str) or (b not in spots and not PATH_SPOT.match(b)) or b == a:
                raise PlanError(f"path {i}: it must end at another walking spot or a new point")
            if d not in DIRS:
                raise PlanError(f"path {i}: direction must be one of {', '.join(DIRS)}")
            if isinstance(n, bool) or not isinstance(n, (int, float)) or not 0.5 <= n <= 60:
                raise PlanError(f"path {i}: steps must be a number from 0.5 to 60")
            if walk_key(a, b) in pairs:
                raise PlanError(f"path {i}: there is already a path between those spots")
            walks.append([a, d, round(float(n) * 2) / 2, b])
            spots.add(b)
            pairs.add(walk_key(a, b))
    return out


def apply_doors(data, door_walks=None):
    """The plan with doors moved on the dashboard: each moved door gets new walks.

    door_walks = {"kitchen": {"in": {"from": "hall_c6", "dir": "right", "steps": 3},
                              "out": {"to": "kitchen_1", "dir": "right", "steps": 1}}}
      in:  from a spot on the hall side to the door; out: from the door to a spot in the room.
    The door's old walks are dropped. FloorPlan checks that no room ends up joined
    to another except through its door."""
    if not door_walks:
        return data
    if not isinstance(door_walks, dict):
        raise PlanError("moved doors must be an object")
    out = json.loads(json.dumps(data))
    rooms = {norm(k): r for k, r in out.get("rooms", {}).items()}
    for room, dw in door_walks.items():
        r = rooms.get(norm(room))
        if r is None or not r.get("door"):
            raise PlanError(f"moved door '{room}': not a room with a door")
        if not isinstance(dw, dict) or not isinstance(dw.get("in"), dict) or not isinstance(dw.get("out"), dict):
            raise PlanError(f"moved door '{room}': give the walk in to the door and the walk out of it")
        door = r["door"]
        spots = {w[0] for w in out["walks"]} | {w[3] for w in out["walks"]}
        new = []
        for side, a_key in (("in", "from"), ("out", "to")):
            leg = dw[side]
            other, d, n = leg.get(a_key), leg.get("dir"), leg.get("steps")
            if other not in spots or other == door:
                raise PlanError(f"moved door '{room}': the walk {side} must use a walking spot")
            if d not in DIRS:
                raise PlanError(f"moved door '{room}': direction must be one of {', '.join(DIRS)}")
            if isinstance(n, bool) or not isinstance(n, (int, float)) or not 0.5 <= n <= 60:
                raise PlanError(f"moved door '{room}': steps must be a number from 0.5 to 60")
            n = round(float(n) * 2) / 2
            new.append([other, d, n, door] if side == "in" else [door, d, n, other])
        out["walks"] = [w for w in out["walks"] if door not in (w[0], w[3])] + new
    return out


def apply_added(data, added):
    """The plan with things ADDED on the dashboard (a second sofa, a new chair).

    added = {"guest sofa": {"from": "hall_c8", "dir": "left", "steps": 1, "like": "hall sofa"}}
    Each becomes a place SENSE can find by name, reached like a moved thing (apply_moves)."""
    if not added:
        return data
    if not isinstance(added, dict):
        raise PlanError("added things must be an object")
    out = json.loads(json.dumps(data))
    taken = {norm(k) for k in out.get("places", {})} | {norm(k) for k in out.get("rooms", {})}
    for name in list(out.get("places", {}).values()) + list(out.get("rooms", {}).values()):
        taken.update(norm(a) for a in name.get("aliases", []))
    places = out.setdefault("places", {})
    moved = {}
    for name, a in added.items():
        n = norm(name)
        if not _NEW_NAME.match(n):
            raise PlanError(f"added '{name}': use a name of 3 to 40 letters, like 'guest sofa'")
        if n in taken:
            raise PlanError(f"added '{name}': there is already a place or room called that")
        if not isinstance(a, dict):
            raise PlanError(f"added '{name}' must be an object")
        taken.add(n)
        places[n] = {"stand": "", "side": "up", "aliases": [], "added": True}
        moved[n] = {k: a.get(k) for k in ("from", "dir", "steps")}
    return apply_moves(out, moved, _new=True)


def apply_moves(data, moved, _new=False):
    """The plan with things moved on the dashboard: a copy of `data`, never changed in place.

    moved = {"stove": {"from": "kitchen_5", "dir": "right", "steps": 2}}
      steps 0: stand at `from`, the thing is on that side of you.
      steps n: a new walking spot n steps that way from `from` ("at_stove"); you stand
               there with the thing in front of you. The walk works both ways like any other."""
    if not moved:
        return data
    if not isinstance(moved, dict):
        raise PlanError("moved things must be an object")
    out = data if _new else json.loads(json.dumps(data))
    spots = set()
    for w in data.get("walks", []):
        if len(w) == 4:
            spots.update((w[0], w[3]))
    doors = {r.get("door") for r in data.get("rooms", {}).values() if r.get("door")}
    by_norm = {norm(k): k for k in out.get("places", {})}
    for name, m in moved.items():
        key = by_norm.get(norm(name))
        if key is None:
            raise PlanError(f"moved '{name}': not a place in the floor plan")
        if not isinstance(m, dict):
            raise PlanError(f"moved '{name}' must be an object")
        src, d, n = m.get("from"), m.get("dir"), m.get("steps", 0)
        if src not in spots or src in doors or str(src).startswith(MOVED_PREFIX):
            raise PlanError(f"moved '{name}': start from a walking spot inside a room")
        if d not in DIRS:
            raise PlanError(f"moved '{name}': direction must be one of {', '.join(DIRS)}")
        if isinstance(n, bool) or not isinstance(n, (int, float)) or not 0 <= n <= MAX_MOVE_STEPS:
            raise PlanError(f"moved '{name}': steps must be a number from 0 to {MAX_MOVE_STEPS}")
        place = {k: v for k, v in out["places"][key].items() if k not in ("facing", "back_to_it")}
        if n > 0:
            spot = moved_spot(key)
            out["walks"].append([src, d, round(float(n) * 2) / 2, spot])
            place.update(stand=spot, side=d)
        else:
            place.update(stand=src, side=d)
        out["places"][key] = place
    return out


CHANGE_KEYS = ("moved", "added", "paths", "steps", "door_walks")


def read_changes(path=None):
    """What the saved map changes in the plan: {"moved", "added", "paths", "steps"}."""
    path = path or layout_path()
    out = {k: None for k in CHANGE_KEYS}
    if not os.path.isfile(path):
        return out
    try:
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
        return {k: d.get(k) for k in CHANGE_KEYS}
    except (OSError, ValueError, AttributeError):
        return out


def read_moves(path=None):
    return read_changes(path)["moved"] or {}


def wrap(deg):
    return ((deg + 180) % 360) - 180


def turn_words(delta):
    """'turn right' / 'turn halfway to your left' / 'turn sharp right, between right and turning around' /
    'turn around' / None (straight on).

    Plain words, never degrees: "turn about 135 degrees to your right" was not
    understood (Sneha's test, 18 Dec). Every turn is snapped to the nearest
    eighth of a circle, which is all a person can turn by feel anyway."""
    d = wrap(delta)
    a = abs(d)
    side = "right" if d > 0 else "left"
    if a < 25:
        return None
    if a >= 160:
        return "turn around"
    if a < 65:
        return f"turn halfway to your {side}"
    if a <= 115:
        return "turn " + side
    return f"turn sharp {side}, between {side} and turning around"


def side_words(delta):
    """Where something on side `delta` (relative to the way you face) is."""
    d = wrap(delta)
    a = abs(d)
    side = "right" if d > 0 else "left"
    if a < 25:
        return "in front of you"
    if a >= 160:
        return "behind you"
    if a < 65:
        return f"ahead on your {side}"
    if a > 115:
        return f"behind you on your {side}"
    return f"on your {side}"


def steps_words(n):
    n = int(round(n))
    return "1 step" if n == 1 else f"{n} steps"


_NORM = re.compile(r"[^a-z0-9' ]+")


def norm(text):
    t = (text or "").lower().replace("’", "'")
    t = _NORM.sub(" ", t)
    t = re.sub(r"\s+", " ", t).strip(" '")
    t = re.sub(r"^(?:the|a|an|our)\s+", "", t)
    return t


def _apostrophe_free(t):
    return t.replace("'", "")


@dataclass
class Leg:
    dir: int                 # sketch direction of this straight walk
    steps: float
    to: str                  # spot reached
    passes: list = field(default_factory=list)   # [(after_steps, place name, side delta)]
    through: list = field(default_factory=list)  # spots walked through, in order (not `to`)


@dataclass
class Route:
    start: str
    goal: str
    start_facing: int
    legs: list

    @property
    def total_steps(self):
        return sum(l.steps for l in self.legs)

    @property
    def final_facing(self):
        return self.legs[-1].dir if self.legs else self.start_facing


@dataclass
class Match:
    kind: str                # "room" | "place" | "ambiguous"
    name: str                # canonical name, or the word that was ambiguous
    stand: str = ""
    side: object = None      # sketch direction of the thing (places), None for rooms
    room: str = ""           # room the spot is in
    options: tuple = ()      # for "ambiguous": the candidate names
    back_to_it: bool = False
    facing: object = None    # sketch direction you face when you START here (None: facing the thing)


class FloorPlan:
    def __init__(self, data, moved=None, added=None, paths=None, steps=None, door_walks=None):
        """data: home_plan.json. moved / added / paths / steps / door_walks: changes made on the dashboard."""
        self.base_data = data
        self.moved = dict(moved or {})
        self.added = dict(added or {})
        self.paths = list(paths or [])
        self.steps = dict(steps or {})
        self.door_walks = dict(door_walks or {})
        data = apply_moves(apply_added(apply_paths(apply_doors(data, self.door_walks), self.paths, self.steps),
                                       self.added), self.moved)
        self.data = data
        self.adj = {}                    # spot -> [(other spot, dir, steps)]
        for w in data.get("walks", []):
            if len(w) != 4:
                raise PlanError(f"walk {w!r} must be [from, direction, steps, to]")
            a, d, n, b = w
            if d not in DIRS:
                raise PlanError(f"walk {w!r}: direction must be one of {', '.join(DIRS)}")
            if not isinstance(n, (int, float)) or n <= 0 or n > 60:
                raise PlanError(f"walk {w!r}: steps must be a number between 1 and 60")
            deg = DIRS[d]
            self.adj.setdefault(a, []).append((b, deg, float(n)))
            self.adj.setdefault(b, []).append((a, (deg + 180) % 360, float(n)))
        if not self.adj:
            raise PlanError("the plan has no walks")
        self.pos = self._layout()
        self.rooms = {}
        for name, r in data.get("rooms", {}).items():
            self._check_spot(r.get("stand"), f"room {name}")
            if r.get("door"):
                self._check_spot(r["door"], f"room {name} door")
            self.rooms[norm(name)] = dict(r, name=name)
        self.places = {}
        for name, p in data.get("places", {}).items():
            self._check_spot(p.get("stand"), f"place {name}")
            if p.get("side") not in DIRS:
                raise PlanError(f"place {name}: side must be one of {', '.join(DIRS)}")
            if p.get("facing") is not None and p["facing"] not in DIRS:
                raise PlanError(f"place {name}: facing must be one of {', '.join(DIRS)}")
            self.places[norm(name)] = dict(p, name=name)
        self.ambiguous = {norm(k): [norm(o) for o in v] for k, v in data.get("ambiguous", {}).items()}
        for word, opts in self.ambiguous.items():
            for o in opts:
                if o not in self.rooms and o not in self.places:
                    raise PlanError(f"ambiguous '{word}': '{o}' is not a room or place")
        self.north_from_up = data.get("north_from_up_deg")
        self._names = self._name_table()
        self._room_of = self._assign_rooms()
        if len(self._component(next(iter(self.adj)))) != len(self.adj):
            raise PlanError("some spots cannot be reached from the others")
        if self.paths or self.door_walks:
            # a drawn path or a moved door must not join two rooms except through a door
            base = FloorPlan(self.base_data)
            for spot, room in base._room_of.items():
                if self._room_of.get(spot) != room:
                    raise PlanError("a path joins two rooms without going through a door: paths between rooms "
                                    "must start or end at a door, and a moved door needs a hall spot on one side "
                                    "and a spot in its room on the other")

    # ------------------------------------------------------------ loading
    @classmethod
    def load(cls, path=None, moved=None, added=None, paths=None, steps=None, door_walks=None):
        """The plan, with the things the guardian moved on the dashboard (home_layout.json)."""
        path = path or plan_path()
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        saved = read_changes()
        moved = saved["moved"] if moved is None else moved
        added = saved["added"] if added is None else added
        paths = saved["paths"] if paths is None else paths
        steps = saved["steps"] if steps is None else steps
        door_walks = saved["door_walks"] if door_walks is None else door_walks
        try:
            return cls(data, moved, added, paths, steps, door_walks)
        except PlanError as e:
            print(f"🏠 Moved or added things in the home map ignored ({e})")
            return cls(data)

    def _check_spot(self, spot, what):
        if spot not in self.adj:
            raise PlanError(f"{what}: spot '{spot}' is not in any walk")

    def _component(self, start):
        seen, todo = {start}, [start]
        while todo:
            for b, _, _ in self.adj[todo.pop()]:
                if b not in seen:
                    seen.add(b)
                    todo.append(b)
        return seen

    def _layout(self):
        """(x, y) of every spot in steps (x right, y up the sketch), from the walks."""
        import math
        first = next(iter(self.adj))
        pos, todo = {first: (0.0, 0.0)}, [first]
        while todo:
            a = todo.pop()
            ax, ay = pos[a]
            for b, deg, n in self.adj[a]:
                if b not in pos:
                    r = math.radians(deg)
                    pos[b] = (ax + n * math.sin(r), ay + n * math.cos(r))
                    todo.append(b)
        return pos

    def _assign_rooms(self):
        """Room of each spot: rooms with a door own what lies beyond their door."""
        owner = {}
        doors = {r["door"]: key for key, r in self.rooms.items() if r.get("door")}
        hall = next((k for k, r in self.rooms.items() if not r.get("door")), None)
        for key, r in self.rooms.items():
            if not r.get("door"):
                continue
            # flood from the room's stand without crossing its own door spot
            seen, todo = {r["stand"]}, [r["stand"]]
            while todo:
                a = todo.pop()
                for b, _, _ in self.adj[a]:
                    if b not in seen and b != r["door"]:
                        seen.add(b)
                        todo.append(b)
            for s in seen:
                owner[s] = key
        for s in self.adj:
            owner.setdefault(s, hall)
        for d, key in doors.items():
            owner[d] = hall           # standing in a doorway: still on the hall side
        return owner

    def door_room(self, spot):
        """Name of the room whose door this spot is, or None."""
        for r in self.rooms.values():
            if r.get("door") == spot:
                return r["name"]
        return None

    def door_facing(self, door, inward):
        """Sketch direction you face standing in a doorway, into the room or out of it."""
        room = next(k for k, r in self.rooms.items() if r.get("door") == door)
        for b, deg, _ in self.adj[door]:
            if (self._room_of.get(b) == room) == inward:
                return deg
        return self.adj[door][0][1]

    def room_of(self, spot):
        key = self._room_of.get(spot)
        return self.rooms[key]["name"] if key else None

    # ------------------------------------------------------------ names
    def _name_table(self):
        table = {}
        for key, r in self.rooms.items():
            for n in [key] + [norm(a) for a in r.get("aliases", [])]:
                table.setdefault(n, ("room", key))
        for key, p in self.places.items():
            for n in [key] + [norm(a) for a in p.get("aliases", [])]:
                table.setdefault(n, ("place", key))
        out = {}
        for n, v in table.items():
            out[n] = v
            out.setdefault(_apostrophe_free(n), v)
        return out

    def _match_key(self, kind, key):
        if kind == "room":
            r = self.rooms[key]
            return Match("room", r["name"], stand=r["stand"], room=r["name"])
        p = self.places[key]
        return Match("place", p["name"], stand=p["stand"], side=DIRS[p["side"]],
                     room=self.room_of(p["stand"]), back_to_it=bool(p.get("back_to_it")),
                     facing=DIRS[p["facing"]] if p.get("facing") else None)

    def find(self, text, exclude=()):
        """Room or place for spoken words, a Match(kind="ambiguous") or None.
        `exclude`: bare words that must stay with SENSE's other commands."""
        t = norm(text)
        if not t or t in exclude:
            return None
        for cand in (t, _apostrophe_free(t), re.sub(r"^my\s+", "", t) if t.startswith("my ") else None):
            if cand is None:
                continue
            if cand in self.ambiguous:
                opts = tuple(self._display(o) for o in self.ambiguous[cand])
                return Match("ambiguous", cand, options=opts)
            if cand in self._names:
                kind, key = self._names[cand]
                return self._match_key(kind, key)
        close = difflib.get_close_matches(_apostrophe_free(t), list(self._names), n=1, cutoff=0.85)
        if close and close[0] not in exclude:
            kind, key = self._names[close[0]]
            return self._match_key(kind, key)
        return None

    def find_loose(self, text):
        """For an answer we KNOW is a place: a close spelling of a whole name (0.75),
        else the one name that a single distinctive heard word belongs to."""
        t = _apostrophe_free(norm(text))
        if not t:
            return None
        close = difflib.get_close_matches(t, list(self._names), n=1, cutoff=0.75)
        if close:
            kind, key = self._names[close[0]]
            return self._match_key(kind, key)
        generic = {"door", "room", "my", "the", "table", "near", "at", "in", "of", "and", "sofa", "bed",
                   "cupboard", "washroom", "study", "parents", "hall", "main", "wood", "wooden"}
        hits = set()
        for w in t.split():
            if len(w) < 4 or w in generic:
                continue
            for name, target in self._names.items():
                words = name.split()
                if any(difflib.SequenceMatcher(None, w, x).ratio() >= 0.8 for x in words if x not in generic):
                    hits.add(target)
        if len(hits) == 1:
            kind, key = hits.pop()
            return self._match_key(kind, key)
        return None

    def _display(self, key):
        return (self.rooms.get(key) or self.places.get(key))["name"]

    def pick(self, options, answer):
        """Which of `options` an answer like 'mine' / 'my parents' one' / 'the first' means."""
        a = norm(answer)
        if not a:
            return None
        lower = [norm(o) for o in options]
        for o, lo in zip(options, lower):
            if a == lo or _apostrophe_free(a) == _apostrophe_free(lo):
                return o
        parents = re.search(r"\b(?:parent|parents|mummy|papa|mom|mum|mother|dad|father)\b", a)
        mine = re.search(r"\b(?:my|mine|me|myself|sneha|snehas|sneha's)\b", a) and not parents
        for o, lo in zip(options, lower):
            if parents and lo.startswith("parent"):
                return o
            if mine and (lo.startswith("my ") or lo == "my room"):
                return o
        if re.search(r"\b(?:first|one|1)\b", a) and not re.search(r"\bsecond\b", a):
            return options[0]
        if re.search(r"\b(?:second|two|2|other)\b", a) and len(options) > 1:
            return options[1]
        close = difflib.get_close_matches(a, lower, n=1, cutoff=0.75)
        return options[lower.index(close[0])] if close else None

    def names(self):
        return sorted(set(self._names))

    # ------------------------------------------------------------ routes
    def route(self, start, goal, start_facing=0):
        """Shortest route in steps, with a small cost for each turn, as straight legs."""
        if start not in self.adj or goal not in self.adj:
            raise PlanError(f"unknown spot: {start if start not in self.adj else goal}")
        TURN_COST = 1.5            # a turn is harder than a step when you can't see
        best = {(start, start_facing): 0.0}
        prev = {}
        heap = [(0.0, start, start_facing)]
        end = None
        while heap:
            cost, a, facing = heapq.heappop(heap)
            if cost > best.get((a, facing), 1e9):
                continue
            if a == goal:
                end = (a, facing)
                break
            for b, deg, n in self.adj[a]:
                c = cost + n + TURN_COST * abs(wrap(deg - facing)) / 90.0     # a half turn costs half
                key = (b, deg)
                if c < best.get(key, 1e9) - 1e-9:
                    best[key] = c
                    prev[key] = (a, facing, deg, n)
                    heapq.heappush(heap, (c, b, deg))
        if end is None:
            raise PlanError(f"no way from {start} to {goal}")
        hops = []
        key = end
        while key in prev:
            a, facing, deg, n = prev[key]
            hops.append((a, deg, n, key[0]))
            key = (a, facing)
        hops.reverse()
        legs = []
        for a, deg, n, b in hops:
            if legs and legs[-1].dir == deg:
                legs[-1].passes.extend(self._passing(a, deg, legs[-1].steps))
                legs[-1].through.append(a)
                legs[-1].steps += n
                legs[-1].to = b
            else:
                legs.append(Leg(deg, n, b))
        return Route(start, goal, start_facing, legs)

    def _passing(self, spot, deg, after):
        """Places beside a spot you walk THROUGH (left or right of you there)."""
        out = []
        for p in self.places.values():
            if p["stand"] == spot and not p.get("back_to_it"):
                d = wrap(DIRS[p["side"]] - deg)
                if 60 <= abs(d) <= 120:
                    out.append((after, p["name"], d))
        return out[:1]


def describe_all(plan):
    lines = []
    keys = sorted(plan.rooms)
    for a in keys:
        for b in keys:
            if a == b:
                continue
            ra, rb = plan.rooms[a], plan.rooms[b]
            start = ra.get("door") or ra["stand"]
            r = plan.route(start, rb["stand"])
            legs = ", ".join(f"{DIR_NAMES[l.dir]} {l.steps:g}" for l in r.legs)
            lines.append(f"{ra['name']:>14} -> {rb['name']:<14} {r.total_steps:>4g} steps: {legs}")
    return lines


def _main(argv=None):
    import sys
    args = sys.argv[1:] if argv is None else argv
    if args[:1] != ["check"]:
        print("usage: python -m mapping.floorplan check [plan.json]")
        return 2
    try:
        plan = FloorPlan.load(args[1] if len(args) > 1 else None)
    except (OSError, ValueError) as e:
        print(f"Plan problem: {e}")
        return 1
    print(f"OK: {len(plan.adj)} spots, {len(plan.rooms)} rooms, {len(plan.places)} places.")
    for line in describe_all(plan):
        print(line)
    return 0


if __name__ == "__main__":
    raise SystemExit(_main())
