"""
interactive/scene.py - "What do you see?" / "Describe the room", as a SCENE:
hazards first, things grouped and counted, and where they are relative to each
other ("a laptop and two cups on the table, a bottle left of the laptop").

Switched on with SENSE_SCENE=on (off by default: "what do you see" then keeps
the old answer from sense_master.py). Built only from the last YOLO frame
(snapshot.py) and the door/stairs model, like every other interactive answer,
so it works while you walk (the old answer needs a still camera).

Order of the answer (a listener acts on the first words):
  1. Hazards you could walk into: in front of you (within 20 degrees) and
     within about 2 m, or stairs anywhere ahead. Nearest first.
  2. People: face-verified names first, then "two people".
  3. Furniture with what is on it: "a table in front of you, with a laptop
     and two cups on it".
  4. Everything else, grouped by kind and counted, with one relation each
     ("a bottle left of the laptop", "a phone next to the book").

Two levels:
  concise   (default) hazards + at most 3 more groups, no colours, no distances
            except for hazards. About 3 seconds of speech.
  detailed  "describe in detail" / "tell me everything": every group (up to
            SCENE_MAX_GROUPS), distances, the colour of small things, doors.

Relations are geometric, from the boxes only, and said from YOUR point of view
(the camera's): "left of the laptop" means further to your left.
  on        the object's bottom edge lies inside the top part of a support
            box (table, bed, couch, chair, bench), and its centre is above it
  left of / right of   same height band, the gap between the boxes is less
            than one object width
  next to   overlapping or touching boxes that are not "on"
"""
import re
from collections import OrderedDict

from . import config as C
from . import text as T
from .colour import read_colour

SUPPORTS = {"table", "bed", "couch", "chair", "bench"}
WALK_INTO = {"chair", "table", "couch", "bed", "bench", "bicycle", "suitcase", "plant", "dog", "cat",
             "person", "tv", "gas stove"}
AHEAD_DEG = 20.0
HAZARD_M = 2.0

DETAIL_WORDS = re.compile(r"\bin detail\b|\bmore detail|\bdetailed\b|\beverything\b|\ball (the )?things\b|"
                          r"\bfull description\b|\bdescribe everything\b|\bin full\b")
BRIEF_WORDS = re.compile(r"\bbriefly\b|\bquick(ly)?\b|\bshort(ly)?\b|\bin short\b|\bsummar")
SCENE_WORDS = re.compile(r"\bwhat do you see\b|\bwhat can you see\b|\bdescribe (the |my )?(room|scene|surroundings|"
                         r"place|area|view|everything|what you see|what is around)\b|\bwhat is around (me|us)\b|"
                         r"\bwhat'?s around (me|us)\b|\bdescribe (it )?(all|everything)\b|\bdescribe the scene\b|"
                         r"\blook around\b|\bwhere am i looking\b|\bwhat is in the room\b|\bdescribe in detail\b")


def wants(text, existing_intent=None):
    """'concise' / 'detailed' when this question asks for a scene description, else None."""
    t = T.normalise(text)
    # the words only, never the OVERVIEW intent alone: it also matches "this room is
    # the kitchen" (mapping/), which must keep going to the room code
    if not SCENE_WORDS.search(t):
        return None
    if DETAIL_WORDS.search(t):
        return "detailed"
    if BRIEF_WORDS.search(t):
        return "concise"
    return C.SCENE_DETAIL if C.SCENE_DETAIL in ("concise", "detailed") else "concise"


# ------------------------------------------------------------------ geometry
def _w(b):
    return b[2] - b[0]


def _h(b):
    return b[3] - b[1]


def _cx(b):
    return (b[0] + b[2]) / 2.0


def is_on(obj, sup):
    """obj's box rests on sup's box (both image boxes, x1 y1 x2 y2)."""
    if obj is sup or _h(sup) <= 0:
        return False
    ox1, oy1, ox2, oy2 = obj
    sx1, sy1, sx2, sy2 = sup
    if not (sx1 <= _cx(obj) <= sx2):
        return False
    # the object's base sits in the upper 65% of the support (a table top seen
    # from standing height is the upper part of its box), its centre higher still
    top_band = sy1 + 0.65 * _h(sup)
    base_ok = sy1 - 0.15 * _h(obj) <= oy2 <= top_band
    return base_ok and (oy1 + oy2) / 2.0 < top_band and _w(obj) < 0.9 * _w(sup)


