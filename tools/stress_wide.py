"""
tools/stress_wide.py - about 5,000 generated cases across all of SENSE, in one run.

    python tools/stress_wide.py [--seed 0] [--show 8]

Every case is built from templates with random words, numbers and dates, and is
checked against what SENSE must do (not against a saved answer):

    voice      what each spoken sentence is routed to: SOS, forget, find, UPI, money ...
    hindi      Hindi / Hinglish sentences rewritten to the English command
    upi_qr     UPI and Bharat QR payloads: parsed, described, rebuilt for the phone
    upi_sms    bank SMS / UPI notifications: paid, received, failed, refund, request
    medicine   expiry and manufacturing dates on medicine labels (needs ocr/medicine.py)
    money      rupee note values read from OCR tokens (needs ocr/money.py)
    reminders  "remind me ..." times
    routes     home directions between every kind of place on the floor plan

Pure logic: no camera, microphone, Tesseract or YOLO. Prints each failure, then
RESULT: PASS / FAIL.
"""
import argparse
import os
import random
import re
import sqlite3
import sys
import time
import traceback
from collections import defaultdict
from datetime import date

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import answers  # noqa: E402
import multilingual_commands as mc  # noqa: E402
from upi import confirm, link  # noqa: E402
from upi.helper import UPIHelper  # noqa: E402

try:
    from ocr import medicine, money
    from ocr.config import OCRConfig
    from ocr.ocr_engine import Word
except ImportError:        # money and medicine reading not in this version
    medicine = money = None

OBJECTS = ["phone", "keys", "bottle", "wallet", "glasses", "cup", "remote", "bag", "book", "medicine",
           "charger", "watch", "laptop", "spectacles", "earphones", "purse"]
PEOPLE = ["sneha", "krish", "mummy", "papa", "ravi"]


class Run:
    def __init__(self, show):
        self.counts, self.fails, self.show = defaultdict(int), defaultdict(list), show

    def check(self, area, ok, what):
        self.counts[area] += 1
        if not ok:
            self.fails[area].append(what)

    def guard(self, area, fn, what):
        try:
            fn()
        except Exception:      # noqa: BLE001  a crash is a failure, never the end of the run
            self.check(area, False, f"{what}: crashed: {traceback.format_exc().strip().splitlines()[-1]}")


# ---------------------------------------------------------------------- voice
SOS_YES = ["help", "help me", "please help me", "i need help", "i need help now", "emergency", "sos",
           "somebody help me", "help help", "i am in danger", "i fell, help me", "i need help, i fell",
           "help me please", "it's an emergency"]
SOS_NO = ["help me find my {o}", "help me to find my {o}", "can you help me look for my {o}",
          "i need help finding my {o}", "help me read this", "i need help reading this label",
          "help me get to the kitchen", "help me pay the shop", "what does help mean", "read this help sign"]
NOT_FORGET = ["i forget where my {o} is", "i keep forgetting my {o}", "don't forget my {o}",
              "i always forget my {o}", "i forgot my {o} somewhere", "did i forget my {o}"]
FORGET = ["forget my {o}", "please forget my {o}", "can you forget my {o}", "okay forget my {o}"]
WHERE = ["where is my {o}", "where's my {o}", "where did i keep my {o}", "where is the {o}",
         "where are my {o}"]
FIND = ["find my {o}", "help me find my {o}", "look for my {o}", "take me to my {o}", "search for my {o}"]
# English sentences that are NOT about paying, scanning a QR code or a rupee note
NOT_UPI = ["check if the door is secure", "is the window secure", "check that the lock is secure",
           "read me the procurement letter", "what is the cure for a cold", "check my manicure",
           "read the label on my {o}", "where is my {o}", "i need to pay attention", "find my {o}",
           "what time is it", "stop", "cancel", "what do you see", "check the stove",
           "read this to me", "tell me about the queue", "is this the right queue"]
UPI_YES = ["scan the qr code", "scan the QR", "read this qr code", "who am i paying",
           "i want to pay", "help me pay", "check this payment code", "qr code padho", "what is on this qr code"]
MONEY_YES = ["how much is this note", "which note is this", "what note is this", "check this rupee note",
             "how much money is this", "identify this note", "is this a 500 rupee note"]
