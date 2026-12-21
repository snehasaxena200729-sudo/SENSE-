"""Daily memory diary: "Tell me about my day" / "How was my day?" / "Aaj kya kya hua?".

SENSE already writes down, for its own reasons, most of what matters in a day: reminders
the user said "done" to (reminder_log), people it recognised by face (events), unfamiliar
people (unknown_people), payment messages from the phone (upi_confirmations), payments
opened on the phone (upi_handoffs), emergency alerts (sos_alerts). The diary reads those
(diary/collect.py) and says them in time order, six sentences at a time:

    "Here is your day so far. At 9 AM, you took your medicine. At 11 AM, you noted: you
     paid 60 rupees to the milkman. At 1 PM, you paid 250 rupees to Sharma Stores. At 4 PM,
     Riya was here. Altogether, you paid 310 rupees today."

It also answers two questions people ask most: "Did I take my medicine?" and "How much did
I spend today?", keeps notes ("note that I paid the milkman 60 rupees", "diary mein likho
..."), and, when turned on ("tell me about my day every night at 9"), says the day once in
the evening by itself, only when SENSE is silent and nothing is unsafe.

Rules
  * It never guesses. A reminder that rang without an answer is "got no answer", not "taken".
    A payment opened on the phone with no bank message is "no message that it went through".
  * It only reads what other parts keep; it writes its own notes and settings only.
  * Everything runs on the main thread, in well under a millisecond per frame.
"""

import re
import time

from . import collect, store
from . import words as W

CHUNK = 6                    # sentences said at a time; "tell me more" for the rest
MORE_WINDOW_S = 180.0        # "tell me more" works this long after the diary was read
ASK_NOTE_S = 60.0            # "What should I write in your diary?" waits this long
NIGHT_LATE_S = 3 * 3600      # the nightly diary is still said up to 3 hours after its time
NIGHT_SKIP_IF_ASKED_S = 3600  # asked for the diary within the hour before: not said again
CHECK_EVERY_S = 20.0         # how often tick() looks at the clock and the settings
EARLIEST_NIGHT = 17 * 60     # the nightly diary can be set between 5 PM ...
LATEST_NIGHT = 23 * 60 + 59  # ... and 11:59 PM


def _clean(text):
    t = (text or "").lower().replace("’", "'").replace("‘", "'")
    t = re.sub(r"[“”\"«»]", " ", t)
    t = re.sub(r"[^\w':,₹/\-. \u0900-\u097f]+", " ", t)
    t = re.sub(r"\s+", " ", t).strip(" .,!?।")
    t = re.sub(r"^(?:(?:hey|ok|okay|hi) )?sense[, ]+", "", t)
    t = re.sub(r"(?:[, ]+(?:please|pls|plz|zara))+$", "", t)
    t = re.sub(r"^(?:(?:please|pls|can you|could you|will you|would you|zara)[, ]+)+", "", t)
    return t.strip(" ,")


# ------------------------------------------------------------------ what was said
_YESTERDAY = re.compile(r"\byesterday\b|\bkal\b|\bकल\b|\blast night\b")
_TODAY = re.compile(r"\btoday\b|\baaj\b|\baj\b|\bआज\b")

