"""
guide.py - LostFound: "take me to my phone" walks you to where SENSE last saw it.

    lf = LostFound(home_map)
    lf.handle(text, now, heading, lookup, known_names) -> sentence, or None (not ours)
    lf.offer(sighting, cur_room, now)                   -> " Say take me there, ..." or ""
    lf.poll(now)                                        -> item name to look for with the
                                                           camera once you have arrived, or None

`lookup(words)` is SENSE's own memory (sense_master.py): it returns a Sighting,
VISIBLE when the item is in front of the camera right now, or None when SENSE
has no record of it. LostFound never reads the camera or the database itself,
so it is tested without either.

When does it guide? Only when the last sighting was tagged with a room on the
floor plan AROUND THE TIME of that sighting (a room tag older than the
sighting is not trusted: the item may have been seen later somewhere SENSE
didn't know), and that room is not the one you are in. In the same room the
camera's "find my phone" guidance is better, and that is what runs.
"""

import time
from dataclasses import dataclass

import answers

from . import phrases as P
from .places import goal_for

VISIBLE = "visible"

OFFER_S = 180.0          # "take me there" refers to the item offered this recently
YES_S = 45.0             # a bare "yes" only right after the offer
ROOM_FRESH_S = 60.0      # a room tag counts if made within this of the last sighting
ANCHOR_FRESH_S = 30.0    # the same rule as whereabouts/ (stale_gap_s)
OLD_S = 12 * 3600.0      # "that was a while ago" after this


@dataclass
class Sighting:
    name: str                    # memory name: "my phone", "white cup"
    spoken: str                  # "your phone", "the white cup"
    seen_at: float
    status: str = None           # VISIBLE / MOVED / GONE / OUT_OF_VIEW
    room: str = None             # room name, only when tagged around this sighting
    place_words: str = None      # "on the table, to the left of the laptop" (fresh anchor only)
    surface: str = None          # "table" / "bed" / ...
    landmark_category: str = None
    has_direction: bool = False  # seen in this run with a direction ("turn 60 degrees left")


def room_for(rec_last_seen, room_info):
    """The room name if the room tag belongs to the last sighting, else None."""
    if not room_info or rec_last_seen is None or room_info.get("seen_at") is None:
        return None
    if room_info["seen_at"] < rec_last_seen - ROOM_FRESH_S:
        return None
    return room_info.get("room_name")


def make_sighting(rec, spoken, room_info=None, anchor=None, place_words=None, has_direction=False):
    """Build a Sighting from a memory_db record, an object_rooms row and an item_anchors row."""
    last = rec.get("last_seen")
    fresh_anchor = bool(anchor and anchor.get("seen_at") is not None and last is not None
                        and anchor["seen_at"] >= last - ANCHOR_FRESH_S)
    return Sighting(
        name=rec["name"], spoken=spoken, seen_at=last, status=rec.get("status"),
        room=room_for(last, room_info),
        place_words=place_words if fresh_anchor else None,
        surface=anchor.get("surface") if fresh_anchor else None,
        landmark_category=anchor.get("landmark_category") if fresh_anchor else None,
        has_direction=has_direction)


PLURALS = {"keys", "glasses", "spectacles", "shoes", "slippers", "earphones", "headphones", "scissors",
           "socks", "clothes", "medicines", "tablets", "pills", "books", "papers", "documents"}


def was(spoken):
    """'your keys' -> 'were', 'your phone' -> 'was'."""
    last = (spoken or "").split()[-1:] or [""]
    return "were" if last[0] in PLURALS else "was"


def _cap(s):
    return s[:1].upper() + s[1:]


def _the(name):
    n = name.lower()
    if n.startswith("my "):
        return "your " + n[3:]
    if n.startswith("parents'"):
        return "your " + n
    return "the " + n


