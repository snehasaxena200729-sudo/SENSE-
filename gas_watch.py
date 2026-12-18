"""
gas_watch.py - "Careful, the gas is still on."

Sneha's household model (household.py) has four stove classes: flame on,
flame off, knob on and knob off. This module turns them into one safety
warning, plus an answer to "is the gas on?".

Rules (kept simple so they are easy to explain and test):
  * CONFIRM   "on" must be seen in CONFIRM_FRAMES detector frames within WINDOW_S
              (one stray box never raises an alarm).
  * WARN      the first time the gas is confirmed on, SENSE warns at once, as a
              safety (P1) message, so it is said even in quiet mode.
  * REPEAT    while the camera still sees it on, the warning comes back every
              REPEAT_S seconds, not every frame.
  * OFF       after a warning, once "off" is confirmed and nothing has looked
              "on" for OFF_CONFIRM_S, SENSE says "Good, the gas is off now." once.
  * ANSWER    "is the gas on?", "did I turn off the stove?" are answered from what
              the camera last saw, and how long ago.

A lit flame says more than a knob, so when both are seen the flame wording is used.
Nothing here touches the camera or speech: the main loop feeds detections in and
speaks what comes out, so every rule is tested without hardware.
"""

import re
from collections import deque

FLAME_ON, KNOB_ON = "flame on", "knob on"
OFF_NAMES = {"flame off", "knob off"}
ON_NAMES = {FLAME_ON, KNOB_ON}
NAMES = ON_NAMES | OFF_NAMES

WARN_FLAME = "Careful, the gas is still on."
WARN_KNOB = "Careful, a gas knob is still on."
NOW_OFF = "Good, the gas is off now."

_QUESTION = re.compile(
    r"\b(?:is|are|was|did|have|has)\b.*\b(?:gas|stove|flame|flames|burner|burners|knob|knobs|chulha|cooker)\b"
    r"|\b(?:gas|stove|flame|burner|knob)\b.*\b(?:on|off|lit|burning)\b.*\??$")


def is_gas_question(text):
    """'is the gas on', 'did I turn off the stove', 'is the flame still burning'.
    Not 'take me to the stove' or 'where is the gas stove'."""
    t = (text or "").lower().strip()
    if not t or re.search(r"\b(?:where|what|which|how|take me|guide me|lead me|navigate|find)\b", t):
        return False
    return bool(_QUESTION.search(t))


class GasWatch:
    CONFIRM_FRAMES = 3
    WINDOW_S = 2.0
    MIN_CONF = 0.45
    REPEAT_S = 45.0
    OFF_CONFIRM_S = 3.0
    FRESH_S = 5.0          # "seen just now" for the spoken answer

    def __init__(self):
        self.on_hits = deque()      # (time, kind) of frames that showed "on"
        self.off_hits = deque()     # times of frames that showed "off"
        self.state = None           # None (never seen), "on", "off"
        self.kind = None            # FLAME_ON or KNOB_ON while on
        self.warned_at = None       # last warning time, None when no warning is owed
        self.last_on_at = -1e9
        self.seen_at = None         # last confirmed sighting (on or off)

    @staticmethod
    def _trim(q, now, window, key=lambda x: x):
        while q and now - key(q[0]) > window:
            q.popleft()

    def update(self, detections, now):
        """detections: (name, conf) pairs of ONE detector frame (SENSE names, e.g.
        'flame on'). Returns a sentence to say as a safety alert, or None."""
        names = {n for n, c in detections if n in NAMES and c >= self.MIN_CONF}
        on = [n for n in names if n in ON_NAMES]
        if on:
            self.on_hits.append((now, FLAME_ON if FLAME_ON in on else KNOB_ON))
            self.last_on_at = now
        elif names:
            self.off_hits.append(now)
        self._trim(self.on_hits, now, self.WINDOW_S, key=lambda x: x[0])
        self._trim(self.off_hits, now, self.WINDOW_S)

        if on and len(self.on_hits) >= self.CONFIRM_FRAMES:
            kind = FLAME_ON if any(k == FLAME_ON for _, k in self.on_hits) else KNOB_ON
            first = self.state != "on"
            upgrade = not first and self.kind == KNOB_ON and kind == FLAME_ON   # knob, then a flame
            if not first and self.kind == FLAME_ON:
                kind = FLAME_ON          # keep the stronger wording while it stays on
            self.state, self.kind, self.seen_at = "on", kind, now
            if first or upgrade or self.warned_at is None or now - self.warned_at >= self.REPEAT_S:
                self.warned_at = now
                return WARN_FLAME if self.kind == FLAME_ON else WARN_KNOB
            return None

        if (not on and len(self.off_hits) >= self.CONFIRM_FRAMES
                and now - self.last_on_at >= self.OFF_CONFIRM_S):
            was_on = self.state == "on"
            self.state, self.kind, self.seen_at = "off", None, now
            if was_on and self.warned_at is not None:
                self.warned_at = None
                return NOW_OFF
        return None

    def answer(self, now, time_ago):
        """The reply to 'is the gas on?'. time_ago(seconds) -> '3 minutes ago'."""
        if self.state is None:
            return "I haven't seen the stove yet. Point the camera at it and ask again."
        age = now - self.seen_at
        if self.state == "on":
            what = "the flame is lit" if self.kind == FLAME_ON else "a knob is turned on"
            if age <= self.FRESH_S:
                return f"Yes, the gas is on: {what}. Please turn it off if you are not cooking."
            return (f"When I last saw the stove, {time_ago(age)}, the gas was on: {what}. "
                    "Point the camera at it to check again.")
        if age <= self.FRESH_S:
            return "No, the gas is off."
        return f"The gas was off when I last saw the stove, {time_ago(age)}."