SUMMARY = [re.compile(p) for p in (
    r"\b(?:tell me (?:about|how)|how (?:was|is|did|has been|went)|how's|summari[sz]e|summary (?:of|for)|"
    r"recap(?: of)?|review|describe|go through|run through) (?:my |the |all of |all |about )?"
    r"(?:day|today|yesterday|whole day|entire day|evening)\b",
    r"\btell me how (?:my day|today|yesterday|the day) (?:was|went|has been)\b",
    r"\bhow did (?:my day|today|yesterday|the day) go\b",
    r"^what (?:did|have) i (?:do|done|been doing|been up to)(?: all day| today| yesterday| this morning| this evening)?$",
    r"^what all did i do(?: today| yesterday)?$",
    r"\bwhat (?:all |else )?(?:happened|went on|did i miss) (?:today|yesterday|during the day|in my day)\b",
    r"\bwhat (?:all )?happened (?:to me )?(?:today|yesterday)\b",
    r"\b(?:read|open|play|check|show|tell me|say|what'?s in|what is in) (?:me )?(?:my |the |today'?s |yesterday'?s )"
    r"(?:daily )?(?:diary|journal)\b",
    r"^(?:my |the |today'?s |yesterday'?s )?(?:daily )?(?:diary|journal)(?: for (?:today|yesterday)| please| today| yesterday)?$",
    r"\b(?:daily|day'?s|end of (?:the )?day|today'?s|yesterday'?s) (?:summary|recap|report|roundup|wrap up|diary)\b",
    r"\b(?:summary|recap|report|roundup) (?:of|for) (?:my |the )?(?:day|today|yesterday)\b",
    # Hinglish (Roman, as Whisper writes it)
    r"\b(?:aaj|aj|kal) (?:kya kya|kya|kya kuch|kya sab) hua\b",
    r"\b(?:aaj|aj|kal) (?:maine|mene|main ne) (?:kya kya|kya) kiya\b",
    r"\b(?:mera|aaj ka|aj ka|kal ka) din kaisa (?:raha|rha|tha|gaya|gya|hai|bita|beeta)\b",
    r"\b(?:din|aaj|kal) ka (?:haal|hal|hisaab|hisab) (?:batao|sunao|bataiye|sunaiye|bolo)\b",
    r"\b(?:meri|aaj ki|aj ki|kal ki) (?:diary|dairy|dayari|dayri)(?: (?:sunao|padho|batao|sunaiye|padhiye|bolo))?$",
    # Hindi (Devanagari)
    r"(?:आज|कल) (?:क्या क्या|क्या) हुआ",
    r"(?:आज|कल) (?:मैंने|मैने) (?:क्या क्या|क्या) किया",
    r"(?:मेरा|आज का|कल का) दिन कैसा",
    r"(?:दिन|आज|कल) का (?:हाल|हिसाब)",
    r"(?:मेरी|आज की|कल की) डायरी",
)]
MEDICINE_Q = [re.compile(p) for p in (
    r"\b(?:did|have|had|has) i (?:take|taken|took|have|had|eat|eaten|ate|used|use)(?: (?:my|the|all my|all the|today'?s|"
    r"yesterday'?s|morning|evening|night))*(?: [a-z]+){0,2}? (?:medicines?|medication|meds|pills?|tablets?|insulin|dose|"
    r"capsules?|inhaler|syrup|eye ?drops?)\b",
    r"\b(?:is|was|are|were) my (?:[a-z]+ )?(?:medicines?|medication|meds|pills?|tablets?|dose) (?:taken|done)\b",
    r"^(?:my )?(?:medicines?|medication|meds|pills?|tablets?) (?:taken|done)(?: today| yesterday)?$",
    r"\b(?:kya )?(?:maine|mene|main ne)(?: aaj| kal)? (?:dawai|dawaai|davai|dawa|dava|goli|medicine|tablet)(?: [a-z]+)?"
    r" (?:li|le li|leli|kha li|khayi|khai|liya|le liya|khaa li)\b",
    r"\b(?:dawai|dawaai|davai|dawa|dava|goli|medicine|tablet) (?:li|le li|leli|kha li|khayi|liya|le liya) (?:kya|ki nahi|ya nahi|hai kya|na)\b",
    r"(?:मैंने|मैने)(?: आज| कल)? (?:दवाई|दवा|गोली)(?: \S+)? (?:ली|ले ली|खा ली|खाई)",
    r"(?:दवाई|दवा|गोली) (?:ली|ले ली|खा ली) (?:क्या|कि नहीं|या नहीं)",
)]
SPEND_Q = [re.compile(p) for p in (
    r"\bhow much (?:money )?(?:did|have|had) i (?:spend|spent|pay|paid|give|given|used)\b",
    r"\bhow much (?:money )?(?:i )?(?:spent|paid)\b",
    r"\bhow much (?:money )?(?:went|have i gone through|did i use)\b",
    r"\b(?:what|which|any) payments?(?: did i make| have i made| i made| were made)?(?: today| yesterday)\b",
    r"\b(?:my|today'?s|yesterday'?s) (?:payments|spending|expenses|expenditure)\b",
    r"\bwho (?:did|have) i (?:pay|paid)(?: today| yesterday)?$",
    r"\bwhat did i (?:spend|pay)(?: money)? on\b",
    r"\b(?:aaj|aj|kal)(?: maine| mene)? kitne (?:paise|rupaye|rupay|rupees) (?:diye|kharch|kharche|gaye|lage|de diye)\b",
    r"\bkitna (?:kharch|kharcha|kharchaa) (?:hua|kiya|ho gaya)\b",
    r"\bkitne (?:paise|rupaye) (?:kharch|kharche) (?:hue|kiye|ho gaye)\b",
    r"कितने (?:पैसे|रुपये) (?:खर्च|दिए|गए|लगे)",
    r"कितना खर्च",
)]

