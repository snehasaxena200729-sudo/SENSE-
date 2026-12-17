"""
changes - "Your chair has been moved since this morning."

whereabouts/ remembers WHERE each thing is (on the table, next to the bed) and
mapping/ remembers which ROOM. This package compares the place SENSE sees now
with the place it remembered from before you looked away or restarted SENSE,
and says so when something was moved in the meantime.

    config.py     thresholds (ChangeConfig)
    timewords.py  "since this morning", "in the last 20 minutes";
                  "what changed since yesterday?" -> a start time
    rules.py      when a difference counts as a move (pure functions)
    watch.py      ChangeWatch: logs the change and says it

Never opens the camera, never starts a thread, never calls the network.
"""

from .config import ChangeConfig
from .timewords import changes_in_period, parse_since, since_words
from .watch import ChangeWatch, create

__all__ = ["ChangeConfig", "ChangeWatch", "changes_in_period", "create", "parse_since", "since_words"]
