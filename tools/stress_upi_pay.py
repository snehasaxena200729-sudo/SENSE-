"""
tools/stress_upi_pay.py - 10,000 random cases for UPI payment help (upi/): what is said, scanned, sent and heard.
(The scam guard has its own: tools/stress_upi_guard.py.)

    python tools/stress_upi_pay.py            # 10,000 cases, about a minute
    python tools/stress_upi_pay.py 2000 --seed 3

  AMOUNT    "pay ..." with a random amount as digits, English, Hinglish or Hindi words
            ("two fifty", "dhai sau", "1.5 lakh", "10 rupees 50 paise"): exactly that amount
  UNCLEAR   muddled amounts ("fifty fifty rupees", "5 00 rupees"): never filled in
  NOTPAY    talk about paying ("did I pay 100 rupees", "I will pay tomorrow"): no scan starts
  CODE      UPI links and Bharat QR in every spelling shops use: the payee and amount are read
            right, and the link sent to the phone says exactly what SENSE said
  BADCODE   two payees, two amounts, dollars, odd digits, collect requests, Wi-Fi logins: never a
            wrong amount or payee, never a password read out
  SMS       bank messages and app notifications (paid, received, failed, refund, pending, request,
            due later, OTP, balances first or last): the right kind, amount and name, and never
            "paid" when nothing was paid
  FLOW      a random conversation (scan, amounts, send, open, bank message, cancel, waiting):
            what is on the phone is always the last code read, held codes never leave, a cancelled
            or expired payment is gone, one payment is counted once, a failed one not at all
  PICTURE   drawn QR codes, turned, tilted, dim, blurred, noisy: read right or not at all
"""
import argparse
import os
import random
import re
import sqlite3
import sys
import time
import urllib.parse
from collections import Counter, defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import cv2  # noqa: E402
import numpy as np  # noqa: E402

from upi import confirm, link, store  # noqa: E402
from upi.helper import SCAN_TIMEOUT_S, UPIHelper, wanted_amount  # noqa: E402
from upi.scanner import QRScanner, Sighting  # noqa: E402

NOW = 1_798_000_000.0
FRAME = np.zeros((4, 4, 3), np.uint8)
ONES = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen " \
       "seventeen eighteen nineteen".split()
TENS = "x x twenty thirty forty fifty sixty seventy eighty ninety".split()
HI = {1: "ek", 2: "do", 3: "teen", 4: "char", 5: "paanch", 6: "chhe", 7: "saat", 8: "aath", 9: "nau", 10: "das",
      11: "gyarah", 12: "barah", 15: "pandrah", 20: "bees", 25: "pachees", 30: "tees", 40: "chalis", 50: "pachas",
      60: "saath", 70: "sattar", 75: "pachhattar", 80: "assi", 90: "nabbe"}
DEV = {1: "एक", 2: "दो", 3: "तीन", 4: "चार", 5: "पाँच", 6: "छह", 7: "सात", 8: "आठ", 9: "नौ", 10: "दस", 11: "ग्यारह",
       12: "बारह", 15: "पंद्रह", 20: "बीस", 25: "पच्चीस", 30: "तीस", 40: "चालीस", 50: "पचास", 60: "साठ", 70: "सत्तर",
       75: "पचहत्तर", 80: "अस्सी", 90: "नब्बे"}
SHOPS = ["Sharma Stores", "RAMESH TEA STALL", "Gupta Kirana", "Dr. Mehta Clinic", "St. Mary School", "Acme Sweets",
         "The Bake House", "Your Choice Mart", "A1 Dairy", "Om Sai Medicals", "Card Gallery", "Theobroma",
         "Lakshmi Fruits", "Anil Kumar", "Priya Verma"]
HANDLES = ["okaxis", "okhdfcbank", "oksbi", "ybl", "paytm", "ibl", "upi", "axl", "icici", "apl"]


