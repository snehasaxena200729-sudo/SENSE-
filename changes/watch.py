"""
watch.py - ChangeWatch, the only class sense_master.py talks to.

    on_anchor(name, category, old, new, item_box, frame, frame_w, now, zone)
        called by whereabouts/ each time it confirms a new place for an item
        (old = the place stored before, new = what was just voted).
    on_room(name, category, prev_room, cur_room, now, zone)
        called just before SENSE writes which room an item is in.

Either returns the sentence it said (or None). A change is logged to the
events table as a MOVED event, so "what changed?", "where was my phone
before?" and the dashboard pick it up with no extra code:

    zone   = the new place  ("on the bed", "in your room")
    detail = "from " + the old place ("from on the table", "from in the kitchen")

Like whereabouts/, an error here is printed once and SENSE carries on.
"""

import functools
import re
import time

import answers
from whereabouts import WhereaboutsConfig
from whereabouts import phrasing as wphrasing

from . import rules
from .config import ChangeConfig
from .timewords import since_words

# Things you can walk into: a moved one gets "Careful," in front.
TRIP_CATEGORIES = {"chair", "table", "couch", "bench", "suitcase", "bicycle", "plant", "bed"}


def _unnumbered(name):
    """identity.py numbers a second look-alike ("chair 2"); the number is never spoken."""
    return re.sub(r"\s+\d+$", "", name)


def _earlier(when):
    """'since this morning' -> 'this morning'; 'in the last 20 minutes' -> '20 minutes ago'."""
    if when.startswith("since "):
        return when[6:]
    m = re.match(r"in the last (.+)$", when)
    return f"{m.group(1)} ago" if m else when


def _safe(fn):
    @functools.wraps(fn)
    def inner(self, *a, **kw):
        try:
            return fn(self, *a, **kw)
        except Exception as e:          # never let this feature break SENSE
            if fn.__name__ not in self._errors:
                self._errors.add(fn.__name__)
                print(f"🔄 Change awareness {fn.__name__} error (ignored): {e!r}")
            return None
    return inner


