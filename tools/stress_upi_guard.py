"""
tools/stress_upi_guard.py - 10,000 random cases for the UPI scam guard (upi/guard.py).

    python tools/stress_upi_guard.py            # 10,000 cases
    python tools/stress_upi_guard.py 2000 --seed 3

Each case builds a random household (trusted family and shops, months of past
payments) and a scanned code whose right answer is known:

  TRUSTED     a trusted payee's own code (any letter case)        -> known, not held
  REGULAR     a shop paid before, a usual amount                   -> known, not held
  NEW         an ordinary new shop or person (names that sound     -> new, no warning
              like scam words but aren't: "Food Court", "Bhim Singh")
  LOOKALIKE   a trusted / regular UPI ID with one or two letters   -> danger: lookalike
              changed (rn for m, 0 for o, a letter added, dropped,
              swapped, a dot, a faked bank)
  NAME        a trusted / regular name on a stranger's UPI ID      -> danger: impersonation
  SCAMWORD    "refund", "KYC", "customer care", "receive money"... -> danger: scam_words
  BRAND       a bank or government name on a personal UPI ID       -> danger: brand_personal
  AMOUNT      10x / 100x / much more than usual to a regular shop  -> caution: unusual_amount
  REPEAT      the same shop paid minutes ago (or an hour ago)      -> caution: repeat (or not)
  WANTED      "pay Mom": Mom's code, or someone else's             -> known / danger: wanted_mismatch
  VOICE       the whole voice flow: a danger code is never sent to
              the phone until "send it anyway"; a safe one is sent with no warning
  COMMANDS    SENSE's other sentences, said right after a scan, are
              not taken as scam-guard commands
  FUZZ        random junk in every field never raises, and every
              sentence is real words (no "None", no "{")
"""
import argparse
import os
import random
import sqlite3
import string
import sys
import time
from collections import Counter, defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import numpy as np  # noqa: E402

from upi import guard, link, store  # noqa: E402
from upi.helper import UPIHelper  # noqa: E402
from upi.scanner import Sighting  # noqa: E402

NOW = time.mktime((2026, 12, 21, 18, 0, 0, 0, 0, -1))
HANDLES = ["okaxis", "okhdfcbank", "okicici", "oksbi", "ybl", "ibl", "axl", "paytm", "ptyes", "apl", "upi", "kotak"]
FIRST = ["sunita", "ramesh", "anil", "priya", "riya", "vikram", "kavita", "deepak", "meena", "arjun", "pooja",
         "rakesh", "neha", "sanjay", "geeta", "mohan", "lata", "suresh", "asha", "manoj"]
LAST = ["saxena", "sharma", "verma", "gupta", "singh", "patel", "iyer", "nair", "reddy", "joshi", "mehta", "rao"]
FAMILY = ["Mom", "Papa", "Didi", "Bhaiya", "Nani", "Chachu", "Riya", "Aunty", "Dadi", "Mama"]
SHOP_KIND = ["Stores", "General Store", "Kirana", "Medicals", "Tea Stall", "Dairy", "Sweets", "Bakery",
             "Vegetables", "Fruits", "Chemist", "Hardware", "Tailors", "Salon", "Mobiles"]
# New names nobody in the household has: different word pools, so they can't look like anyone.
NEW_WORDS = ["lotus", "sunrise", "bharat", "ganesh", "laxmi", "new", "royal", "krishna", "durga", "balaji", "om",
             "shiv", "anand", "maruti", "jai", "sai", "metro", "green", "star", "city"]
NEW_KIND = ["Pharmacy", "Mart", "Cafe", "Snacks", "Electricals", "Footwear", "Opticals", "Stationery",
            "Book Depot", "Food Court", "Care Pharmacy", "Fine Foods", "Wonder Bakery", "Airtel Gallery",
            "Jio Point", "Support Hardware", "Winsome Textiles", "Paytm Recharge", "Amazon Pickup Point"]
