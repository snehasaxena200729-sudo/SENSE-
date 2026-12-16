"""Understanding spoken reminder requests (English and romanised Hinglish).

    remind me to take my medicine at 9 pm
    remind me at 9:30 to call mom
    remind me in 10 minutes to drink water / in half an hour / in an hour
    remind me every day at 8 am to take my tablet / daily / every morning at 7
    remind me tomorrow at 7 to call papa
    9 baje dawai lene ki yaad dilana / 10 minute baad yaad dilao / roz subah 8 baje

Everything is rules: no model, no network. Times are local (the Mac's clock).
"""

import re
import time
from dataclasses import dataclass

NUM_WORDS = {
    "a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7,
    "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12, "fifteen": 15, "twenty": 20,
    "thirty": 30, "forty": 40, "forty-five": 45, "fifty": 50, "sixty": 60,
    "ek": 1, "do": 2, "teen": 3, "char": 4, "chaar": 4, "paanch": 5, "panch": 5, "chhe": 6, "che": 6,
    "saat": 7, "aath": 8, "nau": 9, "das": 10, "gyarah": 11, "barah": 12, "baarah": 12,
}
_NUM = r"(\d{1,3}|" + "|".join(sorted((re.escape(w) for w in NUM_WORDS), key=len, reverse=True)) + r")"
# a clock hour: never "a"/"an"/"do" ("look at a book" is not 1 o'clock)
_HOUR = r"(\d{1,2}|" + "|".join(sorted((re.escape(w) for w in NUM_WORDS if w not in ("a", "an", "do")),
                                       key=len, reverse=True)) + r")"

REMIND = re.compile(
    r"\b(?:remind me|remind|set (?:a |an )?reminder|reminder|yaad dila(?:na|o|iye|ana|yen|ye|ega)?|"
    r"yaad karwa(?:na|o)?|alarm)\b")
_LEAD = re.compile(r"^\s*(?:(?:please|sense|hey sense|ok sense|okay sense|can you|could you|will you)\s+)*"
                   r"(?:remind me|set (?:a |an )?reminder|reminder|set (?:an |a )?alarm)\s*(?:to |that |for |about )?")

_REL = re.compile(r"\b(?:in|after)\s+(?:about\s+)?(half an hour|an hour and a half|a quarter of an hour|"
                  + _NUM + r"\s*(?:and a half\s+)?(minutes?|mins?|hours?|hrs?|seconds?|secs?))\b")
_REL_HI = re.compile(r"\b" + _NUM + r"\s*(minute|minat|min|ghante|ghanta|ghante|second)\s*(?:baad|bad|mein|me)\b")
_HALF_HI = re.compile(r"\b(?:aadhe|adhe) ghante (?:baad|bad|mein|me)\b")

_AT = re.compile(r"\b(?:at|by|around)\s+(?:about\s+)?" + _HOUR + r"(?:\s*[:.]\s*(\d{2}))?\s*"
                 r"(a\.?\s?m\.?|p\.?\s?m\.?|o'?\s?clock|hours)?(?![\w])")
_BARE = re.compile(r"(?<![\w:])(\d{1,2})(?:\s*[:.]\s*(\d{2}))?\s*(a\.?\s?m\.?|p\.?\s?m\.?)(?![\w])")
_BAJE = re.compile(r"\b(?:(subah|sawere|savere|dopahar|dopehar|shaam|sham|raat)\s+(?:ko\s+)?)?" + _NUM +
                   r"(?:\s*[:.]\s*(\d{2}))?\s*(?:baje|bje)\b")
_PART_EN = re.compile(r"\b(in the morning|this morning|morning|in the afternoon|this afternoon|afternoon|"
                      r"in the evening|this evening|evening|at night|tonight|night|at noon|noon|at midnight|midnight)\b")
_TOMORROW = re.compile(r"\b(tomorrow|kal)\b")
_DAILY = re.compile(r"\b(every ?day|daily|each day|every (?:morning|evening|night|afternoon)|roz|rozana|"
                    r"har din|har roz|everyday)\b")


