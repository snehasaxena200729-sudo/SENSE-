"""All change-awareness settings in one place, with the reason for each value."""

from dataclasses import dataclass


@dataclass
class ChangeConfig:
    # A place change is only news when SENSE had NOT been watching: the item was
    # last confirmed in its old place at least this long ago, or in an earlier
    # run. Moves SENSE watches happen live are already said by events.py
    # ("the cup was moved"), so this never doubles up with them.
    min_gap_s: float = 120.0

    # Say a change about one item at most this often (a slow drift, or a room
    # guess that wobbles, must not repeat the same sentence).
    repeat_s: float = 600.0

    # After a restart the first look often sees too little (the bed not
    # detected yet), so the place from BEFORE is kept this long and every new
    # look is compared with it, until one confirms or contradicts it.
    baseline_hold_s: float = 60.0

    # The room you are in must be the same for this long before an item's
    # room is compared (a guess right after a start can be wrong for a moment).
    room_settle_s: float = 8.0
    # Within one run, an item in another room was most likely carried there by
    # you, so it is only news after this long (or across a restart).
    room_min_gap_s: float = 1800.0

    # Moving to another ROOM is only believed for things there is usually just
    # one of. "the chair" in the kitchen and "the chair" in the bedroom are
    # almost always two different chairs, not one chair that was carried.
    # Personal items ("my bottle", recognised by their own look) always count.
    room_categories: frozenset = frozenset({"phone", "laptop", "remote", "bag", "mouse"})
