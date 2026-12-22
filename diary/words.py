"""diary/words.py - the diary's English sentences.

Every sentence has one fixed shape (diary/hindi.py turns each shape into Hindi), starts with
the time when it is about one moment, and never guesses: a payment SENSE only saw opened on
the phone is said as opened, not as paid; a reminder that rang without an answer is not "taken".
"""

import re
import time

try:
    from upi.link import rupees as _rupees, spoken_vpa
except Exception:  # noqa: BLE001  (upi/ missing: plain numbers)
    _rupees, spoken_vpa = None, None


def clock(ts, localtime=time.localtime):
    lt = localtime(ts)
    h = lt.tm_hour % 12 or 12
    return f"{h}{':%02d' % lt.tm_min if lt.tm_min else ''} {'AM' if lt.tm_hour < 12 else 'PM'}"


def rupees(amount):
    """'250.00' -> '250 rupees' (as upi/ says it)."""
    if _rupees is not None:
        return _rupees(amount)
    v = float(amount)
    r, p = int(v), int(round((v - int(v)) * 100))
    out = f"{r:,} rupee{'s' if r != 1 else ''}" if r else ""
    return (out + (" " if out and p else "") + (f"{p} paise" if p else "")).strip()


def party(p):
    if not p:
        return None
    return spoken_vpa(p) if ("@" in p and spoken_vpa is not None) else p


# "take your medicine" -> "took your medicine". Only verbs listed here are changed; any
# other task is said as "you marked done: <task>", never with a made-up word.
IRREGULAR = {"take": "took", "drink": "drank", "eat": "ate", "have": "had", "go": "went", "do": "did",
             "give": "gave", "buy": "bought", "pay": "paid", "feed": "fed", "put": "put", "get": "got",
             "make": "made", "read": "read", "send": "sent", "bring": "brought", "meet": "met", "sleep": "slept",
             "wear": "wore", "write": "wrote", "sweep": "swept", "shut": "shut", "set": "set", "keep": "kept",
             "leave": "left", "run": "ran", "swim": "swam", "sing": "sang", "pray": "prayed"}
REGULAR = {"call", "check", "lock", "water", "charge", "stretch", "walk", "clean", "wash", "cook", "finish",
           "turn", "switch", "open", "close", "start", "visit", "exercise", "practise", "practice", "phone",
           "text", "message", "collect", "order", "book", "pick", "fill", "measure", "change", "apply", "use",
           "boil", "rest", "brush", "study", "watch", "listen", "join", "unlock", "pack", "prepare", "test",
           "inject", "bathe", "shave", "comb", "recharge", "return", "submit", "renew", "remind", "ask",
           "help", "plan", "copy", "dry", "fry", "empty", "tidy", "carry", "hurry", "worry"}
PAST = dict(IRREGULAR)
for _v in REGULAR:
    if _v.endswith("e"):
        PAST[_v] = _v + "d"
    elif re.search(r"[^aeiou]y$", _v):
        PAST[_v] = _v[:-1] + "ied"
    elif _v in ("plan", "shop", "stop", "drop", "jog", "mop"):
        PAST[_v] = _v + _v[-1] + "ed"
    else:
        PAST[_v] = _v + "ed"
BASE = {v: k for k, v in PAST.items() if k != v}

MEDICINE = re.compile(r"\b(?:medicines?|medication|meds|pills?|tablets?|capsules?|insulin|inhaler|eye ?drops?|syrup|"
                      r"dose|dawai|dawaai|davai|dawa|dava|goli|goliyan|दवाई|दवा|दवाइयाँ|गोली)\b", re.I)


def is_medicine(text):
    return bool(MEDICINE.search(text or ""))


def did(task):
    """'take your medicine' -> 'took your medicine', or None (not a verb we know)."""
    words = task.split()
    if not words:
        return None
    past = PAST.get(words[0].lower())
    return " ".join([past] + words[1:]) if past else None


def _you(task):
    """'take my medicine' (typed on the dashboard) -> 'take your medicine'."""
    rep = {"my": "your", "mine": "yours", "myself": "yourself", "me": "you"}
    return " ".join(rep.get(w.lower(), w) for w in task.split())