MONEY_NO = ["make a note of this", "read this note", "where is my cash", "remind me to take cash",
            "what does this note say", "i paid 500 rupees", "where did i keep my wallet"]


def voice(run, rng, n):
    helper = UPIHelper(conn=sqlite3.connect(":memory:"))
    for i in range(n):
        o = rng.choice(OBJECTS)
        kind = i % 10
        if kind == 0:
            t = rng.choice(SOS_YES)
            t = rng.choice([t, t.capitalize(), t + "!", t + ".", "sense, " + t])
            run.check("voice", answers.is_sos_command(t), f"SOS not sent for {t!r}")
        elif kind == 1:
            t = rng.choice(SOS_NO).format(o=o)
            run.check("voice", not answers.is_sos_command(t), f"false SOS for {t!r}")
        elif kind == 2:
            t = rng.choice(NOT_FORGET).format(o=o)
            run.check("voice", answers.classify_intent(t) != "FORGET", f"{t!r} would delete the {o}")
        elif kind == 3:
            t = rng.choice(FORGET).format(o=rng.choice([o, rng.choice(PEOPLE)]))
            run.check("voice", answers.classify_intent(t) == "FORGET", f"{t!r} is not FORGET")
        elif kind == 4:
            t = rng.choice(WHERE).format(o=rng.choice([o, "room key", "bathroom slippers", "broom"]))
            run.check("voice", answers.classify_intent(t) == "WHERE", f"{t!r} -> {answers.classify_intent(t)}")
        elif kind == 5:
            t = rng.choice(FIND).format(o=o)
            run.check("voice", answers.classify_intent(t) == "FIND", f"{t!r} -> {answers.classify_intent(t)}")
        elif kind == 6:
            t = rng.choice(NOT_UPI).format(o=o)
            run.check("voice", helper.match_command(t) is None, f"{t!r} was taken as UPI {helper.match_command(t)}")
        elif kind == 7:
            t = rng.choice(UPI_YES)
            run.check("voice", helper.match_command(t) == "SCAN", f"{t!r} did not start a QR scan")
        elif kind == 8 and money is not None:
            t = rng.choice(MONEY_YES)
            run.check("voice", money.is_money_question(t), f"{t!r} is not a money question")
        elif kind == 9 and money is not None:
            t = rng.choice(MONEY_NO)
            run.check("voice", not money.is_money_question(t), f"{t!r} was taken as a money question")


# ---------------------------------------------------------------------- hindi
HI_OBJ = {"phone": ["phone", "फोन", "फ़ोन"], "keys": ["chabi", "chaabi", "चाबी"], "bottle": ["botal", "बोतल"],
          "glasses": ["chashma", "चश्मा"], "bag": ["bag", "jhola"], "book": ["kitab", "किताब"]}
HI_CASES = [
    (["mera {h} kahan hai", "meri {h} kahan hai", "मेरा {h} कहाँ है", "{h} kidhar hai"], "where is {the} {o}"),
    (["mera {h} dhundo", "{h} dhoondo", "मेरा {h} ढूंढो"], "find {the} {o}"),
    (["mujhe madad chahiye", "bachao", "बचाओ", "मदद करो", "meri madad karo"], "i need help"),
    (["kya badla", "क्या बदला", "kuch hila kya"], "what changed"),
    (["aaj kaun aaya tha", "आज कौन आया था"], "who was here"),
    (["dheere bolo", "धीरे बोलो"], "speak slower"),
    (["chup raho", "चुप रहो"], "be quiet"),
    (["mere saamne kya hai", "सामने क्या है", "aaspaas kya hai"], "what do you see"),
    (["kitne baje hain", "समय क्या है"], "what time is it"),
    (["kitchen le chalo", "मुझे रसोई ले चलो"], "take me to kitchen"),
]


