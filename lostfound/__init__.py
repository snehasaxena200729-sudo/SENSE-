"""
lostfound/ - "Where did I leave my keys?" and "Take me to my phone".

SENSE already remembers when and where (direction, "on the table, next to the
laptop") it last saw every item, and which room it was in (mapping/objects.py).
This package joins that memory to the home's floor plan:

    "Where did I leave my phone?"
        -> the usual memory answer ("In the kitchen, your phone was on the
           table, 2 hours ago ...") plus, when it is in another room:
           "Say take me there, and I'll walk you to it."
    "Take me there" / "Take me to my phone" / "Mere phone tak le chalo"
        -> "Your phone was in the kitchen, on the table, 2 hours ago. I'll take
           you to the kitchen slab. Okay, the kitchen slab, about 14 steps away.
           Stand with your back to the main gate. Then say ready."
           The existing floor-plan directions (mapping/navigate.py, shortest
           route) walk you there. On arrival SENSE switches on the camera's
           "find my phone" guidance by itself, for the last few steps.

Files:
    phrases.py   which sentences are "take me to my <item>" / "take me there"
    places.py    room + "on the bed" -> the floor-plan place to walk to ("my bed")
    guide.py     LostFound: the only class sense_master.py talks to

Rules: no thread, no camera, no network, no new table, no new model. Nothing
here writes SENSE's memory except noting the room you arrived in. Any error
is printed once and SENSE carries on exactly as before.
"""

from .guide import VISIBLE, LostFound, Sighting, make_sighting, room_for
from .phrases import GO, THERE, YES, parse

__all__ = ["LostFound", "Sighting", "VISIBLE", "make_sighting", "room_for", "parse", "GO", "THERE", "YES"]