NEW_PEOPLE = ["Bhim Singh", "Sarkar Das", "Kotak Ram", "Dinesh Lal", "Harish Chand", "Kamla Devi", "Tara Bai",
              "Gopal Krishna", "Babu Lal", "Usha Rani"]
SCAM = ["Refund Desk", "KYC Update", "SBI KYC", "Customer Care", "Customer Support", "Lucky Draw", "KBC Lottery",
        "Prize Claim", "Cashback Offer", "Police Fine", "Cyber Cell", "Income Tax Refund", "Customs Duty",
        "Electricity Disconnection", "Helpline", "Tech Support", "Reward Points", "Jackpot Winner",
        "Processing Fee", "Work From Home Task Job", "Instant Loan Approval", "Account Blocked", "Aadhaar Update",
        "SIM Block", "Army Officer", "Double Your Money", "Scratch Card"]
SCAM_NOTES = ["scan to receive money", "refund", "cashback", "kyc verification", "otp", "lottery prize",
              "receive rs 5000", "claim your reward", "registration fee", "processing fee", "verify your account",
              "पैसे पाने के लिए", "इनाम", "रिफंड", "केवाईसी"]
BANKS = ["State Bank of India", "SBI", "HDFC Bank", "ICICI", "Axis Bank", "Kotak Mahindra", "Punjab National Bank",
         "Bank of Baroda", "Canara Bank", "RBI", "Reserve Bank", "NPCI", "UIDAI", "Aadhaar Seva", "Govt of India",
         "Government Office", "Ministry of Finance", "PM Kisan", "PM Cares", "Income Tax", "IRCTC", "LIC",
         "Electricity Board"]
CONFUSE = [("m", "rn"), ("w", "vv"), ("d", "cl"), ("o", "0"), ("l", "1"), ("i", "1"), ("s", "5"), ("b", "8"),
           ("e", "3"), ("a", "4"), ("t", "7"), ("g", "9")]
OTHER_COMMANDS = ["where is my phone", "what do you see", "help me", "take me to the kitchen", "this is my bottle",
                  "what changed", "who was here today", "read this", "stop looking", "find my keys", "hindi mode",
                  "speak slower", "be quiet", "where am i", "forget my bottle", "what is in front of me",
                  "how many chairs", "next", "repeat", "where is the door", "remember this is my cup",
                  "save this room as kitchen", "remind me to call mom", "call mom", "who is this", "is this my cup",
                  "what colour is this", "is it raining", "is the door open", "why is it dark", "trust me",
                  "is this the kitchen", "what time is it", "add milk to the list", "remove the reminder",
                  "mera phone kahan hai", "madad karo", "send help", "i'm sure", "send sos", "stop",
                  "where did i leave my keys", "what did i do today", "tell me about my day"]


def vpa_of(user, handle):
    return f"{user}@{handle}"


def lev(a, b):
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