def hindi(run, rng, n):
    for i in range(n):
        forms, want = HI_CASES[i % len(HI_CASES)]
        o = rng.choice(list(HI_OBJ))
        form = rng.choice(forms)
        h = rng.choice(HI_OBJ[o])
        text = form.format(h=h)
        r = mc.normalise(rng.choice([text, text + "?", text + " ji"]) if i % 3 else text)
        mine = any(w in text for w in ("mera", "meri", "मेरा", "मेरी"))
        expect = want.format(o=o, the="my" if mine else "the")
        got = r.text if r.status == mc.TRANSLATED else f"<{r.status}>"
        run.check("hindi", got == expect, f"{text!r} -> {got!r}, want {expect!r}")
        if expect != "i need help":
            run.check("hindi", not answers.is_sos_command(r.text), f"{text!r} became an SOS: {r.text!r}")


# ---------------------------------------------------------------------- upi qr
NAMES = ["Sharma Stores", "RAMESH TEA STALL", "gupta general store", "Dr. Mehta Clinic", "Anil & Sons",
         "Shri Ganesh Kirana", "", "Café Coffee Corner", "A1 Dairy", "Fresh Fruits 24x7"]
HANDLES = ["okaxis", "okhdfcbank", "oksbi", "ybl", "paytm", "ibl", "upi", "axl", "icici", "apl"]


def _vpa(rng):
    user = rng.choice(["sharma", "ramesh.tea", "9876543210", "gupta_store", "mehta-clinic", "a1dairy",
                       "shop" + str(rng.randint(10, 99999))])
    return f"{user}@{rng.choice(HANDLES)}"


def _amount(rng):
    return rng.choice(["", "250", "250.00", "99.5", "1", "0.50", "1999.99", "10000", "35"])


def upi_qr(run, rng, n):
    for i in range(n):
        vpa, name, am = _vpa(rng), rng.choice(NAMES), _amount(rng)
        kind = i % 6
        if kind <= 2:
            q = [("pa", vpa)] + ([("pn", name)] if name else []) + ([("am", am)] if am else []) + [("cu", "INR")]
            if kind == 1:
                q.append(("tn", rng.choice(["bill 42", "tea", "Rent Dec"])))
            if kind == 2:
                q.append(("mc", "5411"))
                q.append(("tr", "INV" + str(rng.randint(1, 99999))))
            rng.shuffle(q)
            import urllib.parse
            uri = rng.choice(["upi://pay?", "UPI://pay?", "upi://Pay?"]) + urllib.parse.urlencode(q)

            def one(uri=uri, vpa=vpa, name=name, am=am):
                p = link.parse_payload(uri)
                run.check("upi_qr", isinstance(p, link.Payment), f"{uri!r} not read as a payment: {p}")
                if not isinstance(p, link.Payment):
                    return
                run.check("upi_qr", p.vpa == vpa, f"{uri!r}: UPI ID {p.vpa!r}")
                want_am = link.clean_amount(am)
                run.check("upi_qr", p.amount == want_am, f"{uri!r}: amount {p.amount!r}, want {want_am!r}")
                said = link.describe(p)
                if want_am:
                    run.check("upi_qr", link.rupees(want_am) in said, f"{uri!r}: amount not said: {said!r}")
                again = link.parse_payload(link.to_upi_uri(p))
                run.check("upi_qr", isinstance(again, link.Payment) and again.key == p.key and again.name == p.name,
                          f"{uri!r}: the link sent to the phone reads differently: {again}")
            run.guard("upi_qr", one, uri)
        elif kind == 3:
            uri = rng.choice([f"upi://collect?pa={vpa}&am=500", f"upi://mandate?pa={vpa}",
                              "https://example.com/pay", "www.shop.in", "hello world", "",
                              f"upi://pay?pa=not an id&pn=X", f"upi://pay?pa={vpa}&am=-50",
                              f"upi://pay?pa={vpa}&am=abc", f"upi://pay?pa={vpa}&cu=USD&am=5"])

            def bad(uri=uri):
                p = link.parse_payload(uri)
                if "collect" in uri or "mandate" in uri:
                    run.check("upi_qr", isinstance(p, link.NotPayment) and p.kind == "collect",
                              f"{uri!r}: a money request was not called out")
                elif "am=-50" in uri or "am=abc" in uri:
                    run.check("upi_qr", isinstance(p, link.Payment) and p.amount == "",
                              f"{uri!r}: a bad amount was kept: {p}")
                elif "cu=USD" in uri:
                    run.check("upi_qr", isinstance(p, link.Payment) and p.warnings, f"{uri!r}: no currency warning")
                else:
                    run.check("upi_qr", isinstance(p, link.NotPayment), f"{uri!r}: read as a payment: {p}")
            run.guard("upi_qr", bad, uri)
        elif kind == 4:
            # Bharat QR (EMVCo TLV)
            def tlv(tag, v):
                return f"{tag}{len(v):02d}{v}"
            mname = (name or "SHOP")[:25]
            body = (tlv("00", "01") + tlv("01", "12") + tlv("26", tlv("00", "A000000677010111") + tlv("01", vpa))
                    + tlv("52", "5411") + tlv("53", "356") + (tlv("54", am) if am and link.clean_amount(am) else "")
                    + tlv("58", "IN") + tlv("59", mname) + tlv("60", "PUNE"))

            def emv(body=body, vpa=vpa, mname=mname):
                p = link.parse_payload(body + "6304ABCD")
                run.check("upi_qr", isinstance(p, link.Payment) and p.vpa == vpa and p.name == mname.strip(),
                          f"Bharat QR not read: {body!r} -> {p}")
            run.guard("upi_qr", emv, body)
        else:
            # random junk never crashes and never becomes a payment with a bad ID
            junk = "".join(rng.choice("upi:/?=&@.abc0123 ₹%#") for _ in range(rng.randint(0, 60)))

            def fuzz(junk=junk):
                p = link.parse_payload(junk)
                if isinstance(p, link.Payment):
                    run.check("upi_qr", bool(link.VPA_RE.match(p.vpa)), f"{junk!r}: payment with UPI ID {p.vpa!r}")
                    link.describe(p)
            run.guard("upi_qr", fuzz, repr(junk))