_NOTE_RX = [re.compile(p) for p in (
    r"^(?:please |can you |could you )?(?:add|put|write|note|save|record|keep)(?: this| it)?(?: down)? (?:to|in|into|on) "
    r"(?:my |the )?(?:diary|dairy|journal)(?: that)?[:,]? (?P<t>.+)$",
    r"^(?:please |can you |could you )?(?:add|put|write|note|save|record)(?: down)? (?P<t>.+?) (?:to|in|into|on) "
    r"(?:my |the )?(?:diary|dairy|journal)$",
    r"^(?:please )?(?:diary note|diary entry|dear diary|new diary note|note for my diary)[:,]? (?P<t>.+)$",
    r"^(?:please |can you )?(?:make a note|take a note|make note|note down|write down|jot down)(?: of)?(?: that)?[:,]? (?P<t>.+)$",
    r"^(?:please )?note(?: that|:)[:,]? (?P<t>.+)$",
    r"^(?:diary|dairy|dayari|meri diary) (?:mein|me|main|men) (?:likho|likh lo|likh do|likhna|likhiye|likh dijiye)"
    r"(?: ki)?[:,]? (?P<t>.+)$",
    r"^(?P<t>.+?) (?:diary|dairy|dayari) (?:mein|me|main|men) (?:likho|likh lo|likh do|likhna|likhiye|likh dijiye)$",
    r"^(?:likh lo|likh do|note karo|note kar lo)(?: ki)?[:,]? (?P<t>.+)$",
    r"^डायरी में (?:लिखो|लिख लो|लिख दो|लिखिए|लिखना)(?: कि)?[:,]? (?P<t>.+)$",
    r"^(?P<t>.+?) डायरी में (?:लिखो|लिख लो|लिख दो|लिखिए|लिखना)$",
)]
_NOTE_ASK = re.compile(r"^(?:please |can you )?(?:add|write|make|take|put)(?: a| an)? (?:note|entry|something)?"
                       r"(?: (?:to|in|into) (?:my |the )?(?:diary|dairy|journal))?$|"
                       r"^(?:add to|write in|note in) (?:my |the )?(?:diary|dairy|journal)$|^(?:make|take) a note$|"
                       r"^diary (?:mein|me) likho$|^डायरी में लिखो$")
# The answer to "What should I write in your diary?" that is really a new command: not a note.
_COMMANDY = re.compile(r"^(?:where|what|who|when|how|which|why|is|are|can|could|find|take me|read|help|emergency|sos|"
                       r"remind|stop|cancel|scan|pay|this is|forget|rename|be quiet|speak|hindi mode|english mode|"
                       r"hinglish mode|kahan|kya|kaun|madad|bachao)\b")
_NEVER_MIND = re.compile(r"^(?:no|nothing|never ?mind|cancel|stop|forget it|leave it|kuch nahi|kuchh nahi|rehne do|"
                         r"कुछ नहीं|रहने दो)$")
_DELETE_NOTES = re.compile(r"^(?:please )?(?:delete|clear|erase|remove|forget|wipe)(?: all)?(?: of)? (?:my |the |today'?s )?"
                           r"(?:diary notes?|notes? (?:in|from) (?:my |the )?diary|diary|diary for today|notes)"
                           r"(?: for today| from today| today)?$")