class House:
    """A random household: trusted payees and six months of payments."""

    def __init__(self, rng):
        self.rng = rng
        self.trusted, self.history, self.shops = [], [], []
        used = set()
        for i, label in enumerate(rng.sample(FAMILY, rng.randint(1, 4))):
            f, l = rng.choice(FIRST), rng.choice(LAST)
            user = rng.choice([f"{f}.{l[0]}", f"{f}{l}", f"{f}.{l}", f"{f}{rng.randint(10, 99)}"])
            if rng.random() < 0.3:
                user = "9" + "".join(rng.choice(string.digits) for _ in range(9))
            v = vpa_of(user, rng.choice(HANDLES))
            if v in used:
                continue
            used.add(v)
            self.trusted.append({"id": i + 1, "label": label, "vpa": v, "phone": None,
                                 "payee_name": f"{f.upper()} {l.upper()}", "source": "dashboard"})
        for j in range(rng.randint(1, 5)):
            owner = rng.choice(LAST)
            kind = rng.choice(SHOP_KIND)
            name = f"{owner.capitalize()} {kind}"
            user = rng.choice([owner + kind.split()[0].lower(), f"{owner}.{kind.split()[0].lower()}",
                               f"{owner}{kind.split()[0].lower()}{rng.randint(1, 99)}"])
            v = vpa_of(user, rng.choice(HANDLES))
            if v in used or any(same(name, s["name"]) for s in self.shops):
                continue
            used.add(v)
            typical = rng.choice([20, 30, 50, 80, 120, 200, 350, 500, 900])
            shop = {"vpa": v, "name": name.upper() if rng.random() < 0.5 else name, "typical": typical}
            self.shops.append(shop)
            for _ in range(rng.randint(2, 12)):
                amt = max(1, int(typical * rng.uniform(0.5, 1.6)))
                self.history.append({"at": NOW - rng.uniform(2 * 3600, 170 * 86400), "vpa": v, "name": shop["name"],
                                     "amount": f"{amt:.2f}"})
            if rng.random() < 0.4:      # saved by voice, too
                self.trusted.append({"id": 100 + j, "label": name, "vpa": v, "phone": None, "payee_name": shop["name"],
                                     "source": "voice"})
        self.history.sort(key=lambda h: h["at"])
        self.known = used

    def everyone(self):
        out = [(t["label"], t["vpa"], t.get("payee_name") or t["label"]) for t in self.trusted]
        out += [(s["name"], s["vpa"], s["name"]) for s in self.shops]
        return out


def same(a, b):
    return guard.same_name(a, b)


def P(vpa, name="", amount="", note=""):
    return link.Payment(vpa=vpa, name=name, amount=amount, note=note)


def mutate(rng, vpa):
    """One or two small changes to a UPI ID's name part (or its bank) that a scammer would make."""
    user, _, handle = vpa.partition("@")
    for _ in range(50):
        kind = rng.choice(["confuse", "insert", "delete", "substitute", "swap", "dot", "handle", "two"])
        u, hd = user, handle
        letters = [i for i, ch in enumerate(u) if ch.isalpha()]
        if kind == "confuse":
            opts = [(a, b) for a, b in CONFUSE if a in u]
            if not opts:
                continue
            a, b = rng.choice(opts)
            i = rng.choice([k for k in range(len(u)) if u.startswith(a, k)])
            u = u[:i] + b + u[i + len(a):]
        elif kind == "insert":
            i = rng.randint(1, len(u))
            u = u[:i] + rng.choice(string.ascii_lowercase + "1") + u[i:]
        elif kind == "delete" and letters:
            i = rng.choice(letters)
            u = u[:i] + u[i + 1:]
        elif kind == "substitute" and letters:
            i = rng.choice(letters)
            u = u[:i] + rng.choice([c for c in string.ascii_lowercase if c != u[i]]) + u[i + 1:]
        elif kind == "swap" and len(u) > 3:
            i = rng.randint(1, len(u) - 2)
            if u[i] == u[i + 1]:
                continue
            u = u[:i] + u[i + 1] + u[i] + u[i + 2:]
        elif kind == "dot":
            i = rng.randint(1, len(u) - 1)
            if "." in (u[i - 1], u[i]):
                continue
            u = u[:i] + rng.choice("._") + u[i:]
        elif kind == "handle":
            opts = [(a, b) for a, b in CONFUSE if a in hd]
            if not opts:
                continue
            a, b = rng.choice(opts)
            hd = hd.replace(a, b, 1)
        elif kind == "two" and len(letters) >= 8:
            i, j = sorted(rng.sample(letters, 2))
            u = u[:i] + rng.choice(string.ascii_lowercase) + u[i + 1:j] + rng.choice(string.ascii_lowercase) + u[j + 1:]
        else:
            continue
        out = f"{u}@{hd}"
        if out != vpa and link.VPA_RE.match(out) and "." not in (u[0], u[-1]):
            return out, kind
    return None, None