# ---------------------------------------------------------------------- upi sms
def upi_sms(run, rng, n):
    for i in range(n):
        amt = rng.choice(["250", "250.00", "1,250.50", "99", "10000.00", "35.5"])
        want = f"{float(amt.replace(',', '')):.2f}"
        shop = rng.choice(["SHARMA STORES", "RAMESH TEA", "Gupta General", "MEHTA CLINIC"])
        vpa = _vpa(rng)
        acct = rng.choice(["XX1234", "*5678", "x9012"])
        day = f"{rng.randint(1, 28):02d}-12-26"
        ref = str(rng.randint(10 ** 11, 10 ** 12 - 1))
        cur = rng.choice(["Rs.", "Rs ", "INR ", "₹"])
        templates = [
            ("paid", f"Sent {cur}{amt} From HDFC Bank A/C {acct} To {shop} On {day} Ref {ref}. Not You? Call 18002586161"),
            ("paid", f"Your A/c {acct} is debited by {cur}{amt} on {day} for UPI txn to {vpa}. Ref no {ref}"),
            ("paid", f"You paid {cur}{amt} to {shop} using UPI. UPI Ref: {ref}"),
            ("paid", f"A/c {acct} debited {cur}{amt} on {day}; {shop} credited. UPI:{ref}"),
            ("received", f"{cur}{amt} credited to your A/c {acct} on {day} by VPA {vpa} (UPI Ref No {ref})."),
            ("received", f"You have received {cur}{amt} from {shop} on {day}. UPI Ref {ref}"),
            ("failed", f"Your UPI payment of {cur}{amt} to {shop} has failed. Ref {ref}"),
            ("refund", f"Refund of {cur}{amt} from {shop} has been credited to your A/c {acct}. Ref {ref}"),
            ("request", f"{shop} has requested {cur}{amt} from you on Google Pay. Approve only if you want to pay."),
            (None, f"{rng.randint(100000, 999999)} is your OTP for a payment of {cur}{amt}. Do not share it."),
            (None, f"Your A/c {acct} balance is {cur}{amt} as on {day}."),
        ]
        kind, text = templates[i % len(templates)]

        def one(kind=kind, text=text, want=want):
            c = confirm.parse_message(text)
            if kind is None:
                run.check("upi_sms", c is None or c.kind not in ("paid", "received"),
                          f"{text!r} read as a payment: {c}")
                return
            run.check("upi_sms", c is not None and c.kind == kind, f"{text!r}: {c}, want {kind}")
            if c is None:
                return
            run.check("upi_sms", c.amount == want, f"{text!r}: amount {c.amount!r}, want {want!r}")
            said = confirm.speak(c)
            for secret in re.findall(r"\d{4,}", acct + " " + ref):
                run.check("upi_sms", secret not in said, f"{text!r}: said a private number: {said!r}")
            run.check("upi_sms", "ref" not in (c.party or "").lower() and "a/c" not in (c.party or "").lower(),
                      f"{text!r}: party {c.party!r}")
        run.guard("upi_sms", one, text)