class LostFound:
    def __init__(self, home_map, clock=time.time):
        self.home = home_map
        self.clock = clock
        self.offered = None          # (Sighting, time)
        self.active = None           # {"item", "goal", "room"} while walking to it
        self._errors = set()

    # ------------------------------------------------------------ helpers
    @property
    def plan(self):
        return getattr(self.home, "plan", None)

    @property
    def nav(self):
        return getattr(self.home, "nav", None)

    def _err(self, where, e):
        if where not in self._errors:
            self._errors.add(where)
            print(f"🧭 Lost-item guide {where} error (ignored): {e!r}")

    def goal(self, s):
        """Floor-plan Match to walk to for this sighting, or None."""
        if self.plan is None or not s or not s.room:
            return None
        return goal_for(self.plan, s.room, s.surface, s.landmark_category)

    def _same_room(self, s, cur_room):
        if not cur_room or not s.room:
            return False
        if cur_room.lower() == s.room.lower():
            return True
        a, b = self.plan.find(cur_room), self.plan.find(s.room)
        return bool(a and b and a.kind == b.kind == "room" and a.name == b.name)

    def can_guide(self, s, cur_room):
        """True when a floor-plan walk would help: another room (or one SENSE can't tell),
        or this room with no direction from the camera but a known place in it."""
        if self.nav is None or s is None:
            return False
        g = self.goal(s)
        if g is None:
            return False
        if self._same_room(s, cur_room):
            return g.kind == "place" and not s.has_direction
        return True

    def where_words(self, s, g):
        """'in the kitchen, on the table, 2 hours ago'"""
        m = self.plan.find(s.room) if self.plan is not None else None
        room = answers.spoken_room(m.name if m is not None and m.kind == "room" else s.room)   # "rasoi" -> the kitchen
        parts = [f"in {room}"]
        if s.place_words:
            parts.append(s.place_words)
        parts.append(answers.format_time_ago(max(0.0, self.clock() - s.seen_at)) if s.seen_at else "earlier")
        return ", ".join(parts)

    def _honesty(self, s, now):
        st = (s.status or "").upper()
        it = "They" if was(s.spoken) == "were" else "It"
        if st in ("GONE", "MISSING"):
            return f" {it} disappeared while I was watching, so {it.lower()} may have been moved."
        if s.seen_at is not None and now - s.seen_at > OLD_S:
            return f" That was a while ago, so {it.lower()} may have moved."
        return ""

    def elsewhere(self, s, cur_room):
        """True when SENSE KNOWS you are in another room than the item (both rooms known)."""
        return bool(s and s.room and cur_room and not self._same_room(s, cur_room) and self.can_guide(s, cur_room))

    def walk_to(self, s, now=None, heading=0.0, cur_room=None):
        """Start the walk for a Sighting ("find my phone" when it is in another room)."""
        now = self.clock() if now is None else now
        try:
            if self.nav is None or self.nav.busy or not self.can_guide(s, cur_room):
                return None
            return self._start(s, now, heading, cur_room)
        except Exception as e:   # noqa: BLE001
            self._err("walk_to", e)
            return None

    # ------------------------------------------------------------ "where did I leave it?"
    def offer(self, s, cur_room, now=None):
        """A short offer to add to the 'where is ...' answer, or ''."""
        now = self.clock() if now is None else now
        try:
            if not self.can_guide(s, cur_room):
                return ""
            if self.nav is not None and self.nav.busy:
                return ""
            self.offered = (s, now)
            return " Say take me there, and I'll walk you to it."
        except Exception as e:   # noqa: BLE001
            self._err("offer", e)
            return ""

    # ------------------------------------------------------------ "take me to it"
    def handle(self, text, now=None, heading=0.0, lookup=None, known_names=(), cur_room=None):
        now = self.clock() if now is None else now
        try:
            return self._handle(text, now, heading, lookup, known_names, cur_room)
        except Exception as e:   # noqa: BLE001  never let this stop SENSE
            self._err("handle", e)
            return None

    def _handle(self, text, now, heading, lookup, known_names, cur_room):
        if self.nav is None or self.plan is None:
            return None
        if self.nav.busy:
            return None                       # the directions running get every word first
        cmd = P.parse(text)
        if cmd is None:
            return None
        kind, words = cmd
        if kind in (P.THERE, P.YES):
            if not self.offered:
                return None
            s, at = self.offered
            if now - at > (YES_S if kind == P.YES else OFFER_S):
                self.offered = None
                return None
            fresh = lookup(s.name) if lookup else s
            if fresh == VISIBLE:
                self.offered = None
                return None                   # it is in front of the camera now: find mode
            s = fresh or s
            return self._start(s, now, heading, cur_room)
        # GO <item>: floor-plan rooms and places were answered by mapping/ already
        exclude = {n.lower() for n in known_names}
        hit = self.plan.find(words, exclude=exclude | {"phone", "remote", "cup", "bottle", "book", "laptop",
                                                        "mouse", "bag", "keys", "wallet", "pen"})
        if hit is not None and words.lower() not in exclude:
            return None
        if lookup is None:
            return None
        s = lookup(words)
        if s is None or s == VISIBLE:
            return None                       # no record / in view: SENSE's own answers
        if not self.can_guide(s, cur_room):
            return None
        return self._start(s, now, heading, cur_room)

    def _start(self, s, now, heading, cur_room):
        g = self.goal(s)
        if g is None:
            return None
        self.offered = None
        lead = f"{_cap(s.spoken)} {was(s.spoken)} {self.where_words(s, g)}.{self._honesty(s, now)}"
        if g.kind == "place":
            lead += f" I'll take you to {_the(g.name)}."
        else:
            lead += " I'll take you there."
        reply = self.nav.go(g, None, heading, now, current_room=cur_room)
        self.active = {"item": s.name, "goal": g.name, "room": g.room or s.room, "spoken": s.spoken}
        print(f"🧭 Lost item: {s.name} -> {g.kind} {g.name} (room {s.room})")
        return lead + " " + reply

    # ------------------------------------------------------------ hand over to the camera
    def poll(self, now=None):
        """Once per frame. The item to look for with the camera when the walk has
        arrived (SENSE then starts "find my <item>"), else None."""
        if not self.active:
            return None
        now = self.clock() if now is None else now
        try:
            nav = self.nav
            if nav is None:
                self.active = None
                return None
            if nav.busy:
                goal = getattr(nav, "goal", None)
                if goal is not None and goal.name != self.active["goal"]:
                    self.active = None        # the user asked for somewhere else
                return None
            act, self.active = self.active, None
            if getattr(nav, "arrived", None) != act["goal"]:
                return None                   # stopped, or another walk
            room = act.get("room")
            if room and getattr(self.home, "rooms", None) is not None:
                # you are in that room now: sightings from here on are tagged with it
                self.home.rooms.register(room, getattr(self.home, "session_id", None), now)
            return act["item"]
        except Exception as e:   # noqa: BLE001
            self._err("poll", e)
            self.active = None
            return None

    def forget(self, name):
        n = (name or "").lower()
        if self.offered and self.offered[0].name.lower() == n:
            self.offered = None
        if self.active and self.active["item"].lower() == n:
            self.active = None
