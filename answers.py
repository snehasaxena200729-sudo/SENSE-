"""
answers.py - Understanding questions and answering honestly (Roadmap E5, E6)

1) INTENT CLASSIFICATION (E6) - rule based, on purpose.
   We match key phrases in a fixed priority order. A local LLM could accept
   freer wording, but it needs GBs of RAM, takes seconds on a laptop CPU and
   can invent facts that are not in memory. Rules are fast, offline and
   predictable, which matters more for an assistive device.

2) FUZZY NAME MATCHING (E6) - difflib.get_close_matches (standard library,
   Ratcliff/Obershelp similarity) corrects small speech-recognition errors
   ("sneh" -> "sneha") against names that are actually in memory.

3) CONFIDENCE (E5) - a score in [0, 1] that combines:
       recency       exp(-age / HALF_LIFE)  (old sightings are less reliable)
       last status   GONE lowers it a lot, OUT_OF_VIEW a little
       session       a sighting from a previous run gets a penalty
   and is mapped to three tiers: confirmed / likely / uncertain.
   Each tier has its own wording, so the user knows when to double-check.
"""

import difflib
import math
import re

# ----------------------------------------------------------------------
# Intents (checked in this order: first match wins)
# ----------------------------------------------------------------------
INTENT_PATTERNS = [
    # FORGET is checked separately (_FORGET_RE): only an order to forget, never
    # "I forget where my phone is" (that deleted the phone's memory).
    ("RENAME",   ["rename", "change the name", "change name", "change my", "call my"]),
    # "Find my ..." guidance (guidance.py). STOP_FIND first: "stop looking for it"
    ("STOP_FIND", ["stop searching", "stop looking", "stop finding", "stop guiding", "cancel",
                   "never mind", "nevermind", "i found it", "found it", "i've got it", "i have it",
                   "i found my", "i've found my", "i have found my", "got my"]),
    ("FIND",     ["find ", "guide me to", "take me to", "look for", "search for", "locate",
                  "help me get to"]),
    ("LEARN",    ["this is", "my name is", "remember as", "call this", "call it"]),
    ("QUIET",    ["be quiet", "quiet mode", "stop talking", "silent mode", "fewer alerts"]),
    ("VERBOSE",  ["talk more", "verbose", "tell me everything", "more alerts"]),
    ("NORMAL",   ["normal mode", "normal alerts"]),
    ("SLOWER",   ["speak slower", "talk slower", "slow down", "more slowly", "little slower"]),
    ("FASTER",   ["speak faster", "talk faster", "speed up"]),
    ("CHANGES",  ["what changed", "what has changed", "what's changed", "anything changed",
                  "what is different", "what's different", "anything different", "what happened",
                  # change awareness (changes/): "has anything moved since this morning?"
                  "anything moved", "anything been moved", "anything move", "what moved",
                  "what got moved", "what was moved", "what has moved", "what's moved",
                  "what has been moved", "moved anything", "move anything"]),
    ("WHO",      ["who was here", "who came", "who is here", "who's here", "who did you see", "who is standing", "who's standing", "who is there", "who's there",
                  "anyone here", "anybody here", "anyone come", "anybody come", "anyone came",
                  "anybody came", "anyone visit", "anybody visit", "who visited"]),
    ("WHEN",     ["when did", "when was", "what time"]),
    ("PREVIOUS", ["where was", "used to be", "before"]),
    ("RECENT",   ["what did you see", "what have you seen", "seen recently", "recently"]),
    ("OVERVIEW", ["what do you see", "room", "everything", "around me", "what's around", "what is around"]),
]


# "forget my bottle", "please forget Sneha", "can you forget my keys": an order.
# Not "I forget where my phone is", "I keep forgetting my keys", "don't forget my
# bottle" (each of those used to delete the item's memory and history).
_FORGET_RE = re.compile(
    r"^(?:(?:ok|okay|hey|sense|please|now|so|and|then)[\s,]+)*"
    r"(?:(?:can|could|would|will) you\s+(?:please\s+)?)?(?:please\s+)?forget\b(?!\s+(?:it|that|about it)\b\s*$)")