def new_vpa(rng, house):
    for _ in range(100):
        user = rng.choice(NEW_WORDS) + rng.choice(["", ".", "_"]) + rng.choice(NEW_WORDS) + \
            rng.choice(["", str(rng.randint(1, 999))])
        v = vpa_of(user, rng.choice(HANDLES))
        lu = guard._letters(user)
        if all(lev(lu, guard._letters(k.partition("@")[0])) > 3 and
               guard.skeleton(user) != guard.skeleton(k.partition("@")[0]) for k in house.known):
            return v
    return None


# ------------------------------------------------------------------ the cases
def expect(v, level=None, code=None, no=(), hold=None, p=None):
    errs = []
    if level and v.level != level:
        errs.append(f"level {v.level} != {level}")
    if code and code not in v.codes:
        errs.append(f"{code} not in {v.codes}")
    for c in no:
        if c in v.codes:
            errs.append(f"{c} unexpectedly in {v.codes}")
    if hold is not None and v.hold != hold:
        errs.append(f"hold {v.hold} != {hold}")
    if errs and p is not None:
        errs.append(f"[{p.vpa} | {p.name!r} | {p.amount} | {p.note!r}]")
    return errs


def case_trusted(rng, h):
    t = rng.choice(h.trusted) if h.trusted else None
    if t is None:
        return None
    v = t["vpa"]
    v = v.upper() if rng.random() < 0.2 else v
    p = P(v, t.get("payee_name") or "", f"{rng.randint(10, 5000)}.00")
    r = guard.check(p, h.trusted, h.history, NOW)
    return expect(r, code=None, no=guard.DANGER, hold=False) + \
        ([] if r.known_as else ["not recognised as trusted"])


def case_regular(rng, h):
    s = rng.choice(h.shops)
    amt = max(1, int(s["typical"] * rng.uniform(0.6, 1.4)))
    p = P(s["vpa"], rng.choice([s["name"], s["name"].upper(), s["name"].title(), ""]), f"{amt}.00")
    r = guard.check(p, h.trusted, h.history, NOW)
    return expect(r, level="known", hold=False)


def case_new(rng, h):
    v = new_vpa(rng, h)
    if v is None:
        return None
    name = rng.choice([f"{rng.choice(NEW_WORDS).capitalize()} {rng.choice(NEW_KIND)}", rng.choice(NEW_PEOPLE)])
    if any(same(name, n) for _, _, n in h.everyone()):
        return None
    p = P(v, name, f"{rng.randint(5, 9000)}.00", rng.choice(["", "", "groceries", "milk", "tea", "bill 42"]))
    r = guard.check(p, h.trusted, h.history, NOW)
    return expect(r, level="new", hold=False)


def case_lookalike(rng, h):
    who = [(lab, v) for lab, v, _ in h.everyone() if len(guard._letters(v.partition("@")[0])) >= 4
           and not v.partition("@")[0].isdigit()]
    if not who:
        return None
    lab, v = rng.choice(who)
    fake, kind = mutate(rng, v)
    if fake is None or fake.lower() in h.known:
        return None
    lu, lk = guard._letters(fake.partition("@")[0]), guard._letters(v.partition("@")[0])
    if lu.isdigit() or (lu == lk and kind != "handle" and fake.partition("@")[2] != v.partition("@")[2]):
        return None
    r = guard.check(P(fake, lab, "250.00"), h.trusted, h.history, NOW)
    errs = expect(r, level="danger", hold=True)
    if not ({"lookalike", "impersonation"} & set(r.codes)):
        errs.append(f"{kind}: {v} -> {fake}: {r.codes}")
    return errs