def side_relation(obj, ref):
    """'left of' / 'right of' / 'next to' / None, from the boxes."""
    ox1, oy1, ox2, oy2 = obj
    rx1, ry1, rx2, ry2 = ref
    # same height band: the vertical ranges overlap by at least a third of the smaller
    v_overlap = min(oy2, ry2) - max(oy1, ry1)
    if v_overlap < 0.33 * min(_h(obj), _h(ref)):
        return None
    size = max(_w(obj), _w(ref))
    if ox2 <= rx1:
        return "left of" if rx1 - ox2 <= size else None
    if ox1 >= rx2:
        return "right of" if ox1 - rx2 <= size else None
    return "next to"


# ------------------------------------------------------------------ words
def _name(i):
    if i.cls == "person":
        return i.person or "a person"
    if i.label.lower().startswith("my "):
        return "your " + i.label.lower()[3:]
    return f"{T.article(i.cls)} {i.cls}"


def _the(i):
    if i.label.lower().startswith("my "):
        return "your " + i.label.lower()[3:]
    return "the " + i.cls


def _group_name(cls, n):
    if n == 1:
        return f"{T.article(cls)} {cls}"
    return f"{T.number_word(n)} {T.plural(cls, n)}"


def _where(items):
    """'on your left' for one side; 'on your left and in front of you' for two;
    'around you' only when they are everywhere."""
    order = ["on your left", "in front of you", "on your right", "behind you"]
    sides = sorted({i.direction for i in items}, key=order.index)
    if len(sides) == 1:
        return sides[0]
    if len(sides) == 2:
        return f"{sides[0]} and {sides[1]}"
    return "around you"


def _area(i):
    return _w(i.box) * _h(i.box)


def _dist(i):
    return i.dist_phrase if i.dist_phrase and i.dist_phrase != "distance unclear" else None


def _colour(i, snap, hooks):
    if i.cls == "person" or hooks is None or getattr(hooks, "colour_name", None) is None:
        return None
    r = read_colour(i.crop, hooks.colour_name, i.box, snap.frame_w, snap.frame_h,
                    snap.scene_brightness(), snap.colour_cast())
    return r.name if r.status == "clear" else None


# ------------------------------------------------------------------ the answer
def hazards(items, doors=(), stairs=None):
    """[(sort key, words)] for things you could walk into right now."""
    out = []
    for i in items:
        if i.cls not in WALK_INTO or abs(i.angle) > AHEAD_DEG:
            continue
        if i.dist_m is None or i.dist_m > HAZARD_M:
            continue
        d = _dist(i)
        out.append((i.dist_m, f"{_name(i)} {i.direction}" + (f", {d}" if d else "")))
    if stairs is not None and abs(stairs) <= 35:
        out.append((0.0, "stairs ahead"))            # always first: a fall is the worst outcome
    out.sort(key=lambda kv: kv[0])
    return out


def hazard_sentence(snap, now, doors=(), stairs=None):
    """'Careful: a chair in front of you, about 3 to 5 feet away.' or ''."""
    if snap.age(now) > C.FRESH_S:
        return ""
    hz = hazards(snap.items, doors, stairs)
    return ("Careful: " + T.join_and([w for _, w in hz[:2]]) + ".") if hz else ""


