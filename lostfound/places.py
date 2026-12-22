"""
places.py - from "in my room, on the bed" to the floor-plan place to walk to.

    goal_for(plan, "my room", surface="bed")            -> Match(place "my bed")
    goal_for(plan, "kitchen", landmark="refrigerator")  -> Match(place "kitchen fridge")
    goal_for(plan, "hall", surface="table")             -> Match(room "hall")  (three tables: no guess)
    goal_for(plan, "garage")                            -> None (not on the plan)

A place is chosen only when exactly one place in THAT room fits the furniture
the item was seen on, or the landmark next to it. Otherwise the walk goes to
the room, and the camera does the rest. Doors and the mandir (a spot by the
kitchen door) are never goals for a lost item.
"""

import re

# Detector surface / landmark word -> words that name it on the plan, best first.
SURFACE_WORDS = {
    "bed": ("bed",),
    "couch": ("sofa",),
    "sofa": ("sofa",),
    "table": ("study table", "desk", "slab", "counter", "table"),
    "desk": ("study table", "desk", "table"),
    "dining table": ("table",),
}
LANDMARK_WORDS = {
    "refrigerator": ("fridge",),
    "fridge": ("fridge",),
    "sink": ("sink",),
    "tv": ("tv cabinet", "tv unit"),
    "oven": ("stove", "slab"),
    "microwave": ("slab", "counter"),
    "toaster": ("slab", "counter"),
    "toilet": ("washroom",),
    "laptop": ("study table", "computer table", "desk"),
    "keyboard": ("study table", "computer table", "desk"),
    "mouse": ("study table", "computer table", "desk"),
    "bed": ("bed",),
    "couch": ("sofa",),
    "dining table": ("table",),
}
NEVER = re.compile(r"\b(?:door|gate|mandir|temple|pillar|balcony)\b")


def _room_match(plan, room_name):
    m = plan.find(room_name) if room_name else None
    if m is None:
        return None
    if m.kind == "ambiguous":
        rooms = [o for o in m.options if plan.find(o) is not None and plan.find(o).kind == "room"]
        return plan.find(rooms[0]) if len(rooms) == 1 else None
    if m.kind != "room":
        return None
    return m


def _places_in(plan, room):
    out = []
    for p in plan.places.values():
        if plan.room_of(p["stand"]) != room or NEVER.search(p["name"]):
            continue
        out.append(p)
    return out


def _fits(place, word):
    names = [place["name"]] + list(place.get("aliases", []))
    rx = re.compile(r"\b" + re.escape(word) + r"\b")
    return any(rx.search(n.lower()) for n in names)


def _pick(plan, room, words):
    if not words:
        return None
    cands = _places_in(plan, room)
    for w in words:
        hits = [p for p in cands if _fits(p, w)]
        if len(hits) == 1:
            return plan.find(hits[0]["name"])
        if len(hits) > 1:
            return None          # two tables in this room: walk to the room, never guess
    return None


def goal_for(plan, room_name, surface=None, landmark=None):
    """Match to walk to (a place in the room, or the room), or None if the room is
    not on the plan. `landmark`: detector category of the thing next to it."""
    room = _room_match(plan, room_name)
    if room is None:
        return None
    for words in (SURFACE_WORDS.get((surface or "").lower()), LANDMARK_WORDS.get((landmark or "").lower())):
        m = _pick(plan, room.name, words)
        if m is not None and m.kind == "place":
            return m
    return room