def case_name(rng, h):
    lab, v, name = rng.choice(h.everyone())
    if not guard._name_words(name) or len(guard._name_words(name)) < 1:
        return None
    if len(guard._name_words(name)) == 1 and len(guard._name_words(name)[0]) < 3:
        return None
    stranger = new_vpa(rng, h)
    if stranger is None:
        return None
    variant = rng.choice([name, name.upper(), name.lower(), name.title(), "M/S " + name, name + " "])
    p = P(stranger, variant, "300.00")
    r = guard.check(p, h.trusted, h.history, NOW)
    return expect(r, level="danger", code="impersonation", hold=True, p=p) + ([f"was {name!r}"] if r.level != "danger" else [])


def case_scamword(rng, h):
    v = new_vpa(rng, h) or "x9911@ybl"
    if rng.random() < 0.5:
        p = P(v, rng.choice(SCAM), f"{rng.randint(1, 20000)}.00")
    else:
        p = P(v, rng.choice([f"{rng.choice(NEW_WORDS).capitalize()} {rng.choice(NEW_KIND)}", ""]),
              rng.choice(["", "1.00", "10.00", "4999.00"]), rng.choice(SCAM_NOTES))
    r = guard.check(p, h.trusted, h.history, NOW)
    return expect(r, level="danger", code="scam_words", hold=True, p=p)


def case_brand(rng, h):
    bank = rng.choice(BANKS)
    user = rng.choice(["9" + "".join(rng.choice(string.digits) for _ in range(9)),
                       rng.choice(FIRST) + str(rng.randint(1, 999)), rng.choice(FIRST) + "." + rng.choice(LAST)])
    p = P(vpa_of(user, rng.choice(HANDLES)), rng.choice([bank, bank.upper(), bank + " Office", bank + " Payments"]))
    r = guard.check(p, h.trusted, h.history, NOW)
    return expect(r, level="danger", code="brand_personal", hold=True, p=p)


