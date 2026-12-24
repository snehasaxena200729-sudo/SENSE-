"""upi/confirm.py - read a bank SMS or a UPI app notification about a payment.

    parse_message("Sent Rs.250.00 From HDFC Bank A/C *1234 To SHARMA STORES On 20/12/26 Ref 4356")
      -> Confirmation(kind="paid", amount="250.00", party="Sharma Stores")

kind is one of
    paid       money left the user's account ("debited", "sent", "paid")
    received   money came in ("credited", "received")
    refund     money came back ("refund", "reversed")
    failed     the payment did not go through ("failed", "declined")
    pending    the bank is still working on it (not paid yet, not failed)
    request    someone is ASKING for money (a collect request: a common scam)

Account numbers, balances and reference numbers are never said aloud and never
stored: only the kind, the amount and who it was to or from.

speak(c, expected) says it, and compares it with the code the user just scanned
("That matches the code you scanned." / "Careful: the code you scanned said 250
rupees, this message says 2,500 rupees.").
"""

import re
from dataclasses import dataclass

from .link import VPA_IN_TEXT, nice_name, rupees, spoken_vpa

_NUM = r"([0-9][0-9,]*(?:\.[0-9]{1,2})?)(?![0-9])"
_AMOUNT = re.compile(r"(?:₹|\brs\.?:?|\binr\b:?|\bरु\.?|रुपये|रुपए)\s*" + _NUM +
                     r"|(?<![\w.,])" + _NUM + r"\s*(?:rupees?|रुपये|रुपए|रु)(?!\w)"
                     # SBI writes no currency: "A/C X1234 debited by 250.0 on date 20Dec26"
                     r"|\b(?:debited|credited) (?:by|with|for) " + _NUM, re.I)
_BALANCE = re.compile(r"(?:\b(?:bal(?:ance)?|limit|avl|avbl|available|outstanding)\b)[^;!\n]{0,25}$", re.I)
_OTP = re.compile(r"\botp\b|one[ -]time password|verification code", re.I)
# "Never share your OTP": a warning under a real message, not an OTP message.
_OTP_WARNING = re.compile(r"(?:\b(?:never|do not|don'?t|please do not|no one|nobody|bank (?:never|does not|will never))\b)[^.!0-9]{0,60}"
                          r"\b(?:otp|one[ -]time password)\b[^.!0-9]{0,40}(?:[.!]|$)", re.I)
_VERBS = r"(?:debited|credited|deducted|paid|sent|transferred|refunded|reversed|received|processed|deposited)"
# Not happened yet: "will be debited on 25-12", "to be credited in 2 days".
_FUTURE = re.compile(r"\b(?:will|shall|would|may|to|can|might)(?: also)?(?: be)?(?: automatically)?(?: auto)?[ -]" + _VERBS + r"\b", re.I)
_NOT_DONE = re.compile(r"\b(?:not|never|no)(?: (?:yet|been))? (?:debited|deducted|sent|paid|transferred)\b|\bno money (?:was|has been)\b", re.I)
_PENDING = re.compile(r"\b(?:is|are|still|payment|transaction|status:?) (?:pending|processing|in progress|on hold)\b|"
                      r"\bpending\b[^.]{0,30}\b(?:payment|transaction|bank)\b|\b(?:being|under) process(?:ed|ing)?\b", re.I)
_FAILED = re.compile(r"\b(?:fail(?:ed|ure)?|declined|unsuccessful|rejected|not (?:been )?(?:processed|completed|successful)|"
                     r"could not be (?:completed|processed))\b", re.I)
_REFUND = re.compile(r"\b(?:refund(?:ed)?|reversed|reversal)\b", re.I)
_REQUEST = re.compile(r"\b(?:has requested|requested (?:money|rs|inr|₹)|(?:is|are) (?:requesting|asking)|collect request|"
                      r"payment request|money request|requests? (?:you )?(?:(?:for|of) )?(?:rs|inr|₹|money)|"
                      r"requesting (?:rs|inr|₹|money)|requested? (?:of|for) (?:rs|inr|₹)|asking for (?:rs|inr|₹|money)|"
                      r"asks? (?:you )?for (?:rs|inr|₹|money)|wants (?:rs|inr|₹|money))"
                      r"|\brequested\s*₹|\brequests?\s*₹|\basking for\s*₹|^\W*(?:please )?approve\b|"
                      r"\bapprove (?:the |this )?(?:payment|collect|request|mandate)\b", re.I)
# "Ram paid you ₹500": money in, though the verb is "paid".
_TO_YOU = re.compile(r"\b(?:paid|sent|transferred|gave) (?:₹ ?|rs\.? ?|inr ?)?(?:[0-9][0-9,.]* )?(?:to )?you\b(?! (?:paid|sent))"
                     r"|^(?!.*\bfrom (?:your )?(?:a/?c|acct|account|bank|savings|wallet)\b).*\b(?:paid|sent|transferred) (?:in)?to your (?:account|a/?c|bank|wallet)\b", re.I)
