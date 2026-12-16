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

    # Moving to another ROOM is only believed for things there is usually just
    # one of. "the chair" in the kitchen and "the chair" in the bedroom are
    # almost always two different chairs, not one chair that was carried.
    # Personal items ("my bottle", recognised by their own look) always count.
    room_categories: frozenset = frozenset({"phone", "laptop", "remote", "bag", "mouse"})
