"""upi/confirm.py - read a bank SMS or a UPI app notification about a payment.

    parse_message("Sent Rs.250.00 From HDFC Bank A/C *1234 To SHARMA STORES On 20/12/26 Ref 4356")
      -> Confirmation(kind="paid", amount="250.00", party="Sharma Stores")

kind is one of
    paid       money left the user's account ("debited", "sent", "paid")
    received   money came in ("credited", "received")
    refund     money came back ("refund", "reversed")
    failed     the payment did not go through ("failed", "declined")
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

_AMOUNT = re.compile(r"(?:₹|\brs\.?:?|\binr\b:?)\s*([0-9][0-9,]*(?:\.[0-9]{1,2})?)", re.I)
_OTP = re.compile(r"\botp\b|one[ -]time password|verification code", re.I)
_FAILED = re.compile(r"\b(?:fail(?:ed|ure)?|declined|unsuccessful|not (?:been )?processed|could not be (?:completed|processed))\b", re.I)
_REFUND = re.compile(r"\b(?:refund(?:ed)?|reversed|reversal)\b", re.I)
_REQUEST = re.compile(r"\b(?:has requested|requested (?:money|rs|inr|₹)|is requesting|collect request|"
                      r"payment request|requesting (?:rs|inr|₹|money)|request(?:ed)? (?:of|for) (?:rs|inr|₹))", re.I)
_DEBIT = re.compile(r"\b(?:debited|debit(?:ed)? (?:by|with|for)|sent|paid|spent|transferred|withdrawn|you paid|payment of)\b|\bdr\.?(?=\s)", re.I)
_CREDIT = re.compile(r"\b(?:credited|received|deposited|added to)\b|\bcr\.?(?=\s)", re.I)
_END = (r"(?=\s+(?:on|ref|upi|via|using|for|at|from|dated|avl|avbl|bal|txn|trxn|imps|not you|is|was|has|"
        r"successful(?:ly)?|success|declined|failed|done|completed?|credited|debited|received|your)\b"
        r"|\s*[(,;:!\n|]|\.(?:\s|$)|\s+-|\s*$)")
_NAME = r"([A-Za-z0-9][A-Za-z0-9@&'._ -]{1,40}?)"
_UPI_PATH = re.compile(r"\bupi/(?:p2[ma]/)?\d{6,}/" + _NAME + r"(?=/|" + _END[3:], re.I)  # "UPI/P2M/4356.../RAMESH TEA"
_TO = [re.compile(r"\bto\s+vpa\s+" + _NAME + _END, re.I), _UPI_PATH,
       re.compile(r"\btowards\s+(?!upi/)" + _NAME + _END, re.I),
       re.compile(r"\b(?:paid|sent|transferred|trf|payment)\s+(?:of\s+\S+\s+)?to\s+" + _NAME + _END, re.I),
       re.compile(r"\bto\s+" + _NAME + _END, re.I),
       re.compile(r";\s*" + _NAME + r"\s+credited\b", re.I)]
_FROM = [re.compile(r"\bby\s+vpa\s+" + _NAME + _END, re.I), _UPI_PATH,
         re.compile(r"\b(?:received|credited)\b.*?\bfrom\s+" + _NAME + _END, re.I),
         re.compile(r"\bby\s+" + _NAME + _END, re.I),
         re.compile(r"\bfrom\s+" + _NAME + _END, re.I)]
_REQ_FROM = [re.compile(r"^\s*" + _NAME + r"\s+(?:has requested|is requesting)\b", re.I),
             re.compile(r"\b(?:request(?:ed)?\s+(?:of\s+\S+\s+)?)?from\s+" + _NAME + _END, re.I)]
_NOT_A_PARTY = re.compile(r"^(?:a/?c|acct|account|your|you|card|the|xx|\*)|\b(?:a/c|acct|account|bank a/c|wallet|card)\b"
                          r"|^\W*$|^\d+$|^\+?\d{6,}|^(?:mob|mobile|net|internet) ?b(?:an)?k", re.I)


@dataclass
class Confirmation:
    kind: str
    amount: str = ""
    party: str = ""        # shop / person name or UPI ID, as said

    def as_dict(self):
        return {"kind": self.kind, "amount": self.amount, "party": self.party}


def _amount(text):
    m = _AMOUNT.search(text)
    if not m:
        return ""
    v = m.group(1).replace(",", "")
    try:
        return f"{float(v):.2f}" if float(v) > 0 else ""
    except ValueError:
        return ""


def _tidy(name):
    name = re.sub(r"\s+", " ", name).strip(" .-'")
    if not name or _NOT_A_PARTY.search(name):
        return ""
    if "@" in name:
        m = VPA_IN_TEXT.search(name)
        return m.group(0).lower() if m else ""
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
    if not t or len(t) > 1000 or _OTP.search(t):
        return None
    amount = _amount(t)
    if _REQUEST.search(t):
        return Confirmation("request", amount, _party(t, _REQ_FROM))
    if not amount:
        return None
    if _FAILED.search(t):
        return Confirmation("failed", amount, _party(t, _TO))
    if _REFUND.search(t):
        return Confirmation("refund", amount, _party(t, _FROM))
    debit = _DEBIT.search(t)
    credit = _CREDIT.search(t)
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
            " failed. No money should have left. Check your UPI app before trying again."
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
        elif same_party(c.party, expected) or (expected.amount and expected.amount == c.amount):
            out += " That matches the code you scanned."
    return out