_YOU_FROM = re.compile(r"^(?:[a-z ]{0,15}: ?)?([A-Za-z0-9][A-Za-z0-9@&'._ -]{1,40}?) (?:has |have |just )?(?:paid|sent|transferred)\b", re.I)
_DEBIT = re.compile(r"\b(?:debited|debit(?:ed)? (?:by|with|for)|sent|paid|spent|transferred|withdrawn|you paid|payment of)\b|\bdr\.?(?=\s)|डेबिट", re.I)
_CREDIT = re.compile(r"\b(?:credited|received|deposited|added to)\b|\bcr\.?(?=\s)|क्रेडिट|जमा", re.I)
_END = (r"(?=\s+(?:in (?:your|a/?c|the)|on|ref(?:no)?|upi|via|using|for|at|from|dated|avl|avbl|bal|txn|trxn|imps|not you|is|was|has|"
        r"successful(?:ly)?|success|declined|failed|done|completed?|credited|debited|received|your)\b"
        r"|\s*[(,;:!\n|]|(?<!\bdr)(?<!\bst)(?<!\bmr)(?<!\bms)(?<!\bmrs)(?<!\bsmt)(?<!\bsh)\.(?:\s|$)|\s+-|\s*$)")
_NAME = r"([A-Za-z0-9][A-Za-z0-9@&'._ -]{1,40}?)"
_UPI_PATH = re.compile(r"\bupi/(?:p2[ma]/)?\d{6,}/" + _NAME + r"(?=/|" + _END[3:], re.I)  # "UPI/P2M/4356.../RAMESH TEA"
_TO = [re.compile(r"\bto\s+vpa\s+" + _NAME + _END, re.I), _UPI_PATH,
       re.compile(r"\byou (?:have )?paid " + _NAME + r"(?=\s*(?:₹|\brs\b|\binr\b))", re.I),    # "You paid Sharma Stores ₹250"
       re.compile(r"\btowards\s+(?!upi/)" + _NAME + _END, re.I),
       re.compile(r"\b(?:paid|sent|transferred|trf|payment)\s+(?:of\s+\S+\s+)?to\s+" + _NAME + _END, re.I),
       re.compile(r"\bto\s+" + _NAME + _END, re.I),
       re.compile(r";\s*" + _NAME + r"\s+credited\b", re.I)]
_FROM = [re.compile(r"\bby\s+vpa\s+" + _NAME + _END, re.I), _UPI_PATH,
         re.compile(r"\b(?:received|credited)\b.*?\bfrom\s+" + _NAME + _END, re.I),
         re.compile(r"\bby\s+" + _NAME + _END, re.I),
         re.compile(r"\bfrom\s+" + _NAME + _END, re.I)]
_REQ_FROM = [re.compile(r"^\s*(?:[a-z ]{2,15}:\s*)?" + _NAME + r"\s+(?:has requested|is requesting|is asking|requests|asks|wants)\b", re.I),
             re.compile(r"\bapprove\b.*?\bto\s+" + _NAME + _END, re.I),
             re.compile(r"\b(?:request(?:ed)?\s+(?:of\s+\S+\s+)?)?from\s+" + _NAME + _END, re.I)]
_NOT_A_PARTY = re.compile(r"^(?:a/?c|acct|account|your|you|card|the|merchant|beneficiary)$|^(?:xx|\*|you\b)|^your (?:upi|bank|linked|a/?c|savings)\b|\b(?:a/c|acct|account|bank a/c|wallet)\b"
                          r"|\b(?:credit|debit|atm) card\b|\bcard\b(?=\s*(?:$|no\b|ending|x+\d|\*|\d))"
                          r"|^(?:rs|inr)\b[\s.:]*\d"
                          r"|^\W*$|^\d+$|^\+?\d{6,}|^(?:mob|mobile|net|internet) ?b(?:an)?k", re.I)


@dataclass
class Confirmation:
    kind: str
    amount: str = ""
    party: str = ""        # shop / person name or UPI ID, as said


def _amount(text):
    """The payment's amount: the first one that isn't a balance or a limit."""
    for m in _AMOUNT.finditer(text):
        since = text[:m.start()]
        cut = max(since.rfind(". ") + 1, 0)         # a balance in the sentence before is its own business
        if _BALANCE.search(since[cut:]):
            continue
        v = next(g for g in m.groups() if g).replace(",", "")
        if float(v) > 0:
            return f"{float(v):.2f}"
    return ""