# "stop" / "stop it" on its own ends the guidance (it used to be a 'where is stop?' question)
_STOP_ALONE_RE = re.compile(r"^(?:ok(?:ay)?\s+|please\s+)?stop(?: it| now| please| that)?[.!? ]*$")
# A 'where' question names a thing: "where is my room key" / "where is the broom"
_WHERE_Q_RE = re.compile(r"^\s*(?:where(?:'s| is| are| did| do)\b|where\b)")


def classify_intent(text):
    t = text.lower()
    # "change <something> to <something>" is a rename, never a 'what changed' question
    if t.lstrip().startswith("change ") and " to " in t:
        return "RENAME"
    if _FORGET_RE.search(t.strip()):
        return "FORGET"
    if _STOP_ALONE_RE.match(t.strip()):
        return "STOP_FIND"
    for intent, phrases in INTENT_PATTERNS:
        if intent == "OVERVIEW":
            if _WHERE_Q_RE.match(t):
                continue        # "where is my room key" asks about the key, not the room
            if any((re.search(r"\b" + re.escape(p) + r"s?\b", t) if p == "room" else p in t) for p in phrases):
                return intent
            continue
        if any(p in t for p in phrases):
            return intent
    return "WHERE"


_SIDE = r"(?:back ?side|back|other side|reverse|rear|front ?side|front|side|top|bottom|another side|other angle|another angle)"
_EXTRA_VIEW = [
    # "the back of my phone", "this is the other side of my phone"
    re.compile(r"^(?:(?:this|it|that)(?: is|'s)\s+)?(?:the |its |it's |this )?" + _SIDE + r"(?: side)? of (my [a-z ]+?)$"),
    # "my phone from the back", "this is my phone from the backside", "my phone, back side"
    re.compile(r"^(?:(?:this|it|that)(?: is|'s)\s+)?(my [a-z ]+?)(?: is)?\s+(?:from|on|at|seen from)?\s*(?:the |its )?"
               + _SIDE + r"(?: side| view)?$"),
    # "my phone's back"
    re.compile(r"^(?:(?:this|it|that)(?: is|'s)\s+)?(my [a-z ]+?)'s " + _SIDE + r"$"),
]


def parse_extra_view(text):
    """'my phone from the back' / 'the back of my phone' / "this is my phone's back side"
    -> 'my phone': one more look of a taught item. Else None.
    Field test (17 Dec): 'My phone from the back.' was read as 'where is my phone'."""
    t = re.sub(r"[,.!?]+", " ", (text or "").lower().replace("’", "'"))
    t = re.sub(r"\s+", " ", t).strip()
    t = re.sub(r"^(?:ok|okay|and|now|so|sense|please)\s+", "", t)
    if re.search(r"\b(?:where|what|which|how|who|find|show|is there)\b", t):
        return None
    for rx in _EXTRA_VIEW:
        m = rx.match(t)
        if m:
            return m.group(1).strip()
    return None


# Words Whisper adds or mishears in front of "is <name>" when the start of
# "this is Sneha" is clipped or masked by the beep (krish's Mac log:
# "Is Sneha." and "Listen, is Sneha.").
INTRO_FILLERS = {"this", "dis", "thiss", "these", "it", "its", "that", "here", "his",
                 "listen", "so", "ok", "okay", "hey", "and", "well", "yes", "um", "uh", "sense"}
QUESTION_WORDS = {"where", "who", "what", "when", "how", "which", "find", "did", "was", "were"}


