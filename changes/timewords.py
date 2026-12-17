"""
timewords.py - time in the words people use at home.

    since_words(then, now)   -> "since this morning", "in the last 20 minutes",
                                "since last night", "since yesterday afternoon",
                                "since Monday", "in the last 9 days"
    parse_since(text, now)   -> (start time, "since this morning") for "what
                                changed since this morning?", or None when the
                                question names no time.

Pure functions; the caller passes the clock so tests can fix the day.
"""

import re
import time

WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]


def _midnight(ts):
    lt = time.localtime(ts)
    return time.mktime((lt.tm_year, lt.tm_mon, lt.tm_mday, 0, 0, 0, 0, 0, -1))


def _part_of_day(hour):
    if 4 <= hour < 12:
        return "morning"
    if 12 <= hour < 17:
        return "afternoon"
    if 17 <= hour < 21:
        return "evening"
    return "night"


def since_words(then, now):
    """How long ago 'then' was, said as people say it at home."""
    gap = max(0.0, now - then)
    if gap < 90 * 60:
        minutes = max(1, int(round(gap / 60.0)))
        return f"in the last {minutes} minute{'s' if minutes != 1 else ''}"
    today = _midnight(now)
    hour = time.localtime(then).tm_hour
    part = _part_of_day(hour)
    if then >= today:
        if part == "night":           # after 9 pm, or before 4 am, today
            return "since last night" if hour < 4 else "since earlier tonight"
        return f"since this {part}"
    yesterday = _midnight(today - 12 * 3600)
    if then >= yesterday:
        return "since last night" if part == "night" else f"since yesterday {part}"
    days = int((today - _midnight(then)) / 86400 + 0.5)
    if days < 7:
        return "since " + WEEKDAYS[time.localtime(then).tm_wday]
    return f"in the last {days} days"


_SINCE_RULES = [
    # (pattern, words, start time as a function of (now, today's midnight))
    (r"\blast night\b", "since last night", lambda now, d: d - 6 * 3600),     # 6 pm yesterday
    (r"\byesterday\b", "since yesterday", lambda now, d: d - 86400),
    (r"\bmorning\b", "since this morning", lambda now, d: d + 4 * 3600),
    (r"\bafternoon\b", "since this afternoon", lambda now, d: d + 12 * 3600),
    (r"\bevening\b|\btonight\b", "since this evening", lambda now, d: d + 17 * 3600),
    (r"\btoday\b", "today", lambda now, d: d),
    (r"\blast week\b|\bthis week\b", "this week", lambda now, d: d - 7 * 86400),
    (r"\b(?:an|one|the last|past|last) hour\b", "in the last hour", lambda now, d: now - 3600),
    # "since I was last here", "while I was away / out", "since I left",
    # "since last time": SENSE can't know when you left, so look back a day.
    (r"\blast time\b|\bi was (?:away|out|gone|last here)\b|\bi left\b|\bi came back\b"
     r"|\bwhile i was\b", "in the last day", lambda now, d: now - 86400),
]


def parse_since(text, now):
    """(start time, words) for the period a 'what changed ...' question asks
    about, e.g. (7:00 today as a timestamp, "since this morning"); or None."""
    t = (text or "").lower()
    today = _midnight(now)
    for pattern, words, start in _SINCE_RULES:
        if re.search(pattern, t):
            ts = start(now, today)
            if ts >= now:                 # "this evening" asked at 10 am: yesterday evening
                ts -= 86400
                words = words.replace("this ", "yesterday ")
            return ts, words
    return None


def changes_in_period(events):
    """The changes worth telling for "what changed since this morning?".

    events: the events table since then, oldest first. Per item, what is
    still true at the end of the period:
      * moved (MOVED, or came back somewhere else)  -> the last move
      * disappeared (GONE) and not seen again       -> GONE
    "Out of view" (you turned away) and plain sightings are not changes, and
    a thing that disappeared and then came back in the same place is no news.
    """
    state = {}
    for ev in events:
        kind, name = ev["type"], ev["name"]
        if kind == "MOVED" or (kind == "RETURNED" and ev.get("detail")):
            state[name] = dict(ev, type="MOVED")
        elif kind == "GONE":
            state[name] = ev
        elif kind in ("RETURNED", "APPEARED") and state.get(name, {}).get("type") == "GONE":
            del state[name]           # it came back where it was
    return sorted(state.values(), key=lambda e: e["ts"])