_MORE = re.compile(r"^(?:tell me more|more|go on|continue|keep going|what else|and then|then what|anything else|"
                   r"more please|aur batao|aur bataiye|aage batao|aur kya|और बताओ|आगे बताओ)$")
_NIGHT = r"(?:every|each) (?:night|evening)|at night|nightly|every day at night|daily at night|roz raat|har raat|रोज़ रात|रोज रात|हर रात"
_NIGHT_ON = re.compile(r"(?:\b(?:tell|read|say|give)\b.{0,40}\b(?:day|diary|summary|recap)\b.{0,25}(?:" + _NIGHT + r"))|"
                       r"(?:(?:" + _NIGHT + r").{0,30}\b(?:tell|read|say|give)\b.{0,30}\b(?:day|diary|summary|recap)\b)|"
                       r"(?:\b(?:turn on|switch on|start|enable|set up|set)\b.{0,10}\b(?:the )?(?:nightly|night|evening|daily)"
                       r" (?:diary|summary|recap)\b)|"
                       r"(?:(?:" + _NIGHT + r").{0,25}\b(?:diary|din ka haal|haal|hisaab)\b.{0,12}\b(?:sunana|sunao|batana|batao|"
                       r"padhna|padho|bolna)\b)|(?:(?:रोज़ रात|रोज रात|हर रात).{0,20}(?:डायरी|हाल).{0,10}(?:सुनाना|सुनाओ|बताना))")
_NIGHT_OFF = re.compile(r"(?:\b(?:stop|turn off|switch off|disable|cancel|end|no more|don'?t|do not|never)\b.{0,25}"
                        r"(?:\b(?:nightly|night time|evening) (?:diary|summary|recap)\b|\b(?:diary|day|summary|recap)\b.{0,20}"
                        r"(?:" + _NIGHT + r")))|(?:(?:raat ko|roz raat|har raat).{0,20}\b(?:diary|haal)\b.{0,8}\bmat\b)|"
                        r"(?:(?:रात को|रोज़ रात|हर रात).{0,20}(?:डायरी|हाल).{0,8}मत)")
_NUMS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9,
         "ten": 10, "eleven": 11, "twelve": 12, "ek": 1, "do": 2, "teen": 3, "char": 4, "paanch": 5, "panch": 5,
         "chhe": 6, "chhah": 6, "saat": 7, "aath": 8, "nau": 9, "das": 10, "gyarah": 11, "barah": 12}
_H = r"(?P<h>\d{1,2}|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve)"
_AP = r"(?P<ap>a\.? ?m\.?|p\.? ?m\.?|o'?clock)"
_TIMES = [re.compile(r"\b(?:at|by|around|after) " + _H + r"(?:[:.](?P<m>\d{2}))?(?: ?" + _AP + r")?(?=[\s,]|$)"),
          re.compile(r"\b(?P<h>\d{1,2})(?:[:.](?P<m>\d{2}))? ?(?P<ap>a\.? ?m\.?|p\.? ?m\.?)(?=[\s,]|$)"),
          re.compile(r"(?:^|\s)(?P<h>\d{1,2}|" + "|".join(k for k in _NUMS if k not in ("do", "ek")) +
                     r")(?:[:.](?P<m>\d{2}))? (?:baje|बजे)")]
_TAKEN = re.compile(r"\b(?:took|taken|had|ate|li|le li|leli|kha li|khayi|liya|le liya)\b|ली|ले ली|खा ली|खाई")


def _matches(rxs, t):
    return any(r.search(t) for r in rxs)


def is_summary(t):
    return _matches(SUMMARY, t)


def _offset(t):
    """-1 for yesterday ('kal ... hua tha'), else 0 (today)."""
    return -1 if _YESTERDAY.search(t) and not _TODAY.search(t) else 0