def parse_introduction(text):
    """'is sneha' / 'listen, is sneha' / "this's sneha" -> 'sneha', else None.

    Only for transcripts that look like a clipped "this is <name>": the words
    before "is" must all be filler words, and the name must be the last word.
    So "where is sneha", "is sneha here" and "the phone is red" return None.
    The caller still requires a person on camera and a name that is not an object.
    """
    t = text.lower().replace(",", " ").replace("’", "'").strip(" .!?")
    words = t.split()
    if not words or any(w in QUESTION_WORDS for w in words):
        return None
    if len(words) >= 2 and words[-2] in ("is", "iz", "'s"):
        before, name = words[:-2], words[-1]
    elif len(words) == 2 and words[0] in ("this's", "it's", "that's", "dis's"):
        before, name = [], words[-1]
    else:
        return None
    if len(before) > 2 or any(w not in INTRO_FILLERS for w in before):
        return None
    name = name.strip(" .!?'")
    if len(name) < 2 or not name.isalpha() or name in INTRO_FILLERS:
        return None
    return name


def parse_rename(text):
    """'rename my bottle to my medicine' -> ('my bottle', 'my medicine').

    Also: 'change my bottle to medicine', 'change the name of my bottle to medicine',
    'call my bottle my medicine instead'. Returns (old_words, new_words) or None.
    The old part is fuzzy-matched by the caller against names actually in memory.
    """
    t = text.lower().strip(" .,!?")
    t = t.replace(" instead", "")
    for trigger in ("change the name of", "change name of", "change the name", "change name",
                    "rename", "change", "call"):
        if trigger in t:
            t = t.split(trigger, 1)[1].strip()
            break
    else:
        return None
    for sep in (" to be ", " to ", " into ", " as "):
        if sep in t:
            old, new = t.rsplit(sep, 1)
            break
    else:
        # 'call my bottle my medicine' -> split before the second 'my'
        idx = t.find(" my ", 1)
        if idx < 0:
            return None
        old, new = t[:idx], t[idx + 1:]
    old = old.replace("of ", "", 1).strip() if old.startswith("of ") else old.strip()
    new = new.strip()
    for prefix in ("the name ", "name "):
        if new.startswith(prefix):
            new = new[len(prefix):]
    if not old or not new:
        return None
    if old.startswith("my ") and not new.startswith("my "):
        new = "my " + new
    return old, new


STOP_WORDS = {"where", "is", "my", "the", "a", "an", "was", "did", "you", "last", "see",
              "when", "it", "this", "that", "me", "please", "now", "here", "there", "before",
              "of", "to", "what", "who", "forget", "about", "have", "has", "been"}


def fuzzy_find(text, names, cutoff=0.78):
    """Return the known name best matching the spoken text, or None.

    First tries exact substring (multi-word names like 'white cup'), then
    word-by-word fuzzy matching for recognition errors.
    """
    t = text.lower()
    by_length = sorted(names, key=len, reverse=True)
    for n in by_length:
        if n.lower() in t:
            return n
    lower_map = {}
    for n in names:
        for part in n.lower().split():
            if part not in STOP_WORDS:
                lower_map.setdefault(part, n)
    for word in t.replace("?", " ").replace(".", " ").replace(",", " ").split():
        if word in STOP_WORDS or len(word) < 3:
            continue
        match = difflib.get_close_matches(word, list(lower_map), n=1, cutoff=cutoff)
        if match:
            return lower_map[match[0]]
    return None


# ----------------------------------------------------------------------
# Confidence (E5)
# ----------------------------------------------------------------------
LIVE_WINDOW_S = 2.5
HALF_LIFE_S = 600.0          # after ~10 minutes confidence has halved
STATUS_FACTOR = {"VISIBLE": 1.0, "MOVED": 1.0, "RETURNED": 1.0,
                 "OUT_OF_VIEW": 0.8, "MISSING": 0.3, "GONE": 0.3}
OLD_SESSION_FACTOR = 0.6