def small(n, rng):
    if n < 20:
        return ONES[n]
    return TENS[n // 10] + ("" if n % 10 == 0 else rng.choice([" ", "-"]) + ONES[n % 10])


def english(n, rng):
    out = []
    for size, name in ((100_000, "lakh"), (1000, "thousand"), (100, "hundred")):
        if n >= size:
            out.append(f"{small(n // size, rng)} {name}")
            n %= size
    if n:
        out.append((rng.choice(["and ", ""]) if out else "") + small(n, rng))
    return " ".join(out)


def hindi(n, words, sau, hazaar):
    out = []
    if n >= 1000:
        out.append(f"{words[n // 1000]} {hazaar}")
        n %= 1000
    if n >= 100:
        out.append(f"{words[n // 100]} {sau}")
        n %= 100
    if n:
        out.append(words[n])
    return " ".join(out)


def grouped(n):
    s = str(n)
    if len(s) <= 3:
        return s
    head, out = s[:-3], s[-3:]
    while head:
        out, head = head[-2:] + "," + out, head[:-2]
    return out


def noise(rng, t):
    t = rng.choice([t, t, t.capitalize(), t + ".", t.upper() if t.isascii() else t, "Sense, " + t, t + "?"])
    return t


def case_amount(rng):
    n = rng.choice([rng.randint(1, 99), rng.randint(100, 999), rng.randint(1000, 99_999), rng.randint(1, 20) * 50,
                    rng.randint(1, 99) * 100])
    kind = rng.choice(["digits", "digits", "words", "words", "short", "hinglish", "devanagari", "scale", "frac", "paise"])
    want, cur = float(n), rng.choice(["rupees", "rupees", "rupee", "rubles", "rs"])
    if kind == "digits":
        num = rng.choice([str(n), grouped(n), f"{n:,}", f"{n}.00"])
        t = rng.choice([f"pay {num} {cur}", f"pay rs {num}", f"pay ₹{num}", f"pay rs.{num}", f"pay {num}", f"pay {num}/-",
                        f"pay the shop {num} {cur}", f"I want to pay {num} {cur}", f"{num} rupaye bhejo", f"{num} रुपये भेजो",
                        f"please pay him {num}", f"transfer {num} rupees", f"pay {num} rupees please"])
    elif kind == "words":
        w = english(n, rng)
        t = rng.choice([f"pay {w} {cur}", f"pay {w}", f"I need to pay {w} rupees", f"pay the shopkeeper {w} rupees only"])
    elif kind == "short":                      # "two fifty" = 250
        h, r = rng.randint(1, 9), rng.randint(10, 99)
        want, t = h * 100 + r, f"pay {ONES[h]} {small(r, rng)} rupees"
    elif kind in ("hinglish", "devanagari"):
        d = HI if kind == "hinglish" else DEV
        n = rng.choice([rng.choice(list(d)), rng.randint(1, 9) * 100 + rng.choice([0, *d]),
                        rng.randint(1, 9) * 1000 + rng.randint(1, 9) * 100])
        want = float(n)
        t = f"{hindi(n, HI, 'sau', rng.choice(['hazaar', 'hazar']))} {rng.choice(['rupaye', 'rupay', 'rupaye'])} " \
            f"{rng.choice(['bhejo', 'de do', 'dena', 'bhej do'])}" if kind == "hinglish" else \
            f"{hindi(n, DEV, 'सौ', rng.choice(['हज़ार', 'हजार']))} {rng.choice(['रुपये', 'रुपए'])} {rng.choice(['भेजो', 'दो', 'का पेमेंट'])}"
    elif kind == "scale":
        k = rng.randint(1, 50)
        word, mult = rng.choice([("thousand", 1000), ("hundred", 100), ("k", 1000), ("lakh", 100_000), ("hazaar", 1000)])
        k = min(k, 9) if mult != 1000 else k
        want, t = k * mult, f"pay {k} {word} rupees"
    elif kind == "frac":
        w, want = rng.choice([("dhai sau", 250), ("dedh sau", 150), ("saadhe teen sau", 350), ("dhai hazaar", 2500),
                              ("dedh hazaar", 1500), ("saadhe paanch hazaar", 5500), ("sava sau", 125),
                              ("paune do sau", 175), ("1.5 lakh", 150_000), ("2.5 thousand", 2500)])
        t = rng.choice([f"{w} rupaye bhejo", f"pay {w} rupees"])
    else:
        n, p = rng.randint(1, 500), rng.randint(1, 99)
        want = n + p / 100
        t = rng.choice([f"pay {n} rupees {p} paise", f"pay {n} rupees and {p} paise", f"pay {n}.{p:02d} rupees",
                        f"pay {english(n, rng)} rupees {small(p, rng)} paise"])
    t = noise(rng, t)
    got = wanted_amount(t)
    return [] if got == f"{want:.2f}" else [f"{t!r} -> {got}, want {want:.2f}"]


def case_unclear(rng):
    a, b = rng.randint(2, 9) * 10, rng.randint(2, 9) * 10
    t = rng.choice([f"pay {small(a, rng)} {small(b, rng)} rupees", f"pay {rng.randint(1, 9)} 00 rupees",
                    f"pay {rng.randint(1, 900)}.{rng.randint(100, 999) // 10 * 10 + rng.randint(1, 9)} rupees", "pay 0 rupees",
                    f"pay {rng.randint(10_000_000, 99_999_999_999)} rupees", f"pay {a} {b} rupees",
                    f"pay {rng.randint(100, 999)} {rng.randint(100, 999)} rupees", "pay two two fifty rupees",
                    f"pay {rng.randint(1, 9)},{rng.randint(1, 9)} rupees"])
    h = helper()
    said = h.handle(noise(rng, t), NOW)
    errs = [] if h.wanted is None and wanted_amount(t) is None else [f"{t!r} filled in {h.wanted}"]
    return errs if said and "didn't catch the amount" in said else errs + [f"{t!r}: not told the amount was unclear: {said!r}"]


def case_notpay(rng):
    n = rng.choice(["100", "two hundred", "50"])
    t = rng.choice([f"did I pay {n} rupees", f"I paid {n} rupees", f"I will pay {n} rupees tomorrow", "pay attention",
                    f"remind me to pay {n} rupees", f"don't forget to pay {n} rupees", f"give me {n} rupees",
                    f"is this a {n} rupee note", "how much did I pay", "pay a visit to mom", "pay my respects",
                    f"why did I pay {n} rupees", f"have I paid {n} rupees", f"note that I paid {n} rupees",
                    "I have two brothers", f"should I pay {n} rupees", "the payment is late", "cancel karo"])
    h = helper()
    cmd = h.match_command(noise(rng, t))
    ok = cmd != "SCAN" and not (cmd == "STOP" and t == "cancel karo")
    return [] if ok else [f"{t!r} taken as {cmd}"]


# ------------------------------------------------------------------ codes
def vpa_of(rng):
    return rng.choice(["sharma", "ramesh.tea", "9876543210", "gupta_store", "mehta-clinic", "paytmqr28100505",
                       f"shop{rng.randint(10, 99999)}", "Q123456789"]) + "@" + rng.choice(HANDLES)


def money(rng):
    n = rng.choice([rng.randint(1, 500), rng.randint(1, 99_999)])
    p = rng.choice([0, 0, rng.randint(1, 99)])
    want = f"{n}.{p:02d}"
    forms = [want] + ([str(n), f"{n}.0", f"{n}.", f"{n}.000", grouped(n)] if p == 0 else [f"{grouped(n)}.{p:02d}"])
    return want, rng.choice(forms)


def tlv(tag, v, size=len):
    return f"{tag}{size(v):02d}{v}"


def nbytes(v):
    return len(v.encode())


def case_code(rng):
    vpa, name = vpa_of(rng), rng.choice(SHOPS + ["", "शर्मा स्टोर्स", "Café Coffee"])
    want, raw = money(rng) if rng.random() < 0.7 else ("", rng.choice(["", "0", "0.00", None]))
    if rng.random() < 0.75:
        q = [("pa", vpa), ("pn", name), ("cu", rng.choice(["INR", "inr"])), ("mc", "5411"), ("url", "https://evil.example")]
        q += [("am", raw)] if raw is not None else []
        q += rng.sample([("tn", "bill 42"), ("tr", "INV12"), ("mode", "02"), ("orgid", "159761"), ("sign", "MEUCIQ+/=")], 2)
        style = rng.choice([str.lower, str.lower, str.upper, str.capitalize])
        rng.shuffle(q)
        text = rng.choice(["upi://pay?", "UPI://PAY?", "upi://Pay?", "upi:pay?", "upi://pay/?", "\ufeffupi://pay?", "tez://upi/pay?",
                           "phonepe://pay?"]) + urllib.parse.urlencode([(style(k), v) for k, v in q],
                                                                      quote_via=rng.choice([urllib.parse.quote,
                                                                                            urllib.parse.quote_plus]))
        text += rng.choice(["", "", "\n", " "])
    else:
        size = rng.choice([len, nbytes])
        name = name[:25] or "SHOP"
        am = want
        text = (tlv("00", "01") + tlv("01", "12") + tlv("26", tlv("00", "A000000524") + tlv("01", vpa)) + tlv("52", "5411")
                + tlv("53", "356") + (tlv("54", am) if am else "") + tlv("58", "IN") + tlv("59", name, size) + tlv("60", "PUNE")
                + "6304ABCD")
    p = link.parse_payload(text)
    if not isinstance(p, link.Payment):
        return [f"{text!r} not read: {p}"]
    errs = []
    if (p.vpa, p.amount, p.name) != (vpa, want, name):
        errs.append(f"{text!r} -> {(p.vpa, p.amount, p.name)}, want {(vpa, want, name)}")
    sent = urllib.parse.parse_qs(urllib.parse.urlsplit(link.to_upi_uri(p)).query)
    if sent["pa"] != [vpa] or float(sent.get("am", ["0"])[0]) != float(want or 0) or sent["cu"] != ["INR"] or "url" in sent:
        errs.append(f"the phone would get {sent} for {text!r}")
    said = link.describe(p)
    if want and link.rupees(want) not in said or not want and "Amount:" in said or p.warnings:
        errs.append(f"said {said!r} for {text!r}")
    return errs


def case_badcode(rng):
    vpa, other = vpa_of(rng), "evil@ybl"
    kind = rng.choice(["twopa", "twoam", "usd", "digits", "junk", "collect", "wifi", "emvusd", "novpa", "website"])
    n = rng.randint(2, 900)
    text = {"twopa": f"upi://pay?pa={vpa}&pa={other}&am={n}", "twoam": f"upi://pay?pa={vpa}&am={n}&AM={n}0",
            "usd": f"upi://pay?pa={vpa}&am={n}&cu={rng.choice(['USD', 'AED', 'usd'])}",
            "digits": f"upi://pay?pa={vpa}&am=" + rng.choice(["١٠٠", "１００", "१००"]),
            "junk": f"upi://pay?pa={vpa}&am=" + rng.choice(["1e5", "-50", "1,2,5", "NaN", "inf", "0x10", "1 000", "12345678", "1.2.3"]),
            "collect": rng.choice(["upi://collect?", "UPI://Collect?", "upi://mandate?"]) + f"pa={vpa}&am={n}",
            "wifi": f"WIFI:T:WPA;S:Shop;P:secret{n};;",
            "emvusd": tlv("00", "01") + tlv("01", "12") + tlv("26", tlv("01", vpa)) + tlv("53", "840") + tlv("54", f"{n}.00")
            + tlv("59", "SHOP") + "6304ABCD",
            "novpa": rng.choice(["upi://pay?pn=Shop&am=5", "upi://pay?pa=&am=5", "upi://pay?pa=a b@ybl", "upi://pay"]),
            "website": rng.choice(["https://pay.example/upi?pa=x1@ybl", "http://1.2.3.4/", "www.upi.example"])}[kind]
    p = link.parse_payload(text)
    if kind in ("twopa", "collect", "wifi", "novpa", "website"):
        ok = isinstance(p, link.NotPayment) and (kind != "collect" or p.kind == "collect") and "secret" not in p.text
    else:
        ok = isinstance(p, link.Payment) and p.amount == "" and p.warnings and "am=" not in link.to_upi_uri(p)
    return [] if ok else [f"{text!r} -> {p}"]


# ------------------------------------------------------------------ bank messages
def case_sms(rng):
    want, _ = money(rng)
    n = rng.choice([want, want, grouped(int(want[:-3])) + want[-3:]] + ([want[:-3]] if want.endswith(".00") else []))
    shop, cur = rng.choice(SHOPS), rng.choice(["Rs.", "Rs ", "INR ", "₹", "Rs. "])
    vpa = vpa_of(rng).lower()
    a, day, ref = rng.choice(["XX7741", "*8852", "X9016"]), f"{rng.randint(1, 28):02d}-12-26", str(rng.randint(10**11, 10**12 - 1))
    nice, m = link.nice_name(shop), f"{cur}{n}"
    kind, t, party = rng.choice([
        ("paid", f"Sent {m} From HDFC Bank A/C {a} To {shop} On {day} Ref {ref}. Not You? Call 18002586161", nice),
        ("paid", f"Dear UPI user A/C {a} debited by {n} on date 20Dec26 trf to {shop} Refno {ref}. If not u? call 1800111109. -SBI", nice),
        ("paid", f"ICICI Bank Acct {a} debited for {m} on {day}; {shop} credited. UPI:{ref}.", nice),
        ("paid", f"{m} debited A/c no. {a} {day}, 10:30:21 UPI/P2M/{ref}/{shop} Not you? SMS BLOCKUPI", nice),
        ("paid", f"Sent {m} from Kotak Bank AC {a} to {vpa} on {day}.UPI Ref {ref}.", vpa),
        ("paid", f"{m} debited from A/c {a} on {day} and credited to VPA {vpa} (UPI Ref No {ref})", vpa),
        ("paid", f"You paid {m} to {shop}", nice), ("paid", f"You paid {shop} {m}", nice),
        ("paid", f"Paid {m} to {shop}. Your Paytm balance is Rs 120", nice),
        ("paid", f"Avl Bal Rs 10,000.00. {m} debited to {shop} on {day}", nice),
        ("paid", f"{m} paid to {shop} via UPI. Never share your OTP or PIN with anyone.", nice),
        ("paid", f"{m} debited to {shop} on {day}. Your avl bal is INR 5000.00", nice),
        ("received", f"Dear SBI User, your A/c {a}-credited by {m} on 20Dec26 transfer from {shop} Ref No {ref} -SBI", nice),
        ("received", f"{shop} paid you {m}", nice), ("received", f"{shop} has sent you {m} on Google Pay", nice),
        ("received", f"You have received {m} from {shop} on {day}. UPI Ref {ref}", nice),
        ("received", f"{m} received from {shop} in your account {a}", nice),
        ("received", f"{m} transferred to your account from {shop}", nice),
        ("received", f"{m} credited to your A/c {a} on {day} by VPA {vpa} (UPI Ref No {ref}).", vpa),
        ("failed", f"Your UPI payment of {m} to {shop} has failed. Ref {ref}", nice),
        ("failed", f"Payment of {m} to {shop} was declined by your bank", nice),
        ("failed", f"{m} was not debited from your account", ""),
        ("failed", f"{m} debited but transaction failed, amount will be reversed in 3 days", None),
        ("refund", f"Refund of {m} from {shop} has been credited to your A/c {a}", nice),
        ("refund", f"{m} has been reversed to your account {a}", None),
        ("pending", f"Payment of {m} to {shop} is pending", nice),
        ("pending", f"Your payment of {m} to {shop} is being processed", nice),
        ("request", f"{shop} has requested {m} from you on Google Pay", nice),
        ("request", f"{shop} is asking for {m}", nice), ("request", f"{shop} requests {m} via PhonePe", nice),
        ("request", f"You have received a payment request of {m} from {shop}", nice),
        ("request", f"Approve payment of {m} to {shop}", nice),
        (None, f"{m} will be debited from your account on 25-12-26 for Netflix autopay", ""),
        (None, f"Loan approved. {m} will be credited to your account. Click here", ""),
        (None, f"{rng.randint(100000, 999999)} is your OTP for a payment of {m}. Do not share it.", ""),
        (None, f"Do not share OTP {rng.randint(1000, 9999)} for {m} paid to {shop} with anyone.", ""),
        (None, f"Your A/c {a} balance is {m} as on {day}.", ""), (None, f"Your bill of {m} is due on {day}. Pay now", ""),
    ])
    c = confirm.parse_message(t)
    if kind is None:
        return [] if c is None else [f"{t!r} -> {c}, want nothing"]
    if c is None or c.kind != kind or c.amount != f"{float(want):.2f}":
        return [f"{t!r} -> {c}, want {kind} {want}"]
    if party is not None and c.party != party:
        return [f"{t!r} -> party {c.party!r}, want {party!r}"]
    other = link.Payment(vpa="lotus.cafe@ybl", name="Lotus Snacks", amount=c.amount)
    said = confirm.speak(c, other)
    errs = [f"{t!r}: said a private number: {said!r}"] if ref in said or a.strip("*X") in said else []
    if kind == "paid" and "That matches" in said:
        errs.append(f"{t!r}: 'matches' said for another payee: {said!r}")
    if kind != "paid" and " paid" in said:
        errs.append(f"{t!r}: {kind} said as paid: {said!r}")
    return errs


# ------------------------------------------------------------------ conversation
class Scan:
    def __init__(self):
        self.next = Sighting()

    def look(self, frame):
        return self.next


def helper(clock=None):
    return UPIHelper(sqlite3.connect(":memory:"), scanner=Scan(), clock=clock or (lambda: NOW))


def case_flow(rng):
    t = [NOW]
    h = helper(lambda: t[0])
    conn, errs, log = h.conn, [], []
    store.new_phone_token(conn)
    pays = 0                       # what the history must hold
    on_phone, sent_at, held, counted = None, 0.0, False, False      # model: (vpa, amount) on the phone page

    def pump(sec=2.0):
        out = []
        for _ in range(int(sec / 0.5)):
            t[0] += 0.5
            h.feed(FRAME, t[0])
            m = h.poll(t[0])
            if m:
                out.append(m.text)
        return " ".join(out)

    for i in range(rng.randint(3, 9)):
        act = rng.choice(["scan", "scan", "scam", "open", "open", "paid", "failed", "cancel", "wait", "send", "anyway", "nothing"])
        log.append(act)
        if act in ("scan", "scam"):
            am = rng.choice(["", f"{rng.randint(10, 900)}.00"])
            say = rng.choice([None, f"{rng.randint(10, 900)}.00"])
            word = ["lotus", "metrofruit", "omdairy", "greenleaf", "bluebird", "suryacafe", "tajsnacks", "kavyaflora", "zenbooks"][i]
            vpa = f"{word}@ybl" if act == "scan" else f"q{i}{rng.randint(1000, 9999)}@ybl"      # ids too different to be look-alikes
            name = word.capitalize() if act == "scan" else "KYC Refund Desk"
            h.handle(f"pay {say} rupees" if say else "scan the qr code", t[0])
            h.scanner.next = Sighting(text=link.to_upi_uri(link.Payment(vpa=vpa, name=name, amount=am)), found=True)
            said = pump()
            h.scanner.next = Sighting()
            real = am or say or ""
            held = act == "scam"
            if real and link.rupees(real) not in said:
                errs.append(f"amount {real} not said: {said!r}")
            if "you'll type" in said and real:
                errs.append(f"says to type an amount that is filled in: {said!r}")
            if not held:
                on_phone, sent_at, counted = (vpa, real), t[0], False
                row = store.phone_handoff(conn, t[0])
                differ = bool(am and say and am != say)
                if row and differ != ("You said" in row["warning"]):
                    errs.append(f"asked {say}, code {am}: phone warning {row['warning']!r}")
            else:
                if not said.startswith("Warning."):
                    errs.append(f"scam not warned about first: {said!r}")
            last = (vpa, real)
            scanned = t[0]
        elif act in ("send", "anyway") and h.payment is not None:
            h.handle("send it to my phone" if act == "send" else "send it anyway", t[0])
            if t[0] - h.payment_at <= store.HANDOFF_TTL_S and (act == "anyway" or not held):
                on_phone, sent_at, counted, held = last, t[0], False, False
        elif act == "open" and on_phone and t[0] - sent_at <= store.HANDOFF_TTL_S:
            row = store.phone_handoff(conn, t[0])
            if row and store.mark_opened(conn, row["id"], t[0]):
                pump()
                if not counted:
                    pays, counted = pays + 1, True
        elif act in ("paid", "failed") and on_phone and h.payment is not None and h.payment.vpa == on_phone[0] and counted:
            c = confirm.Confirmation(act, on_phone[1] or "77.00", on_phone[0])
            if act == "paid" and counted == "paid":
                continue
            store.add_confirmation(conn, c, t[0])
            said = pump()
            fresh = t[0] - scanned < 14 * 60
            if act == "paid" and on_phone[1] and fresh and "That matches" not in said:
                errs.append(f"right payment not matched: {said!r}")
            if act == "failed" and counted is True and fresh:
                pays, counted = pays - 1, False
                if " paid " in said:
                    errs.append(f"failed payment said as paid: {said!r}")
                on_phone = on_phone if store.phone_handoff(conn, t[0]) else None
            elif act == "paid":
                counted = "paid"
            else:
                break
            if act == "failed":
                break
        elif act == "cancel":
            h.handle("cancel the payment", t[0])
            on_phone = None
        elif act == "wait":
            t[0] += rng.choice([20, 200, 400])
            pump()
        if on_phone and t[0] - sent_at > store.HANDOFF_TTL_S:
            on_phone = None
        row = store.phone_handoff(conn, t[0])
        shown = (row["vpa"], row["amount"] or "") if row else None
        if shown != on_phone:
            errs.append(f"on the phone: {shown}, should be {on_phone}")
        if held and row and row["vpa"] == h.payment.vpa:
            errs.append("a held payment is on the phone")
        n = len(store.paid_history(conn))
        if n != pays:
            errs.append(f"{n} payments in the history, should be {pays}")
        if errs:
            break
    conn.close()
    return [f"{e}  after {log}" for e in errs[:1]]


# ------------------------------------------------------------------ pictures
_SCANNER = QRScanner()


def case_picture(rng):
    text = link.to_upi_uri(link.Payment(vpa=vpa_of(rng), name=rng.choice(SHOPS), amount=rng.choice(["", "250.00"])))
    qr = cv2.QRCodeEncoder.create().encode(text)
    side = rng.randint(140, 420)
    qr = cv2.resize(qr, (side, side), interpolation=cv2.INTER_NEAREST)
    qr = cv2.copyMakeBorder(qr, 24, 24, 24, 24, cv2.BORDER_CONSTANT, value=255)
    s = qr.shape[0]
    W, H = 960, 540
    ang, tilt = rng.uniform(-180, 180) if rng.random() < 0.3 else rng.uniform(-25, 25), rng.uniform(0, 0.12)
    src = np.float32([[0, 0], [s, 0], [s, s], [0, s]])
    c, sn = np.cos(np.radians(ang)), np.sin(np.radians(ang))
    dst = ((src - s / 2) @ np.float32([[c, sn], [-sn, c]]))
    dst[:2] *= 1 - tilt
    cx, cy = rng.uniform(W * 0.3, W * 0.7), rng.uniform(H * 0.45, H * 0.55)
    dst = np.float32(dst + [cx, cy])
    M = cv2.getPerspectiveTransform(src, dst)
    frame = cv2.warpPerspective(qr, M, (W, H), borderValue=rng.randint(40, 200))
    blur = rng.choice([0, 0, 0.8, 1.5, 3.0])
    frame = cv2.GaussianBlur(frame, (0, 0), blur) if blur else frame
    lo = rng.choice([1.0, 0.7, 0.3])
    noisy = np.random.default_rng(rng.randint(0, 1 << 30)).integers(-12, 13, frame.shape, dtype=np.int16)
    frame = np.clip(frame * lo + noisy, 0, 255).astype(np.uint8)
    r = _SCANNER.look(cv2.cvtColor(frame, cv2.COLOR_GRAY2BGR))
    PICTURES["read" if r.text else "found" if r.found else "missed"] += 1
    errs = [] if r.text in ("", text) else [f"read {r.text!r}, the code holds {text!r}"]
    if r.found and not r.text and not r.hint:
        errs.append("found, not read, and no hint")
    easy = blur <= 0.8 and lo >= 0.7 and side >= 200 and tilt < 0.06
    if easy:
        PICTURES["easy"] += 1
        PICTURES["easy_read"] += bool(r.text)
    return errs


PICTURES = Counter()
CASES = [("AMOUNT", case_amount, 30), ("UNCLEAR", case_unclear, 6), ("NOTPAY", case_notpay, 6), ("CODE", case_code, 15),
         ("BADCODE", case_badcode, 6), ("SMS", case_sms, 25), ("FLOW", case_flow, 7), ("PICTURE", case_picture, 5)]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("n", nargs="?", type=int, default=10_000)
    ap.add_argument("--seed", type=int, default=24)
    ap.add_argument("--show", type=int, default=6, help="failures to print per kind")
    a = ap.parse_args()
    rng = random.Random(a.seed)
    t0, bad = time.time(), 0
    print(f"UPI payment help stress test: {a.n:,} cases, seed {a.seed}")
    for name, fn, share in CASES:
        n = round(a.n * share / 100)
        fails = []
        for _ in range(n):
            try:
                errs = fn(rng)
            except Exception as e:  # noqa: BLE001  (a crash is a failure, not the end of the run)
                errs = [f"crashed: {type(e).__name__}: {e}"]
            if errs:
                fails.append("; ".join(errs))
        bad += len(fails)
        print(f"  {name:8s} {n:6,d} cases  {n - len(fails):6,d} passed  {len(fails):4d} failed")
        for e in fails[:a.show]:
            print("      -", e[:400])
    if PICTURES:
        print(f"  pictures: {PICTURES['read']} read, {PICTURES['found']} found but not read, {PICTURES['missed']} not found; "
              f"clear pictures read: {PICTURES['easy_read']} of {PICTURES['easy']}")
        if PICTURES["easy"] >= 30 and PICTURES["easy_read"] < 0.9 * PICTURES["easy"]:
            print("  FAIL: fewer than 90% of the clear pictures were read")
            bad += 1
    print(f"RESULT: {'PASS' if not bad else 'FAIL'} ({a.n - bad:,} of {a.n:,} cases passed, {time.time() - t0:.0f} s)")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