def _night_time(t):
    """'... every night at 9' -> 21 * 60 (minutes after midnight); None = no time said;
    -1 = a time outside 5 PM to midnight."""
    m = None
    for rx in _TIMES:
        found = list(rx.finditer(t))
        if found:
            m = found[-1]        # the last time said is the time
            break
    if m is None:
        return None
    h = int(m["h"]) if m["h"].isdigit() else _NUMS[m["h"]]
    mins = int(m["m"] or 0)
    ap = ((m.groupdict().get("ap")) or "").replace(".", "").replace(" ", "")
    if h > 23 or mins > 59:
        return -1
    if ap.startswith("a"):
        h = 0 if h == 12 else h
    elif ap.startswith("p") or h < 12:
        h = h % 12 + 12 if h <= 12 else h
    v = h * 60 + mins
    return v if EARLIEST_NIGHT <= v <= LATEST_NIGHT else -1


def _hhmm(v):
    return f"{v // 60:02d}:{v % 60:02d}"


def _parse_hhmm(s):
    m = re.match(r"^([01]?\d|2[0-3]):([0-5]\d)$", str(s or ""))
    return int(m.group(1)) * 60 + int(m.group(2)) if m else None


def _say_clock(v):
    h, mins = divmod(v, 60)
    return f"{h % 12 or 12}{':%02d' % mins if mins else ''} {'AM' if h < 12 else 'PM'}"


def you(text):
    """'I paid my milkman' -> 'you paid your milkman' (a note is said back to the user)."""
    rep = {"i": "you", "me": "you", "my": "your", "mine": "yours", "myself": "yourself", "i'm": "you're",
           "i've": "you've", "i'll": "you'll", "i'd": "you'd"}
    out, prev = [], ""
    for w in text.split():
        lw = w.lower()
        out.append("are" if lw == "am" and prev == "i" else rep.get(lw, w))
        prev = lw
    return " ".join(out)