def confidence(age_s, status, same_session):
    if age_s <= LIVE_WINDOW_S:
        return 1.0
    score = math.exp(-age_s * math.log(2) / HALF_LIFE_S)
    score *= STATUS_FACTOR.get((status or "VISIBLE").upper(), 0.8)
    if not same_session:
        score *= OLD_SESSION_FACTOR
    return round(score, 3)


def tier(score):
    if score >= 0.999:
        return "confirmed"
    if score >= 0.6:
        return "likely"
    return "uncertain"


def format_time_ago(seconds):
    seconds = int(max(0, seconds))
    if seconds < 60:
        return f"{seconds} seconds ago"
    minutes = seconds // 60
    if minutes < 60:
        return f"{minutes} minute{'s' if minutes != 1 else ''} ago"
    hours = minutes // 60
    if hours < 48:
        return f"{hours} hour{'s' if hours != 1 else ''} ago"
    days = hours // 24
    return f"{days} days ago"


def describe_memory(name, age_s, status, where, same_session, turn_hint=None, relation=None):
    """Build an uncertainty-aware sentence about a remembered item.

    where: direction words relative to the user now (or the old zone)
    """
    score = confidence(age_s, status, same_session)
    level = tier(score)
    place = where + (f", {relation}" if relation else "")
    when = format_time_ago(age_s)
    status = (status or "").upper()
    if level == "confirmed":
        sentence = f"I can see {name} {place}."
    elif level == "likely":
        sentence = f"I saw {name} {place} {when}. It is probably still there."
    else:
        if status in ("GONE", "MISSING"):
            reason = "but it disappeared while I was watching, so it may have been moved"
        elif status == "OUT_OF_VIEW":
            reason = "but I have not looked there since, so I am not sure it is still there"
        elif not same_session:
            reason = "but that was before I was restarted, so please check"
        else:
            reason = "but that was a while ago, so it may have moved"
        sentence = f"I last saw {name} {place} {when}, {reason}."
    if turn_hint and level != "confirmed":
        sentence += f" To face it, {turn_hint}."
    return sentence, level, score


EVENT_WORDS = {
    "MOVED": "was moved",
    "GONE": "disappeared",
    "RETURNED": "came back",
    "APPEARED": "appeared",
}


def summarise_changes(events, max_items=4, since=None):
    """'Two things changed: the white cup was moved ..., my bottle disappeared.'

    events: list of dicts with name, type, (optional) zone. Only the LAST event
    per item is reported - that is its current situation.
    """
    latest = {}
    for ev in events:
        if ev["type"] in EVENT_WORDS:
            latest[ev["name"]] = ev
    if not latest:
        if since:
            return f"Nothing has changed that I noticed {since}."
        return "Nothing has changed that I noticed."
    items = sorted(latest.values(), key=lambda e: e["ts"], reverse=True)
    parts = []
    for ev in items[:max_items]:
        words = EVENT_WORDS[ev["type"]]
        where = ""
        if ev.get("zone") and ev["type"] == "MOVED":
            where = f", now {ev['zone']}"
        elif ev.get("zone") and ev["type"] == "APPEARED":
            where = f" {ev['zone']}"
        parts.append(f"{ev['name']} {words}{where}")
    count = len(items)
    head = "One thing changed" if count == 1 else f"{count} things changed"
    if since:
        head = f"{since[0].upper() + since[1:]}, " + head[0].lower() + head[1:]
    extra = f", and {count - max_items} more" if count > max_items else ""
    return f"{head}: " + "; ".join(parts) + extra + "."


# ----------------------------------------------------------------------
# SOS, Speech Mode & Room-Aware Memory Helpers
# ----------------------------------------------------------------------
_SOS_RE = re.compile(
    r"\b(?:sos|emergency|danger)\b"
    # "I need help finding my keys" / "I need help reading this" is a request, not an SOS
    r"|\bi need help\b(?!\s+(?:with\s+(?:finding|reading|getting)|(?:to\s+)?(?:find|finding|get|getting|go|"
    r"going|look|looking|search|searching|locate|locating|read|reading))\b)"
    r"|\bhelp me\b(?!\s+(?:to\s+)?(?:get|go|find|look|search|locate|read|check|identify|count|recogni[sz]e|pay|scan)\b)"
)
_SOS_FALSE_CONTEXT_RE = re.compile(r"\b(?:what does|read(?: this| that)?|does that say)\b")
SPEECH_MODE_RATES = {"slow": "150", "normal": "190", "fast": "235"}