# ---------------------------------------------------------------------- medicine
MONTH_ABBR = ["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"]


def _words(text, conf=95):
    out = []
    for li, line in enumerate(text.split("\n")):
        for k, t in enumerate(line.split()):
            out.append(Word(t, conf, 1, 1, li + 1, k + 1, 60 * k, 50 * li, 50, 40))
    return out


def medicine_area(run, rng, n):
    cfg, today = OCRConfig(), date(2026, 12, 21)
    for i in range(n):
        y, m = rng.randint(2024, 2030), rng.randint(1, 12)
        my, mm = (y - 2, m)
        forms = [f"{m:02d}/{y}", f"{MONTH_ABBR[m - 1]}.{y}", f"{MONTH_ABBR[m - 1]} {y}", f"{m:02d}-{y % 100:02d}",
                 f"{m:02d}/{y % 100:02d}", f"{m:02d}.{y}"]
        exp_label = rng.choice(["EXP.", "Exp.Date:", "EXPIRY", "Exp:", "USE BEFORE", "EXP"])
        mfg_label = rng.choice(["MFG.", "Mfd:", "M.Date", "Mfg. Date:"])
        exp = f"{exp_label} {rng.choice(forms)}"
        mfg = f"{mfg_label} {my:02d}/{mm}" if False else f"{mfg_label} {mm:02d}/{my}"
        noise = rng.choice(["", "B.No. AB1234", "M.R.P. Rs 25.00", "Mfg. Lic. No. 12/UA/2019", "PARACETAMOL 500 mg"])
        parts = [p for p in (noise, mfg, exp) if p]
        rng.shuffle(parts)
        text = "\n".join(parts)

        def one(text=text, y=y, m=m):
            found = [d for d in medicine.find_dates(_words(text), cfg) if d.kind == "expiry"]
            run.check("medicine", found and (found[0].year, found[0].month) == (y, m),
                      f"{text!r}: expiry {[(d.year, d.month) for d in found]}, want {(y, m)}")
            s, expired = medicine.expiry_sentence(medicine.find_dates(_words(text), cfg), today)
            past = (y, m) < (today.year, today.month)
            run.check("medicine", expired == past, f"{text!r}: expired={expired}, want {past}: {s!r}")
        run.guard("medicine", one, text)
        if i % 7 == 0:   # a date without an expiry word is never called the expiry
            lone = f"{noise}\n{rng.choice(forms)}".strip()
            run.check("medicine", not [d for d in medicine.find_dates(_words(lone), cfg) if d.kind == "expiry"],
                      f"{lone!r}: an unlabelled date was called the expiry")


# ---------------------------------------------------------------------- money
def money_area(run, rng, n):
    for i in range(n):
        v = rng.choice(money.DENOMINATIONS)
        tok = rng.choice([str(v), f"₹{v}", f"Rs.{v}", f"{v}/-", f"({v})", f"₹{v}."])
        run.check("money", money.value_of(tok) == v, f"{tok!r} -> {money.value_of(tok)}, want {v}")
        bad = rng.choice([f"{v}0{rng.randint(1, 9)}", "2017", "0500", f"6EK{v}123", "5000", "250", "1000",
                          f"{v}.50", "", "₹", "-500"])
        run.check("money", money.value_of(bad) is None, f"{bad!r} read as a note value {money.value_of(bad)}")


