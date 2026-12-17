"""
rules.py - did this thing really move while SENSE was not watching?

Pure functions over plain dicts, so every rule is easy to test.

The difficulty is not noticing a difference, it is NOT crying wolf: a blind
user who hears "your chair was moved" will believe it. So a change is only
reported when the evidence would convince a sighted friend:

  * ON SOMETHING ELSE. It was on the table, now it is on the bed. Both
    surfaces were voted (3 of 5 sightings, whereabouts/voting.py), so one odd
    frame can't do it. "On the table" -> "nothing under it" is NOT a change:
    the table may simply be out of the picture.
  * AWAY FROM ITS LANDMARK. It was next to the laptop (or the bed, for a
    chair). Now the laptop is in the SAME picture, clearly apart from it. A
    landmark that is merely out of view says nothing. Only landmarks that
    rarely move count (a cup walking away does not mean the phone moved).
    Left/right swaps are ignored: walking round the table swaps them too.
  * IN ANOTHER ROOM. Only for things there is usually one of, or your own
    taught items (see ChangeConfig.room_categories).

And never when SENSE can't be sure it is the same thing: another thing of the
same kind in the picture ("the chair" could be either chair), or a different
room for something there are many of.
"""

from whereabouts import geometry as g


def surface_change(old, new):
    """('table', 'bed') when the surface really changed, else None.
    new['surface'] is None when it was not decided or nothing is under it."""
    a, b = (old or {}).get("surface"), (new or {}).get("surface")
    if a and b and a != b:
        return a, b
    return None


def same_place(old, new):
    """The new look agrees with the old place: the same surface, or next to the
    same landmark. Only asked once no change was found (moving along the same
    table keeps the surface but leaves the landmark)."""
    old, new = old or {}, new or {}
    if old.get("surface") and new.get("surface") == old["surface"]:
        return True
    return bool(old.get("landmark") and new.get("landmark") == old["landmark"])


def left_landmark(old, item_box, frame, frame_w, wcfg):
    """True when the item's old landmark is in this picture, clearly apart.

    frame: {name: (category, box)} for everything SENSE sees in the picture.
    "Clearly apart": the boxes don't overlap, and the side gap is bigger than
    the gap that still counts as "next to" in whereabouts/landmarks.py."""
    lm = (old or {}).get("landmark")
    if not lm or item_box is None or (old.get("landmark_category") not in wcfg.stable_landmarks):
        return False
    if lm in frame:
        _, box = frame[lm]
    else:
        # Colour names can come out differently after a restart ("green plant"
        # one day, "gray plant" the next). One thing of the landmark's kind in
        # the picture is taken to be it; none or several says nothing.
        same_kind = [b for k, (cat, b) in frame.items()
                     if cat == old.get("landmark_category") and tuple(b) != tuple(item_box)]
        if len(same_kind) != 1:
            return False                    # out of view (or which one?): says nothing
        box = same_kind[0]
    if g.intersection(item_box, box) > 0:
        return False
    near = min(wcfg.max_gap_frame_fraction * frame_w,
               wcfg.max_gap_box_ratio * max(g.width(item_box), g.width(box)))
    return g.horizontal_gap(item_box, box) > near


def ambiguous(name, category, frame, personal):
    """Another thing of the same kind in the picture: can't be sure which is which."""
    if personal:
        return False
    return any(k != name and v[0] == category for k, v in frame.items())


def room_change(prev_room, cur_room, category, personal, cfg):
    """True when an item was last seen in one room and is now in another."""
    if not prev_room or not cur_room or prev_room.get("room_id") == cur_room.get("id"):
        return False
    return personal or category in cfg.room_categories


def unwatched(last_confirmed, last_session, session_id, now, cfg):
    """The old place is from an earlier run, or SENSE has not seen it for a while."""
    if last_confirmed is None:
        return False
    return last_session != session_id or now - last_confirmed >= cfg.min_gap_s