def build(snap, now, hooks=None, detail="concise", doors=(), stairs=None, with_hazards=True):
    """The scene sentence(s) from a snapshot. doors: [(angle, words or None)];
    stairs: angle of visible stairs or None. with_hazards=False leaves the
    'Careful: ...' sentence out (it was already said)."""
    items = list(snap.items) if snap.age(now) <= C.FRESH_S else None
    if items is None:
        return "I haven't had a clear look in the last second. Hold the camera still and ask again."
    detailed = detail == "detailed"
    hz = hazards(items, doors, stairs)
    hazard_items = set()
    for i in items:
        if i.cls in WALK_INTO and abs(i.angle) <= AHEAD_DEG and i.dist_m is not None and i.dist_m <= HAZARD_M:
            hazard_items.add(id(i))
    parts = []
    # people
    people = [i for i in items if i.cls == "person" and id(i) not in hazard_items]
    named = [i for i in people if i.person]
    for i in sorted(named, key=lambda i: i.angle):
        d = _dist(i) if detailed else None
        parts.append(f"{i.person} {i.direction}" + (f", {d}" if d else ""))
    unnamed = [i for i in people if not i.person]
    if unnamed:
        parts.append(f"{_group_name('person', len(unnamed))} {_where(unnamed)}")
    # supports and what is on them
    things = [i for i in items if i.cls != "person"]
    supports = [i for i in things if i.cls in SUPPORTS]
    small = [i for i in things if i.cls not in SUPPORTS]
    on = {}                                   # id(small) -> support item
    for s in small:
        cands = [sup for sup in supports if is_on(s.box, sup.box)]
        if cands:
            on[id(s)] = min(cands, key=lambda sup: _w(sup.box) * _h(sup.box))
    groups = OrderedDict()
    for sup in sorted(supports, key=lambda i: (i.dist_m is None, i.dist_m or 0, abs(i.angle))):
        if id(sup) in hazard_items and not any(on.get(id(s)) is sup for s in small):
            continue                          # already said as a hazard, nothing on it
        held = [s for s in small if on.get(id(s)) is sup]
        counts = OrderedDict()
        for s in held:
            counts.setdefault(s.cls, []).append(s)
        on_words = T.join_and([_group_name(c, len(v)) for c, v in counts.items()][:C.MAX_LIST])
        head = _name(sup) if id(sup) not in hazard_items else _the(sup)
        bits = [head] + ([] if id(sup) in hazard_items else [sup.direction])
        if detailed and _dist(sup) and id(sup) not in hazard_items:
            bits[-1] += f", {_dist(sup)}"
        phrase = " ".join(bits)
        if on_words:
            phrase += f", with {on_words} on it"
        groups[("support", id(sup))] = phrase
    # loose things, grouped by kind, each group with one relation
    loose = OrderedDict()
    for s in sorted(small, key=lambda i: (i.dist_m is None, i.dist_m or 0, abs(i.angle))):
        if id(s) in on or id(s) in hazard_items:
            continue
        key = s.label.lower() if s.label.lower().startswith("my ") else s.cls
        loose.setdefault(key, []).append(s)
    for key, group in loose.items():
        first = group[0]
        name = _name(first) if len(group) == 1 else _group_name(first.cls, len(group))
        rel = None
        if len(group) == 1:
            # the reference is something BIGGER (a laptop for a phone, never a phone
            # for a laptop), so two things are never described by each other
            for ref in sorted([i for i in things if i is not first and _area(i) > 1.5 * _area(first)],
                              key=lambda r: abs(_cx(r.box) - _cx(first.box))):
                w = side_relation(first.box, ref.box)
                if w:
                    rel = f"{w} {_the(ref)}"
                    break
        where = rel or _where(group)
        extra = []
        if detailed and len(group) == 1:
            c = _colour(first, snap, hooks)
            if c:
                name = name.replace(first.cls, f"{c} {first.cls}", 1) if not name.startswith("your ") else name
            if _dist(first):
                extra.append(_dist(first))
        groups[("loose", key)] = f"{name} {where}" + (f", {extra[0]}" if extra else "")
    parts += list(groups.values())
    # doors (stairs are always a hazard line)
    if detailed:
        for a, words in doors:
            parts.append("a door" + (f", {words}" if words else ""))
    limit = C.SCENE_MAX_GROUPS if detailed else C.SCENE_CONCISE_GROUPS
    more = len(parts) - limit
    parts = parts[:limit]
    out = []
    if hz and with_hazards:
        out.append("Careful: " + T.join_and([w for _, w in hz[:2]]) + ".")
    if parts:
        lead = "I can also see " if hz else "I can see "
        tail = f", and {more} more {'thing' if more == 1 else 'things'}" if more > 0 else ""
        out.append(lead + _join_scene(parts) + tail + ".")
    if not out:
        return "" if hz else "I don't see anything I recognise right now."
    return " ".join(out)


def _join_scene(parts):
    """Groups with commas inside them are separated by semicolons, so the
    listener hears where one thing ends: 'a table ahead, with a cup on it; and a chair'."""
    if any("," in p for p in parts) and len(parts) > 1:
        return "; ".join(parts[:-1]) + "; and " + parts[-1]
    return T.join_and(parts)