# Hindi in Devanagari: the reminder words are spelled in Roman letters first, so one
# set of rules reads both ("मुझे 9 बजे दवाई की याद दिलाना" -> "mujhe 9 baje दवाई ki yaad dilana").
# The task words stay as said.
DEVANAGARI_WORDS = {
    "याद": "yaad", "दिलाना": "dilana", "दिलाओ": "dilao", "दिलाइए": "dilaiye", "दिलाइये": "dilaiye",
    "दिलाएं": "dilayen", "दिलाएँ": "dilayen", "दिला": "dila", "दिलाना।": "dilana",
    "बजे": "baje", "सुबह": "subah", "सवेरे": "savere", "दोपहर": "dopahar", "शाम": "shaam", "रात": "raat",
    "रोज": "roz", "रोज़": "roz", "रोजाना": "rozana", "रोज़ाना": "rozana", "हर": "har", "दिन": "din",
    "कल": "kal", "मिनट": "minute", "घंटे": "ghante", "घंटा": "ghanta", "घण्टे": "ghante", "बाद": "baad",
    "में": "mein", "मुझे": "mujhe", "की": "ki", "के": "ke", "का": "ka", "को": "ko", "आधे": "aadhe",
    "एक": "ek", "दो": "do", "तीन": "teen", "चार": "char", "पांच": "paanch", "पाँच": "paanch", "छह": "chhe",
    "सात": "saat", "आठ": "aath", "नौ": "nau", "दस": "das", "ग्यारह": "gyarah", "बारह": "barah",
    "पंद्रह": "15", "बीस": "20", "तीस": "30",
    "मेरे": "mere", "रिमाइंडर": "reminder", "रिमाइंडर्स": "reminders", "रद्द": "cancel",
}
_DEV_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")
_DEV = re.compile("[\u0900-\u097f]")


def romanise(text):
    """Reminder words in Devanagari -> Roman letters; other words unchanged."""
    if not _DEV.search(text or ""):
        return text
    t = text.translate(_DEV_DIGITS)
    out = []
    for w in re.split(r"(\s+)", t):
        core = w.strip("।॥,.!?")
        out.append(w.replace(core, DEVANAGARI_WORDS[core]) if core in DEVANAGARI_WORDS else w)
    return "".join(out)


@dataclass
class Request:
    task: str                 # "take your medicine" (spoken back to the user)
    due: float = None         # epoch seconds, or None when no time was heard
    repeat: str = "none"      # "none" | "daily"


def _num(tok):
    tok = tok.strip().lower()
    return int(tok) if tok.isdigit() else NUM_WORDS.get(tok)


def is_reminder_request(text):
    t = romanise(text or "").lower()
    return bool(REMIND.search(t)) and not re.search(r"\b(?:cancel|delete|remove|stop|list|what are|any)\b.*\breminders?\b", t)


def _next_clock(now, hour, minute, part, tomorrow, localtime=time.localtime, mktime=time.mktime):
    """Next time the clock shows hour:minute. Without am/pm, the sooner of the two."""
    lt = localtime(now)
    base = [lt.tm_year, lt.tm_mon, lt.tm_mday + (1 if tomorrow else 0), 0, 0, 0, 0, 0, -1]

    def at(h):
        b = list(base)
        b[3], b[4] = h, minute
        return mktime(tuple(b))
    if part == "am":
        hours = [hour % 12]
    elif part == "pm":
        hours = [hour % 12 + 12]
    elif hour > 12:
        hours = [hour]
    else:
        hours = [hour % 12, hour % 12 + 12]
    times = sorted(at(h) for h in hours)
    if tomorrow:
        return times[0] if part or hour > 12 or len(times) == 1 else _daytime_first(times)
    for t in times:
        if t > now + 30:
            return t
    b = list(base)                       # all passed today: the first one tomorrow
    b[2] += 1
    b[3], b[4] = hours[0], minute
    return mktime(tuple(b))


def _daytime_first(times):
    """'tomorrow at 7' means 7 in the morning more often than 7 at night."""
    return times[0]


def _part_of(text):
    m = _PART_EN.search(text)
    if not m:
        return None
    w = m.group(1)
    if "morning" in w:
        return "am"
    if "noon" in w and "after" not in w:
        return "noon"
    if "midnight" in w:
        return "midnight"
    return "pm"