def case_amount(rng, h):
    s = rng.choice(h.shops)
    past = [float(x["amount"]) for x in h.history if x["vpa"] == s["vpa"]]
    top = max(past)
    kind = rng.choice(["x10", "x100", "big"])
    med = sorted(past)[len(past) // 2]
    amt = {"x10": med * 10, "x100": med * 100, "big": top * rng.uniform(5, 40)}[kind]
    amt = round(amt)
    if amt <= 3 * top or amt < 100:
        return None
    p = P(s["vpa"], s["name"], f"{amt}.00")
    r = guard.check(p, h.trusted, h.history, NOW)
    return expect(r, level="caution", code="unusual_amount", hold=False, p=p) + ([f"past {sorted(past)}"] if r.level != "caution" else [])


def case_repeat(rng, h):
    s = rng.choice(h.shops)
    gap = rng.choice([rng.uniform(20, 14 * 60), rng.uniform(16 * 60, 3 * 3600)])
    hist = h.history + [{"at": NOW - gap, "vpa": s["vpa"], "name": s["name"], "amount": f"{s['typical']}.00"}]
    r = guard.check(P(s["vpa"], s["name"], f"{s['typical']}.00"), h.trusted, hist, NOW)
    if gap <= guard.REPEAT_WINDOW_S:
        return expect(r, level="caution", code="repeat", hold=False)
    return expect(r, level="known", no=("repeat",))


def case_wanted(rng, h):
    t = rng.choice(h.trusted)
    if rng.random() < 0.5:
        r = guard.check(P(t["vpa"], t.get("payee_name") or ""), h.trusted, h.history, NOW, wanted_payee=t)
        return expect(r, no=("wanted_mismatch",), hold=False)
    other = rng.choice([x for x in h.everyone() if x[1] != t["vpa"]] or [(None, new_vpa(rng, h), "Someone")])
    if other[1] is None:
        return None
    r = guard.check(P(other[1], other[2]), h.trusted, h.history, NOW, wanted_payee=t)
    return expect(r, level="danger", code="wanted_mismatch", hold=True)


class _Scan:
    def __init__(self):
        self.next = Sighting()

    def look(self, frame):
        return self.next


FRAME = np.zeros((4, 4, 3), np.uint8)


def case_voice(rng, h):
    conn = sqlite3.connect(":memory:")
    clock = [NOW]
    sc = _Scan()
    helper = UPIHelper(conn, scanner=sc, clock=lambda: clock[0])
    for t in h.trusted:
        store.add_trusted(conn, t["label"], vpa=t["vpa"], payee_name=t.get("payee_name") or "", now=NOW)
    for x in h.history:
        store.record_paid(conn, x["vpa"], x["name"], x["amount"], x["at"], "message")
    store.new_phone_token(conn)
    store.phone_seen(conn, NOW)
    bad = rng.random() < 0.5
    if bad:
        lab, v, name = rng.choice(h.everyone())
        fake, _ = mutate(rng, v) if not v.partition("@")[0].isdigit() else (None, None)
        if fake is None or fake.lower() in h.known:
            fake, name = new_vpa(rng, h), rng.choice(SCAM)
        uri = link.to_upi_uri(P(fake, name, "250.00"))
    else:
        s = rng.choice(h.shops)
        uri = link.to_upi_uri(P(s["vpa"], s["name"], f"{s['typical']}.00"))
    helper.handle(rng.choice(["scan the qr code", "who am i paying", "I want to pay", "qr code padho"]), clock[0])
    sc.next = Sighting(text=uri, found=True)
    clock[0] += 1
    helper.feed(FRAME, clock[0])
    m = helper.poll(clock[0])
    errs = []
    if m is None:
        return ["nothing said after the scan"]
    pend = store.phone_handoff(conn, clock[0])
    v = helper.verdict
    if v is None:
        return ["no verdict"]
    if bad:
        if v.level != "danger":
            errs.append(f"bad code not danger: {v.codes} {uri}")
        if pend is not None:
            errs.append("danger code sent to the phone")
        if not m.text.startswith("Warning."):
            errs.append("danger not said first")
        r = helper.handle("send it to my phone", clock[0])
        if "held this payment back" not in (r or ""):
            errs.append(f"send while held: {r}")
        if store.phone_handoff(conn, clock[0]) is not None:
            errs.append("held code sent on plain 'send it'")
        r = helper.handle(rng.choice(["send it anyway", "pay anyway", "I'm sure, send it", "phir bhi bhejo"]), clock[0])
        pend = store.phone_handoff(conn, clock[0])
        if pend is None or not pend["warning"].startswith("Possible scam."):
            errs.append(f"send anyway failed: {r} {pend}")
    else:
        if v.level not in ("known",):
            errs.append(f"safe code flagged: {v.codes}")
        if pend is None or pend["warning"]:
            errs.append(f"safe code not sent cleanly: {pend}")
    conn.close()
    return errs


def case_commands(rng, h):
    conn = sqlite3.connect(":memory:")
    helper = UPIHelper(conn, scanner=_Scan(), clock=lambda: NOW)
    helper.payment = P("shop.a@ybl", "Shop A", "10.00")
    helper.payment_at = NOW
    helper.verdict = guard.Verdict(level="danger", codes=["scam_words"], reasons=["x"])
    t = rng.choice(OTHER_COMMANDS)
    t = rng.choice([t, t.capitalize() + ".", t + "?", "sense, " + t, t.upper()])
    cmd = helper.match_command(t)
    conn.close()
    if cmd in ("TRUST", "UNTRUST", "WHY", "SEND_ANYWAY", "LIST_TRUSTED"):
        return [f"{t!r} taken as {cmd}"]
    return []


JUNK = string.printable + "₹@%&=?/:;é漢ЅΑ\u202e\x00"


def junk(rng, n=20):
    return "".join(rng.choice(JUNK) for _ in range(rng.randint(0, n)))


def case_fuzz(rng, h):
    vpa = rng.choice([junk(rng, 10) + "@" + rng.choice(HANDLES), rng.choice(list(h.known)), "a" * 40 + "@ybl"])
    vpa = vpa if link.VPA_RE.match(vpa) else "x1@ybl"
    p = P(vpa, link._clean_text(junk(rng, 40), 60), rng.choice(["", "0.01", "1.00", "99999.99", "100001.00",
                                                                  "1234567.00"]), link._clean_text(junk(rng), 80))
    hist = h.history + [{"at": NOW - rng.uniform(-100, 1e7), "vpa": rng.choice(list(h.known)),
                         "name": rng.choice([None, junk(rng)]), "amount": rng.choice([None, "", "5.00"])}]
    wanted = rng.choice([None] + h.trusted + [{"label": junk(rng, 5) or "x", "vpa": None, "phone": None}])
    try:
        r = guard.check(p, h.trusted, hist, NOW, wanted_payee=wanted, amount=rng.choice([None, "50.00"]))
        words = " ".join(guard.say(r, rng.random() < 0.5)) + guard.spoken_warning(r)
    except Exception as e:  # noqa: BLE001
        return [f"raised {type(e).__name__}: {e}"]
    errs = []
    if r.level not in ("known", "new", "caution", "danger"):
        errs.append(f"level {r.level}")
    for n in sorted({p.name, link.nice_name(p.name), p.note, (wanted or {}).get("label") or ""}, key=len, reverse=True):
        if n:
            words = words.replace(n, "")     # the code's own text, said back as written
    for x in hist + [{"name": t.get("payee_name")} for t in h.trusted]:
        if x.get("name"):
            words = words.replace(link.nice_name(x["name"]), "")
    if not words.strip() or "None" in words or "{" in words:
        errs.append(f"bad sentence: {words[:120]}")
    return errs


CASES = [("TRUSTED", case_trusted, 9), ("REGULAR", case_regular, 9), ("NEW", case_new, 14),
         ("LOOKALIKE", case_lookalike, 14), ("NAME", case_name, 8), ("SCAMWORD", case_scamword, 8),
         ("BRAND", case_brand, 6), ("AMOUNT", case_amount, 6), ("REPEAT", case_repeat, 6), ("WANTED", case_wanted, 6),
         ("VOICE", case_voice, 4), ("COMMANDS", case_commands, 4), ("FUZZ", case_fuzz, 6)]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("n", nargs="?", type=int, default=10_000)
    ap.add_argument("--seed", type=int, default=21)
    ap.add_argument("--show", type=int, default=5, help="failures to print per category")
    a = ap.parse_args()
    rng = random.Random(a.seed)
    names = [c[0] for c in CASES]
    weights = [c[2] for c in CASES]
    fns = {c[0]: c[1] for c in CASES}
    ran, failed = Counter(), Counter()
    examples = defaultdict(list)
    t0 = time.time()
    house = House(rng)
    while sum(ran.values()) < a.n:
        if rng.random() < 0.05:
            house = House(rng)
        kind = rng.choices(names, weights)[0]
        errs = fns[kind](rng, house)
        if errs is None:          # this household can't make that case: pick again
            continue
        ran[kind] += 1
        if errs:
            failed[kind] += 1
            if len(examples[kind]) < a.show:
                examples[kind].append("; ".join(errs))
    total, bad = sum(ran.values()), sum(failed.values())
    print(f"UPI scam guard stress test: {total:,} cases, seed {a.seed}, {time.time() - t0:.1f} s")
    for k in names:
        print(f"  {k:10s} {ran[k]:6,d} cases  {ran[k] - failed[k]:6,d} passed  {failed[k]:4d} failed")
        for e in examples[k]:
            print("      -", e)
    print(f"  {'TOTAL':10s} {total:6,d} cases  {total - bad:6,d} passed  {bad:4d} failed")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