# A call for help on its own: "Help.", "Help! Help!", "please help", "somebody help me".
# Sneha's Mac (16 Dec): a lone "Help." reached the naming code ("this is Help")
# instead of SOS. Only the WHOLE sentence counts, so "help me read this" or
# "can you help me find my phone" keep their own meaning.
_SOS_ALONE_RE = re.compile(
    r"^(?:(?:please|somebody|someone|anybody|anyone|sense|hey|oh|god|ok|okay)\s+)*"
    r"(?:help|bachao|madad)(?:\s+(?:help|me|us|please|bachao|madad|someone|somebody))*$")


def is_sos_command(text):
    """True for spoken emergency/SOS triggers, avoiding navigation or OCR phrases."""
    t = (text or "").lower().strip()
    if not t or _SOS_FALSE_CONTEXT_RE.search(t):
        return False
    bare = re.sub(r"[^a-z' ]+", " ", t)
    bare = re.sub(r"\s+", " ", bare).strip()
    return bool(_SOS_RE.search(t)) or bool(bare and _SOS_ALONE_RE.match(bare))


def speech_rate_for_mode(mode, fallback_rate=190):
    """Map Caregiver Portal speech_mode ('slow'/'normal'/'fast') to macOS `say` WPM."""
    return SPEECH_MODE_RATES.get((mode or "").strip().lower(), str(fallback_rate))


def spoken_room(name):
    """'kitchen' -> 'the kitchen', 'my room' -> 'your room', \"sneha's room\" -> \"Sneha's room\"."""
    n = (name or "").strip().lower()
    if not n:
        return "that room"
    if n.startswith("my "):
        return "your " + n[3:]
    if "'s " in n or n.endswith("'s"):
        return n[0].upper() + n[1:]
    return "the " + n


def describe_memory_with_room(name, age_s, status, where, last_zone, same_session,
                              turn_hint=None, relation=None, item_room=None, cur_room=None,
                              anchored_fn=None, stale_note="", since_sentence=""):
    """Build a room-aware memory answer, suppressing stale turn hints across rooms.

    Returns (final_sentence, level, score).
    """
    different_room = bool(item_room and cur_room and cur_room.lower() != item_room.lower())
    same_room = bool(item_room and cur_room and cur_room.lower() == item_room.lower())

    eff_where = (last_zone or "in that room") if different_room else where
    eff_turn = None if different_room else turn_hint
    eff_relation = None if different_room else relation

    anchored = anchored_fn(None if different_room else eff_where, eff_turn) if anchored_fn else None
    if anchored is not None:
        sentence, level, score = anchored
    else:
        sentence, level, score = describe_memory(
            name, age_s, status, eff_where, same_session, eff_turn, eff_relation)
        if different_room and level == "confirmed":
            sentence = f"I saw {name} {eff_where} just now."
        sentence += stale_note

    if not different_room:
        sentence = (since_sentence if same_session else "") + sentence

    if item_room:
        room_phrase = spoken_room(item_room)
        if same_room:
            sentence = f"Here in {room_phrase}, " + sentence[0].lower() + sentence[1:]
        elif different_room:
            sentence = (f"In {room_phrase}, " + sentence[0].lower() + sentence[1:]
                        + f" You are currently in {spoken_room(cur_room)}.")
        else:
            sentence = f"In {room_phrase}, " + sentence[0].lower() + sentence[1:]

    return sentence[0].upper() + sentence[1:], level, score