def parse_when(text, now, localtime=time.localtime, mktime=time.mktime):
    """(due epoch or None, repeat, spans of the words used) for a spoken time."""
    t = text.lower()
    spans = []
    repeat = "daily" if _DAILY.search(t) else "none"
    if repeat == "daily":
        spans.append(_DAILY.search(t).span())
    m = _REL.search(t)
    if m:
        spans.append(m.span())
        whole = m.group(1)
        if whole == "half an hour":
            secs = 1800
        elif whole == "an hour and a half":
            secs = 5400
        elif whole == "a quarter of an hour":
            secs = 900
        else:
            n = _num(m.group(2)) or 1
            unit = m.group(3)
            secs = n * (3600 if unit.startswith("h") else 1 if unit.startswith("s") else 60)
            if "and a half" in whole:
                secs += 1800 if unit.startswith("h") else 30
        return now + secs, "none", spans
    m = _REL_HI.search(t)
    if m:
        spans.append(m.span())
        n = _num(m.group(1)) or 1
        unit = m.group(2)
        return now + n * (3600 if unit.startswith("gh") else 1 if unit.startswith("s") else 60), "none", spans
    m = _HALF_HI.search(t)
    if m:
        spans.append(m.span())
        return now + 1800, "none", spans
    tomorrow = bool(_TOMORROW.search(t))
    if tomorrow:
        spans.append(_TOMORROW.search(t).span())
    hour = minute = part = None
    m = _BAJE.search(t)
    if m:
        spans.append(m.span())
        hour, minute = _num(m.group(2)), int(m.group(3) or 0)
        p = m.group(1)
        part = {"subah": "am", "sawere": "am", "savere": "am"}.get(p, "pm" if p else None)
        if p == "raat" and hour == 12:
            part = "am"
    else:
        m = _AT.search(t) or _BARE.search(t)
        if m and m.re is _AT:
            hour, minute, suffix = _num(m.group(1)), int(m.group(2) or 0), (m.group(3) or "")
        elif m:
            hour, minute, suffix = int(m.group(1)), int(m.group(2) or 0), (m.group(3) or "")
        if m:
            spans.append(m.span())
            s = suffix.replace(".", "").replace(" ", "")
            part = "am" if s == "am" else "pm" if s == "pm" else None
    pm = _part_of(t)
    if pm is not None:
        spans.append(_PART_EN.search(t).span())
    if hour is None:
        if pm == "noon":
            hour, minute, part = 12, 0, "pm"
        elif pm == "midnight":
            hour, minute, part = 0, 0, "am"
        else:
            return None, repeat, spans
    if part is None and pm in ("am", "pm"):
        part = pm
    if hour is None or hour > 23 or minute > 59:
        return None, repeat, spans
    if hour > 12:
        part = None
    if pm == "pm" and hour == 12 and part is None:
        part = "pm"
    return _next_clock(now, hour, minute, part, tomorrow, localtime, mktime), repeat, spans


_FILLER = re.compile(r"^(?:to|that|i need to|i have to|i should|about|for|ki|ke|ka|se|mujhe|muje|please|"
                     r"and|then)\s+|\s+(?:please|ki|ke|ka|ko|yaad|ok|okay)$")


def you(task):
    """'take my medicine' -> 'take your medicine' (it is said back to the user)."""
    rep = {"my": "your", "mine": "yours", "i": "you", "me": "you", "myself": "yourself", "i'm": "you're",
           "am": "are"}
    return " ".join(rep.get(w, w) for w in task.split())


def parse(text, now, localtime=time.localtime, mktime=time.mktime):
    """A Request for 'remind me ...', or None when this is not a reminder request."""
    if not is_reminder_request(text):
        return None
    t = re.sub(r"\s+", " ", romanise(text or "").lower().replace("’", "'")).strip(" .!?,।")
    due, repeat, spans = parse_when(t, now, localtime, mktime)
    task = t
    for a, b in sorted(spans, reverse=True):
        task = task[:a] + " " + task[b:]
    task = _LEAD.sub("", task)
    task = REMIND.sub(" ", task)
    task = re.sub(r"\b(?:at|in|on|by|ko|baje|me|mein)\s*$", "", task.strip())
    task = re.sub(r"[,.!?।]", " ", task)
    task = re.sub(r"\s+", " ", task).strip()
    for _ in range(4):
        new = _FILLER.sub("", task).strip()
        if new == task:
            break
        task = new
    task = re.sub(r"^(?:at|in|to|on)\s+|\s+(?:at|in|to|on)$", "", task).strip()
    return Request(task=you(task), due=due, repeat=repeat)


def say_time(ts, now, localtime=time.localtime):
    """'9 PM', '9:30 AM tomorrow', 'in 10 minutes'."""
    if ts - now < 3600 and ts > now:
        mins = max(1, int(round((ts - now) / 60)))
        return f"in {mins} minute{'s' if mins != 1 else ''}"
    lt, ln = localtime(ts), localtime(now)
    h = lt.tm_hour % 12 or 12
    clock = f"{h}{':%02d' % lt.tm_min if lt.tm_min else ''} {'AM' if lt.tm_hour < 12 else 'PM'}"
    if (lt.tm_year, lt.tm_yday) == (ln.tm_year, ln.tm_yday):
        return f"at {clock}"
    nxt = localtime(now + 86400)
    if (lt.tm_year, lt.tm_yday) == (nxt.tm_year, nxt.tm_yday):
        return f"tomorrow at {clock}"
    return time.strftime("on %A", lt) + f" at {clock}"


def clock_words(ts, localtime=time.localtime):
    lt = localtime(ts)
    h = lt.tm_hour % 12 or 12
    return f"{h}{':%02d' % lt.tm_min if lt.tm_min else ''} {'AM' if lt.tm_hour < 12 else 'PM'}"