class ChangeWatch:
    def __init__(self, session_id, log_event=None, announce=None, spoken_name=None,
                 is_personal=None, anchor_of=None, looks_like=None, cfg=None, wcfg=None,
                 clock=time.time):
        self.session_id = session_id
        self.cfg = cfg or ChangeConfig()
        self.wcfg = wcfg or WhereaboutsConfig()
        self.log_event = log_event or (lambda *a, **kw: None)
        # announce(name, text, careful): careful=True for things you can walk
        # into (a moved chair), which SENSE says even in quiet mode
        self.announce = announce or (lambda name, text, careful=False: None)
        self.spoken_name = spoken_name or wphrasing.thing_name
        self.is_personal = is_personal or (lambda name: name.lower().startswith("my "))
        # After a restart your taught phone is only "a phone that looks like
        # yours" (personal/), with no place of its own yet. These two let the
        # watch compare it with YOUR phone's place from before.
        self.anchor_of = anchor_of or (lambda name: None)          # name -> stored place
        self.looks_like = looks_like or (lambda tid: set())        # track id -> {"my phone"}
        self.clock = clock
        self._said = {}          # name -> time of the last change said
        self._baseline = {}      # name -> (place from before this look, when it was taken)
        self._room_base = {}     # name -> its room from before (mapping/), until the room is steady
        self._room_now = None    # (room id you are in, since when)
        self._errors = set()
        self.changes = []        # every change this run (for tests and the terminal)

    # ------------------------------------------------------------------
    @_safe
    def on_anchor(self, name, category, old, new, item_box, frame, frame_w, now=None, zone=None, tid=None):
        now = self.clock() if now is None else now
        name = name.lower()
        yours = None
        if name not in self._baseline and not self._usable(old, now):
            yours = self._yours_for(name, tid, frame, now)
            if yours is not None:
                old = yours[1]
        # Compare with the place from BEFORE (the baseline), not with the last
        # save: the first look after a restart often sees too little (the bed
        # not detected yet), and whereabouts saves that "no anchor" at once.
        base = self._baseline.get(name)
        if base is not None and now - base[1] > self.cfg.baseline_hold_s:
            self._baseline.pop(name)
            base = None
        if base is None:
            if not old or not rules.unwatched(old.get("seen_at"), old.get("session_id"),
                                              self.session_id, now, self.cfg):
                return None
            base = self._baseline[name] = (old, now, yours[0] if yours else None)
        old, yours_name = base[0], base[2]
        if yours_name and yours_name in frame:
            self._baseline.pop(name, None)        # your own one is in view too: this is another one
            return None
        if old.get("room_id") and new.get("room_id") and old["room_id"] != new["room_id"]:
            return None          # another room: on_room decides (often a different chair)
        if rules.ambiguous(name, category, frame, self.is_personal(name) or bool(yours_name)):
            return None
        # the old left/right was seen from where you stood back then: say "next to"
        old_place = wphrasing.relation_text(dict(old, relation="next to") if old.get("landmark") else old)
        new_place = wphrasing.relation_text(new)
        surface = rules.surface_change(old, new)
        if surface:
            new_place = new_place or f"on the {surface[1]}"
        elif rules.left_landmark(old, item_box, frame, frame_w, self.wcfg):
            # only the landmark part of the old place (the surface may be the same)
            old_place = wphrasing.relation_text({"landmark": old["landmark"], "relation": "next to"})
            if new.get("landmark") in (None, old["landmark"]):
                # no new landmark: say what it stands on now (if seen) and its direction
                parts = [f"on the {new['surface']}"] if new.get("surface") else []
                new_place = ", ".join(parts + ([zone] if zone else [])) or None
        else:
            if rules.same_place(old, new):
                self._baseline.pop(name, None)    # seen where it was: nothing to say
            return None
        if yours_name:
            return self._report_lookalike(name, yours_name, category, old["seen_at"], old_place, new_place, now)
        return self._report(name, category, old["seen_at"], old_place, new_place, now)

    def _room_unwatched(self, prev_room, now):
        """Another room is only news across a restart, or after a long time:
        within a run you have most likely carried it there yourself."""
        if prev_room.get("seen_at") is None:
            return False
        return prev_room.get("session_id") != self.session_id or \
            now - prev_room["seen_at"] >= self.cfg.room_min_gap_s

    def _usable(self, old, now):
        return bool(old) and rules.unwatched(old.get("seen_at"), old.get("session_id"),
                                             self.session_id, now, self.cfg)

    def _yours_for(self, name, tid, frame, now):
        """(your item's name, its place from before) when this thing looks like
        exactly one of your taught items, and that item is not in view."""
        if tid is None or self.is_personal(name):
            return None
        mine = [n.lower() for n in (self.looks_like(tid) or ())]
        if len(mine) != 1 or mine[0] in frame:
            return None
        anchor = self.anchor_of(mine[0])
        return (mine[0], anchor) if self._usable(anchor, now) else None

    @_safe
    def on_room(self, name, category, prev_room, cur_room, now=None, zone=None):
        """prev_room: the item's stored room (mapping/ObjectRooms.get) BEFORE this
        sighting is written; cur_room: the room SENSE believes you are in."""
        now = self.clock() if now is None else now
        name = name.lower()
        # The room you are in must be steady first: right after a start the
        # room guess can be wrong for a moment, and the caller overwrites the
        # item's room every second, so the place from before is kept here.
        cur_id = (cur_room or {}).get("id")
        if cur_id is None:
            return None
        if self._room_now is None or self._room_now[0] != cur_id:
            self._room_now = (cur_id, now)
        base = self._room_base.get(name)
        if base is None:
            if not prev_room or not self._room_unwatched(prev_room, now):
                return None
            base = self._room_base[name] = prev_room
        if now - self._room_now[1] < self.cfg.room_settle_s:
            return None                           # wait: is that really the room?
        self._room_base.pop(name, None)
        prev_room = base
        if not rules.room_change(prev_room, cur_room, category, self.is_personal(name), self.cfg):
            return None
        old_place = "in " + answers.spoken_room(prev_room.get("room_name"))
        new_place = "here in " + answers.spoken_room(cur_room.get("name"))
        return self._report(name, category, prev_room["seen_at"], old_place, new_place, now)

    # ------------------------------------------------------------------
    def _report(self, name, category, since_ts, old_place, new_place, now):
        self._baseline.pop(name, None)
        if now - self._said.get(name, -1e9) < self.cfg.repeat_s:
            return None
        self._said[name] = now
        when = since_words(since_ts, now)
        verb = "has been moved" if when.startswith("since") else "was moved"
        subject = self.spoken_name(_unnumbered(name))
        # one sentence (a colon, not a full stop), so multilingual_tts.py can
        # translate it as a whole and match "it" to the thing's gender in Hindi
        text = f"{subject} {verb} {when}"
        if old_place and new_place:
            text += f": it was {old_place}, now it is {new_place}."
        elif old_place:
            text += f": it is no longer {old_place}."
        else:
            text += "."
        text = text[0].upper() + text[1:]
        if category in TRIP_CATEGORIES:
            text = "Careful, " + text[0].lower() + text[1:]
        self.changes.append({"name": name, "ts": now, "since": since_ts, "from": old_place,
                             "to": new_place, "text": text})
        print(f"🔄 CHANGED: '{name}' {old_place or '?'} -> {new_place or '?'} ({when})")
        # "where was it before?" says "Now it is <zone>": never leave it empty
        zone_words = (new_place or "").replace("here in ", "in ") or "somewhere else"
        self.log_event(now, name, "MOVED", zone_words, None, self.session_id, None,
                       f"from {old_place}" if old_place else None)
        self.announce(name, text, category in TRIP_CATEGORIES)
        return text

    def _report_lookalike(self, name, yours, category, since_ts, old_place, new_place, now):
        """Honest wording: we know where YOUR phone was, and that a phone that
        looks like it is somewhere else now. We don't claim it is the same one."""
        self._baseline.pop(name, None)
        if now - self._said.get(yours, -1e9) < self.cfg.repeat_s:
            return None
        self._said[yours] = now
        when = since_words(since_ts, now)
        kind = category or "thing"                                 # "phone", never "phone 2"
        earlier = _earlier(when)
        text = (f"{earlier[0].upper() + earlier[1:]}, {self.spoken_name(yours)} was {old_place}. "
                f"A {kind} that looks like yours is now {new_place or 'somewhere else'}. "
                f"If it is yours, say: this is my {kind}.")
        self.changes.append({"name": yours, "ts": now, "since": since_ts, "from": old_place,
                             "to": new_place, "text": text, "lookalike": name})
        print(f"🔄 LOOKS MOVED: '{yours}' was {old_place}; '{name}' (looks like it) is {new_place}")
        self.announce(yours, text, False)
        return text

    def forget(self, name):
        self._said.pop(name.lower(), None)
        self._baseline.pop(name.lower(), None)
        self._room_base.pop(name.lower(), None)


def create(session_id, **kw):
    """Make the watch; never raises (falls back to a watch that does nothing)."""
    try:
        watch = ChangeWatch(session_id, **kw)
        print("🔄 Change awareness on (notices things moved while you were away).")
        return watch
    except Exception as e:
        print(f"🔄 Change awareness off ({e!r})")

        class _Off:
            def on_anchor(self, *a, **kw):
                return None
            on_room = forget = on_anchor
        return _Off()