def _at(e, localtime):
    return f"At {clock(e['ts'], localtime)}, "


def sentence(e, localtime=time.localtime):
    """One entry -> one English sentence (with its full stop)."""
    k = e["kind"]
    at = _at(e, localtime)
    if k in ("done", "no_answer", "missed"):
        e = dict(e, task=_you(e["task"]))
    if k == "done":
        past = did(e["task"])
        return at + (f"you {past}." if past else f"you marked done: {e['task']}.")
    if k == "no_answer":
        return at + f"the reminder to {e['task']} got no answer."
    if k == "missed":
        return at + f"you missed the reminder to {e['task']}, because I was off."
    if k == "visit":
        return at + f"{e['name']} was here."
    if k == "regular":
        return f"From {clock(e['ts'], localtime)}, {e['name']} was here on and off."
    if k == "stranger":
        n = e["count"]
        return at + ("someone I didn't recognise was here." if n == 1 else f"{n} people I didn't recognise were here.")
    amt = rupees(e["amount"]) if e.get("amount") else None
    who = party(e.get("party"))
    if k == "paid":
        return at + f"you paid {amt}" + (f" to {who}." if who else ".")
    if k == "received":
        return at + f"you received {amt}" + (f" from {who}." if who else ".")
    if k == "refund":
        return at + f"you got a refund of {amt}" + (f" from {who}." if who else ".")
    if k == "failed":
        return at + f"a payment of {amt}" + (f" to {who}" if who else "") + " failed."
    if k == "request":
        return at + (f"{who} asked you for money" if who else "you got a request for money") \
            + (f", {amt}." if amt else ".")
    if k == "opened":
        what = f"a payment of {amt}" if amt else "a payment"
        return at + f"you opened {what}" + (f" to {who}" if who else "") + \
            " on your phone, but I got no message that it went through."
    if k == "sos":
        if e.get("source") == "dashboard":
            return at + "an emergency alert was raised from the dashboard."
        d = e.get("delivery")
        tail = (", and your guardian was told" if d in ("SENT", "PARTIAL")
                else ", but the alert could not be sent" if d in ("FAILED", "NOT_CONFIGURED") else "")
        return at + f"you asked for help{tail}."
    if k == "note":
        return at + ("your guardian noted: " if e.get("by") == "guardian" else "you noted: ") + e["text"] + "."
    return None


# ------------------------------------------------------------------ money in a day
AMOUNT_IN_NOTE = re.compile(
    r"(?:₹|rs\.?|inr|rupees?)\s?(\d[\d,]*(?:\.\d{1,2})?)|(\d[\d,]*(?:\.\d{1,2})?)\s?(?:₹|rs\.?\b|inr\b|rupees?\b|rupaye\b|"
    r"rupaiye\b|rupiya\b|रुपये|रुपए|/-)", re.I)
SPENT_NOTE = re.compile(r"\b(?:paid|pay|gave|give|spent|spend|bought|buy|diye|de diye|kharch|kharcha|kharche|"
                        r"diya|दिए|दिया|खर्च)\b", re.I)


def note_spend(text):
    """'paid 60 rupees to the milkman' -> 60.0; None if the note is not about paying."""
    if not SPENT_NOTE.search(text or ""):
        return None
    m = AMOUNT_IN_NOTE.search(text or "")
    if not m:
        return None
    try:
        v = float((m.group(1) or m.group(2)).replace(",", ""))
    except ValueError:
        return None
    return v if v > 0 else None


def spent(entries):
    """[(amount, entry)] for money that left the user: UPI 'paid' messages and notes like 'paid 60 rupees'."""
    out = []
    for e in entries:
        if e["kind"] == "paid" and e.get("amount"):
            out.append((float(e["amount"]), e))
        elif e["kind"] == "note":
            v = note_spend(e["text"])
            if v:
                out.append((v, e))
    return out


def money(v):
    return rupees(f"{v:.2f}")