# ---------------------------------------------------------------------- reminders
def reminders(run, rng, n):
    from reminders import parse as rp
    now = time.mktime((2026, 12, 21, 9, 30, 0, 0, 0, -1))
    tasks = ["take my medicine", "call mom", "drink water", "lock the door", "pay the electricity bill"]
    for i in range(n):
        task = rng.choice(tasks)
        kind = i % 4
        if kind == 0:
            h = rng.randint(1, 12)
            part = rng.choice(["am", "pm", "a.m.", "p.m."])
            text = rng.choice([f"remind me to {task} at {h} {part}", f"remind me at {h} {part} to {task}"])
            want_h = (h % 12) + (12 if part.startswith("p") else 0)
            r = rp.parse(text, now)
            got = time.localtime(r.due).tm_hour if r and getattr(r, "due", None) else None
            run.check("reminders", got == want_h, f"{text!r}: hour {got}, want {want_h} ({r})")
        elif kind == 1:
            mins = rng.choice([5, 10, 15, 20, 30, 45])
            text = rng.choice([f"remind me in {mins} minutes to {task}", f"remind me to {task} in {mins} minutes"])
            r = rp.parse(text, now)
            got = round((r.due - now) / 60) if r and getattr(r, "due", None) else None
            run.check("reminders", got == mins, f"{text!r}: in {got} min, want {mins}")
        elif kind == 2:
            h = rng.randint(6, 10)
            text = rng.choice([f"remind me every day at {h} am to {task}", f"remind me daily at {h} am to {task}"])
            r = rp.parse(text, now)
            run.check("reminders", r is not None and getattr(r, "repeat", "") == "daily", f"{text!r}: not daily: {r}")
        else:
            text = rng.choice(["where is my phone", "what changed", "find my keys", "how much is this note",
                               "scan the qr code", "i need to pay attention"])
            run.check("reminders", not rp.is_reminder_request(text), f"{text!r} taken as a reminder")


# ---------------------------------------------------------------------- routes
def routes(run, rng, n):
    from mapping.floorplan import FloorPlan
    from mapping.navigate import Navigator
    plan = FloorPlan.load()
    names = sorted({r["name"] for r in plan.rooms.values()} | {p["name"] for p in plan.places.values()})
    for _ in range(n):
        a, b = rng.choice(names), rng.choice(names)

        def one(a=a, b=b):
            nav = Navigator(plan)
            first = nav.go(plan.find(b), start=plan.find(a))
            run.check("routes", isinstance(first, str) and first, f"{a} -> {b}: nothing said")
            if nav.state != "guiding":
                return
            lines = [first] + [s.text for s in nav.steps[1:]]
            run.check("routes", "said" not in " ".join(lines) and all(len(l) < 400 for l in lines),
                      f"{a} -> {b}: odd directions {lines}")
            run.check("routes", nav.steps and nav.steps[-1].arrive, f"{a} -> {b}: the last step doesn't arrive")
            steps = sum(l.steps for l in nav.route.legs)
            run.check("routes", 0 < steps < 200, f"{a} -> {b}: {steps} steps")
        run.guard("routes", one, f"{a} -> {b}")


AREAS = [("voice", voice, 1000), ("hindi", hindi, 700), ("upi_qr", upi_qr, 800), ("upi_sms", upi_sms, 770),
         ("medicine", medicine_area, 600), ("money", money_area, 300), ("reminders", reminders, 400),
         ("routes", routes, 430)]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--show", type=int, default=8, help="failures shown per area")
    a = ap.parse_args()
    run, t0 = Run(a.show), time.time()
    for name, fn, n in AREAS:
        if name in ("medicine", "money") and medicine is None:
            print(f"  {name:10} skipped (ocr/{name}.py is not in this version)")
            continue
        fn(run, random.Random(f"{a.seed}-{name}"), n)
    total = sum(run.counts.values())
    failed = sum(len(v) for v in run.fails.values())
    for name, _, _ in AREAS:
        if run.counts[name]:
            print(f"  {name:10} {run.counts[name]:6,} checks  {len(run.fails[name]):4} failed")
        for f in sorted(set(run.fails[name]))[:a.show]:
            print(f"     FAIL {f}")
    print(f"time {time.time() - t0:.1f} s")
    print(f"RESULT: {'PASS' if not failed else 'FAIL'} ({total:,} checks, {failed} failed)")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