class Diary:
    def __init__(self, conn, clock=time.time, localtime=time.localtime, mktime=time.mktime):
        self.conn = conn
        self.clock, self.localtime, self.mktime = clock, localtime, mktime
        store.migrate(conn)
        self.pending = []            # sentences not said yet ("tell me more")
        self.pending_at = None
        self.asking_note = None      # time "What should I write in your diary?" was asked
        self.last_read = -1e9        # last time the user heard the diary (asked or nightly)
        self._checked = -1e9
        self._plan = None            # (nightly time today, date, end of today, already said)

    # ------------------------------------------------------------ reading a day
    def bounds(self, now, offset=0):
        return collect.day_bounds(now, offset, self.localtime, self.mktime)

    def entries(self, now, offset=0, until=None):
        start, end = self.bounds(now, offset)
        if until is not None:
            end = min(end, until)
        return collect.gather(self.conn, start, end)

    def sentences(self, entries):
        out = []
        for e in entries:
            if e["kind"] == "note" and e.get("by") != "guardian":
                e = dict(e, text=you(e["text"]))
            s = W.sentence(e, self.localtime)
            if s:
                out.append(s)
        return out

    def report(self, now, offset=0):
        """Everything about one day, for the dashboard and the tests."""
        es = self.entries(now, offset)
        lines = self.sentences(es)
        spent = W.spent(es)
        total = sum(v for v, _ in spent)
        return {"entries": es, "lines": lines, "spent": round(total, 2),
                "spoken": self.say_day(now, offset, es, chunked=False)}

    def _closing(self, es, offset):
        spent = W.spent(es)
        if len(spent) >= 2:
            return f"Altogether, you paid {W.money(sum(v for v, _ in spent))} {'yesterday' if offset else 'today'}."
        return None

    def say_day(self, now, offset=0, es=None, chunked=True, nightly=False):
        es = self.entries(now, offset) if es is None else es
        if not es:
            self.pending = []
            if offset:
                return "I have nothing in your diary for yesterday."
            return ("I have nothing in your diary for today yet. I write down reminders you finish, people I recognise, "
                    "payments, and notes you ask me to keep.")
        lines = self.sentences(es)
        closing = self._closing(es, offset)
        if closing:
            lines.append(closing)
        lt = self.localtime(now)
        head = ("Here is yesterday." if offset else
                "Good evening. Here is your day." if nightly else
                "Here is your day." if lt.tm_hour >= 21 else "Here is your day so far.")
        self.last_read = now
        if not chunked or len(lines) <= CHUNK + 1:
            self.pending = []
            return " ".join([head] + lines)
        self.pending, self.pending_at = lines[CHUNK:], now
        return " ".join([head] + lines[:CHUNK] + [self._more_hint()])

    def _more_hint(self):
        n = len(self.pending)
        return (f"There {'is' if n == 1 else 'are'} {n} more. Say: tell me more.")

    def _more(self, now):
        chunk, self.pending = self.pending[:CHUNK], self.pending[CHUNK:]
        self.pending_at = now
        self.last_read = now
        if len(self.pending) == 1:
            chunk, self.pending = chunk + self.pending, []
        return " ".join(chunk + ([self._more_hint()] if self.pending else ["That's all."]))

    # ------------------------------------------------------------ questions
    def medicine(self, now, offset=0):
        es = self.entries(now, offset)
        taken = [e for e in es if (e["kind"] == "done" and W.is_medicine(e["task"]))
                 or (e["kind"] == "note" and W.is_medicine(e["text"]) and _TAKEN.search(e["text"].lower()))]
        day = "yesterday" if offset else "today"
        if taken:
            return "Yes. " + " ".join(self.sentences(taken))
        not_taken = [e for e in es if e["kind"] in ("no_answer", "missed") and W.is_medicine(e["task"])]
        if not_taken:
            return f"I have no record that you took your medicine {day}. " + " ".join(self.sentences(not_taken))
        if not offset:
            due = self._medicine_later(now)
            if due:
                task, ts = due
                return f"Not yet. Your reminder to {task} is at {W.clock(ts, self.localtime)}."
        return (f"I have no record of medicine {day}. I only know when you say done to a medicine reminder, "
                f"or ask me to note it.")

    def _medicine_later(self, now):
        if not store.table_exists(self.conn, "reminders"):
            return None
        _, end = self.bounds(now)
        for task, due in self.conn.execute("SELECT task, due FROM reminders WHERE state = 'active' AND due > ? "
                                           "AND due < ? ORDER BY due", (now, end)):
            if W.is_medicine(task):
                return " ".join(task.split()), due
        return None

    def spending(self, now, offset=0):
        es = self.entries(now, offset)
        spent = W.spent(es)
        day = "yesterday" if offset else "today"
        if not spent:
            return f"I have no payments in your diary for {day}."
        lines = self.sentences([e for _, e in spent])
        if len(spent) == 1:
            return " ".join(lines)
        return f"Altogether, you paid {W.money(sum(v for v, _ in spent))} {day}. " + " ".join(lines[:CHUNK]) + \
            (f" And {len(lines) - CHUNK} more." if len(lines) > CHUNK else "")

    # ------------------------------------------------------------ notes
    def _add_note(self, text, now):
        clean = store.clean_note(re.sub(r"^(?:that|ki|कि)\s+", "", text.strip()))
        if clean in ("this", "it", "that", "something", "a note", "note", "yeh", "ye", "ise"):
            self.asking_note = now
            return "What should I write in your diary? Say for example: I paid the milkman 60 rupees."
        if not clean or _NEVER_MIND.match(clean):
            return "Okay, I didn't write anything." if clean else "What should I write in your diary?"
        store.add_note(self.conn, now, clean, "voice")
        return f"Okay, I wrote it in your diary: {you(clean)}."

    def add_note(self, text, now=None, source="guardian"):
        """A note from the dashboard (the guardian's words, said as 'your guardian noted: ...')."""
        now = self.clock() if now is None else now
        return store.add_note(self.conn, now, text, source)

    # ------------------------------------------------------------ nightly
    def nightly(self):
        on = store.get(self.conn, store.NIGHTLY_KEY, "off") == "on"
        v = _parse_hhmm(store.get(self.conn, store.TIME_KEY, store.DEFAULT_TIME))
        return on, (v if v is not None and EARLIEST_NIGHT <= v <= LATEST_NIGHT else _parse_hhmm(store.DEFAULT_TIME))

    def set_nightly(self, on, minutes=None):
        store.put(self.conn, store.NIGHTLY_KEY, "on" if on else "off")
        if minutes is not None:
            if not EARLIEST_NIGHT <= minutes <= LATEST_NIGHT:
                raise ValueError("time")
            store.put(self.conn, store.TIME_KEY, _hhmm(minutes))
        self._plan = None

    def _night_command(self, t):
        if _NIGHT_OFF.search(t):
            self.set_nightly(False)
            return "Okay, I won't read your diary at night."
        if _NIGHT_ON.search(t):
            v = _night_time(t)
            if v == -1:
                return "I can read your diary at night between 5 PM and midnight. Say for example: every night at 9 PM."
            self.set_nightly(True, v)
            _, v = self.nightly()
            return f"Okay. Every night at {_say_clock(v)}, I'll tell you about your day."
        return None

    def tick(self, now=None, can_speak=True, quiet=False):
        """Call every frame. The nightly diary to say now, or None. The settings are read
        every CHECK_EVERY_S (the dashboard may change them); the clock is compared every call."""
        now = self.clock() if now is None else now
        if not can_speak or quiet:
            return None
        if now - self._checked >= CHECK_EVERY_S or self._plan is None or now >= self._plan[2]:
            self._checked = now
            on, v = self.nightly()
            lt = self.localtime(now)
            day = f"{lt.tm_year:04d}-{lt.tm_mon:02d}-{lt.tm_mday:02d}"
            due = self.mktime((lt.tm_year, lt.tm_mon, lt.tm_mday, v // 60, v % 60, 0, 0, 0, -1))
            _, day_end = self.bounds(now)
            done = (not on) or store.get(self.conn, store.LAST_KEY) == day
            self._plan = (due, day, day_end, done)
        due, day, _, done = self._plan
        if done or now < due:
            return None
        store.put(self.conn, store.LAST_KEY, day)
        self._plan = (due, day, self._plan[2], True)
        if now - due > NIGHT_LATE_S or now - self.last_read <= NIGHT_SKIP_IF_ASKED_S:
            return None
        es = self.entries(now)
        if not es:
            return None
        print("📔 Nightly diary")
        return self.say_day(now, 0, es, nightly=True)

    # ------------------------------------------------------------ voice
    def handle(self, text, now=None):
        """The reply for a diary sentence, or None (not about the diary)."""
        now = self.clock() if now is None else now
        t = _clean(text)
        if not t:
            return None
        if self.asking_note is not None:
            asked, self.asking_note = self.asking_note, None
            if now - asked <= ASK_NOTE_S and not is_summary(t) and not _COMMANDY.match(t):
                if _NEVER_MIND.match(t):
                    return "Okay, I didn't write anything."
                return self._add_note(t, now)
        if self.pending and now - (self.pending_at or -1e9) <= MORE_WINDOW_S and _MORE.match(t):
            return self._more(now)
        night = self._night_command(t)
        if night:
            return night
        if _DELETE_NOTES.match(t):
            start, end = self.bounds(now)
            n = store.delete_notes(self.conn, start, end)
            return ("There are no diary notes today." if n == 0 else
                    "Okay, I deleted today's diary note." if n == 1 else f"Okay, I deleted today's {n} diary notes.")
        for rx in _NOTE_RX:
            m = rx.match(t)
            if m:
                return self._add_note(m.group("t"), now)
        if _NOTE_ASK.match(t):
            self.asking_note = now
            return "What should I write in your diary? Say for example: I paid the milkman 60 rupees."
        if _matches(MEDICINE_Q, t):
            return self.medicine(now, _offset(t))
        if _matches(SPEND_Q, t):
            return self.spending(now, _offset(t))
        if is_summary(t):
            return self.say_day(now, _offset(t))
        return None


class _Disabled:
    def handle(self, *a, **k):
        return None

    def tick(self, *a, **k):
        return None


def create(conn=None):
    """The diary on memory_db's connection; never raises (SENSE runs without it)."""
    try:
        if conn is None:
            import memory_db
            conn = memory_db._get_conn()
        d = Diary(conn)
        on, v = d.nightly()
        print(f"📔 Diary on (nightly: {'at ' + _say_clock(v) if on else 'off'}).")
        return d
    except Exception as e:  # noqa: BLE001
        print(f"📔 Diary off ({e!r})")
        return _Disabled()