def _tidy(name):
    name = re.sub(r"\s+", " ", name).strip(" .-'")
    if "@" in name:                          # before the next check: "9876543210@ybl" starts with a number
        m = VPA_IN_TEXT.search(name)
        return m.group(0).lower() if m else ""
    if not name or _NOT_A_PARTY.search(name):
        return ""
    return nice_name(name)                   # "SHARMA STORES" -> "Sharma Stores"


def _party(text, patterns):
    for rx in patterns:
        for m in rx.finditer(text):
            name = _tidy(m.group(1))
            if name:
                return name
    return ""


def parse_message(text):
    """A payment SMS / notification -> Confirmation, or None (not about a payment, or an OTP)."""
    t = re.sub(r"\s+", " ", (text or "").replace("\r", " ")).strip()
    if not t or len(t) > 1000 or _OTP.search(_OTP_WARNING.sub(" ", t)):
        return None
    amount = _amount(t)
    if _REQUEST.search(t):
        return Confirmation("request", amount, _party(t, _REQ_FROM))
    if not amount:
        return None
    if _FAILED.search(t) or _NOT_DONE.search(t):
        return Confirmation("failed", amount, _party(t, _TO))
    if _PENDING.search(t):
        return Confirmation("pending", amount, _party(t, _TO))
    done = _FUTURE.sub(" ", t)          # only what has already happened counts from here
    if _REFUND.search(done):
        return Confirmation("refund", amount, _party(t, _FROM))
    if _TO_YOU.search(done):
        m = _YOU_FROM.search(t)
        return Confirmation("received", amount, (_tidy(m.group(1)) if m else "") or _party(t, _FROM))
    debit = _DEBIT.search(done)
    credit = _CREDIT.search(done)
    # "Acct XX12 debited ...; SHARMA STORES credited": a debit with the shop named before "credited".
    if debit and (not credit or debit.start() < credit.start() or re.search(r";\s*\S.*credited", t)):
        return Confirmation("paid", amount, _party(t, _TO))
    if credit:
        return Confirmation("received", amount, _party(t, _FROM))
    return None


def _letters(s):
    return re.sub(r"[^a-z0-9]", "", (s or "").lower())


def same_party(party, payment):
    """Does the message's name / UPI ID fit the scanned code? None = can't tell (no name in one of them)."""
    if not party or payment is None:
        return None
    p = party.lower()
    if "@" in p:
        return p == payment.vpa.lower()
    a, names = _letters(p), [_letters(payment.name), _letters(payment.vpa.split("@")[0])]
    names = [n for n in names if len(n) >= 3]
    if not a or not names:
        return None
    return any(a in n or n in a for n in names) or None   # no overlap: unknown (banks shorten names)


def _said_party(party):
    return spoken_vpa(party) if "@" in party else party


def speak(c, expected=None):
    """The sentence for a Confirmation; `expected` is the Payment the user just scanned (or None)."""
    amt = rupees(c.amount) if c.amount else "money"
    if c.kind == "request":
        who = f" from {_said_party(c.party)}" if c.party else ""
        return (f"Careful. This is a request for {amt}{who}, not money coming to you. "
                "If you enter your PIN, the money leaves your account. Only approve it if you meant to pay.")
    if c.kind == "failed":
        return f"The payment of {amt}" + (f" to {_said_party(c.party)}" if c.party else "") + \
            " failed. If any money left your account, the bank sends it back. Check your UPI app before trying again."
    if c.kind == "pending":
        return f"The payment of {amt}" + (f" to {_said_party(c.party)}" if c.party else "") + \
            " is still pending. Don't pay again yet. Check your UPI app in a few minutes."
    if c.kind == "refund":
        return f"{amt} refunded" + (f" from {_said_party(c.party)}" if c.party else "") + "."
    if c.kind == "received":
        return f"{amt} received" + (f" from {_said_party(c.party)}" if c.party else "") + "."
    out = f"{amt} paid" + (f" to {_said_party(c.party)}" if c.party else "") + "."
    if expected is not None:
        if expected.amount and c.amount and expected.amount != c.amount:
            out += f" Careful: the code you scanned said {rupees(expected.amount)}, this message says {amt}."
        elif same_party(c.party, expected) is False:
            who = nice_name(expected.name) or spoken_vpa(expected.vpa)
            out += f" Careful: the code you scanned was for {who}, not {_said_party(c.party)}."
        elif same_party(c.party, expected) or (not c.party and expected.amount and expected.amount == c.amount):
            out += " That matches the code you scanned."
        elif expected.amount and expected.amount == c.amount:     # banks often write another name, so: said, not alarmed
            out += (f" The amount matches the code you scanned. The code said "
                    f"{nice_name(expected.name) or spoken_vpa(expected.vpa)}.")
    return out
