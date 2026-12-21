"""upi/helper.py - "scan the QR code": find a UPI QR, say who it pays, hand it to the phone.

SENSE talks to it through the same four non-blocking calls as text reading (ocr/):

    upi = create()                       # once (never raises; None-like when OpenCV can't do QR)
    reply = upi.handle(text, now)        # a voice command: the reply, or None = not about payments
    upi.feed(frame, now)                 # every frame (does nothing unless scanning)
    msg = upi.poll(now, can_speak)       # every frame: a UPIMessage to say, or None

Flow
    1. "Scan the QR code" / "who am I paying?" / "QR code padho"
       -> "Hold the QR code in front of the camera." SENSE looks for up to 25 s,
          with hints ("bring it closer", "the code is on your left").
    2. Read: "UPI payment code. Pay to Sharma Stores. UPI ID: sharma, at ok axis.
       Amount: 250 rupees." and the hand-off to the phone:
         * a phone is linked (dashboard > Settings > Phone for UPI): the payment
           appears on the phone's SENSE page with one big Pay button that opens
           the UPI app with everything filled in;
         * no phone: "Open your UPI app and pay to this UPI ID. Say spell it ..."
       Always: "Check the name your UPI app shows before you enter your PIN."
    3. The phone forwards the bank SMS / app notification (portal /pay/<token>/message):
       "250 rupees paid to Sharma Stores. That matches the code you scanned."
       A money REQUEST is called out as one ("this is a request ... not money coming to you").

SENSE never moves money, never asks for or hears a PIN, and never opens a
website from a QR code.
"""

import re
import time
from collections import namedtuple

from . import confirm, link, store

UPIMessage = namedtuple("UPIMessage", "text is_answer key")

SCAN_TIMEOUT_S = 25.0
LOOK_EVERY_S = 0.25          # QR decoding a few times a second is plenty
HINT_EVERY_S = 4.0
FIRST_HINT_S = 6.0           # nothing found yet: how to hold it
CHECK_DB_EVERY_S = 1.0
EXPECT_FOR_S = 15 * 60       # a payment message within 15 min is compared with the scan
SAFETY = "Check the name your UPI app shows before you enter your PIN."

# Whole words only: "secure", "manicure" and "procurement" contain "cure" (Whisper's
# mishearing of "QR"), and "check if the door is secure" started a QR scan.
_QR = r"(?:\b(?:q\.? ?r\b\.?|cure|queue ?are|q are|kyu ?aar)\b|क्यूआर|क्यू आर|क्यूआर कोड)"
_SCAN = re.compile(
    r"\b(?:scan|read|check|find|look at|what(?:'s| is) (?:on|in)|padho|padhna|dekho|scan karo)\b.{0,25}"
    + _QR + r"|" + _QR + r".{0,15}\b(?:scan|padho|dekho|check|read|karo)\b|"
    r"\b(?:payment|upi|pay(?:ment)?) (?:code|qr|scanner)\b|"
    r"\bwho am i paying\b|\bi (?:want|need) to (?:pay|make a payment)\b(?!\s+(?:attention|respects?|a visit|heed|tribute)\b)|\bhelp me pay\b|"
    r"\b(?:payment|paise?|pay(?:ment)?) (?:karna|karni|dena|dene) (?:hai|he|h)\b|"
    r"भुगतान करना|पेमेंट करना|पैसे देने|स्कैन करो|स्कैन", re.I)
_STOP = re.compile(r"\b(?:stop scanning|cancel (?:the )?(?:payment|scan|qr)|don'?t pay|do not pay|"
                   r"payment cancel|cancel karo|stop (?:the )?(?:payment|qr))\b|पेमेंट (?:रद्द|कैंसल)", re.I)
_SEND = re.compile(r"\b(?:send|open|put)\b.{0,12}\b(?:to|on|in)\b.{0,6}\b(?:my )?(?:phone|mobile)\b|"
                   r"\b(?:phone|mobile) (?:pe|par|mein) (?:bhejo|kholo)\b|फ़ोन पर भेजो|फोन पर भेजो", re.I)
_SPELL = re.compile(r"\bspell\b.{0,20}\b(?:it|upi|id|that|again)\b|\bspell (?:it|that)\b|\bletter by letter\b", re.I)
_REPEAT = re.compile(r"\b(?:repeat|say again|again|what was|tell me)\b.{0,10}\b(?:upi ?id|upi|payment|the qr|who i'?m paying)\b|"
                     r"\b(?:upi id|payment) (?:again|phir se|dobara)\b", re.I)
_STATUS = re.compile(r"\b(?:did|has|was|is)\b.{0,12}\b(?:payment|it|money|transaction)\b.{0,12}"
                     r"\b(?:go(?:ne)? through|went through|succe\w*|done|work(?:ed)?|paid|complete\w*)\b|"
                     r"\bpayment status\b|\blast payment\b|\b(?:payment|paise) (?:hua|hui|ho gaya|ho gayi|gaye|gaya)\b|"
                     r"पेमेंट हुआ|पेमेंट हो गया|पेमेंट गया|पैसे गए|पैसे चले गए", re.I)


# "Pay 100 rupees" / "pay rs 250" / "pay two hundred" / "100 rupaye bhejo": scan, and remember the
# amount. Whisper hears "rupees" as "rubles" (field test 21 Dec), so those count as rupees too.
_CUR = r"(?:rupees?|rupee|rubles?|roubles?|rupay\w*|rupaiy\w*|rupiya|rupaye|rupe|rs\.?|inr|bucks|₹|/-|रुपये|रुपए|रुपया|रूपये)"
_NUM_WORDS = (r"(?:(?:one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|fifteen|twenty|"
              r"thirty|forty|fifty|sixty|seventy|eighty|ninety|a|ek|do|teen|char|paanch|panch|das|bees|pachas|"
              r"pachaas|hundred|thousand|sau|hazaar|hazar|and)[ -]?)+")
_NUM = r"(?P<num>\d[\d,]*(?:\.\d{1,2})?|" + _NUM_WORDS + r")"
_PAY_AMOUNT = re.compile(
    r"^(?:please |i want to |i need to |i have to |help me |can you |let me |now )*pay (?:him |her |them |the shop "
    r"|the shopkeeper |it )?(?:" + _CUR + r" ?)?" + _NUM.replace("num", "num1") + r"(?: ?" + _CUR + r")?(?: only)?$|"
    r"\b(?:pay|give|transfer)\b(?! me\b).{0,20}?(?:" + _CUR + r" ?)?" + _NUM.replace("num", "num2") + r" ?" + _CUR + r"|"
    r"(?:" + _CUR + r" ?)?" + _NUM.replace("num", "num3") + r" ?" + _CUR
    + r" (?:pay|bhejo|bhej do|dena|de do|do|dene hain|ka payment|ka bhugtan|भेजो|दो|देने|का पेमेंट)", re.I)
_PAY_ALONE = re.compile(r"^(?:pay|pay now|pay karo|pay kar do|payment|पेमेंट करो)$", re.I)
_ONES = {"a": 1, "one": 1, "ek": 1, "two": 2, "do": 2, "three": 3, "teen": 3, "four": 4, "char": 4, "five": 5,
         "paanch": 5, "panch": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10, "das": 10,
         "eleven": 11, "twelve": 12, "fifteen": 15, "twenty": 20, "bees": 20, "thirty": 30, "forty": 40,
         "fifty": 50, "pachas": 50, "pachaas": 50, "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90}
_SCALE = {"hundred": 100, "sau": 100, "thousand": 1000, "hazaar": 1000, "hazar": 1000}


def _words_to_number(words):
    """'two hundred fifty' -> 250, 'paanch sau' -> 500, 'hundred' -> 100; None if not a number."""
    total, cur = 0, 0
    for w in re.split(r"[ -]+", words.strip()):
        if not w or w == "and":
            continue
        if w in _ONES:
            cur += _ONES[w]
        elif w in _SCALE:
            cur = max(cur, 1) * _SCALE[w]
            if _SCALE[w] >= 1000:
                total, cur = total + cur, 0
        else:
            return None
    n = total + cur
    return n or None


def wanted_amount(text):
    """'pay 100 rupees' -> '100.00'; 'pay two hundred' -> '200.00'; None when no amount is said."""
    m = _PAY_AMOUNT.search(_clean(text))
    if not m:
        return None
    raw = next(g for g in (m.group("num1"), m.group("num2"), m.group("num3")) if g)
    raw = raw.strip().replace(",", "")
    n = raw if re.fullmatch(r"\d+(?:\.\d{1,2})?", raw) else _words_to_number(raw.lower())
    return link.clean_amount(str(n)) if n else None


def _clean(text):
    t = (text or "").lower().replace("’", "'")
    t = re.sub(r"\s+", " ", t).strip(" .?!")
    return re.sub(r"^(?:sense|hey sense|ok sense|okay sense)[, ]+", "", t)


class UPIHelper:
    def __init__(self, conn, scanner=None, clock=time.time):
        self.conn = conn
        self.clock = clock
        store.migrate(conn)
        if scanner is None:
            from .scanner import QRScanner
            scanner = QRScanner()
        self.scanner = scanner
        self.available = True
        self.scanning = False
        self.scan_started = 0.0
        self._last_look = -1e9
        self._last_hint = -1e9
        self._sighting = None          # latest Sighting while scanning
        self._first_hint_done = False
        self.payment = None            # the last Payment read
        self.payment_at = 0.0
        self.handoff_id = None
        self._opened_said = False
        self._checked_db = -1e9
        self._out = []                 # UPIMessages waiting for poll()
        self.wanted = None             # "pay 100 rupees": the amount the user said ("100.00")

    # ------------------------------------------------------------ voice
    def match_command(self, text):
        t = _clean(text)
        if not t:
            return None
        if _STOP.search(t):
            return "STOP"
        if _SPELL.search(t) and self.payment is not None:
            return "SPELL"
        if _SEND.search(t):
            return "SEND"
        if _STATUS.search(t) and (self.payment is not None or "payment" in t or "पेमेंट" in t or "paise" in t):
            return "STATUS"
        if _REPEAT.search(t) and self.payment is not None:
            return "REPEAT"
        if _SCAN.search(t) or _PAY_ALONE.match(t) or wanted_amount(t):
            return "SCAN"
        return None

    def handle(self, text, now=None):
        cmd = self.match_command(text)
        if cmd is None:
            return None
        now = self.clock() if now is None else now
        if cmd == "SCAN":
            self.scanning, self.scan_started = True, now
            self._sighting, self._first_hint_done = None, False
            self._last_hint = now
            self.wanted = wanted_amount(text)
            start = f"Okay, {link.rupees(self.wanted)}. " if self.wanted else ""
            return start + ("Hold the QR code in front of the camera, about a foot away. "
                            "I'll tell you who it pays.")
        if cmd == "STOP":
            was = self.scanning
            self.scanning = False
            n = store.cancel_handoffs(self.conn)
            if n:
                self.handoff_id = None
                return "Okay, I've taken the payment off your phone."
            return "Okay, stopped scanning." if was else "Okay."
        if cmd == "SPELL":
            return f"The UPI ID is: {link.spelled_vpa(self.payment.vpa)}."
        if cmd == "REPEAT":
            return link.describe(self.payment)
        if cmd == "SEND":
            if self.payment is None or now - self.payment_at > store.HANDOFF_TTL_S:
                return "Scan the shop's QR code first. Say: scan the QR code."
            return self._handoff(now)
        if cmd == "STATUS":
            since = self.payment_at - 60 if self.payment is not None else now - EXPECT_FOR_S
            c = store.latest_confirmation(self.conn, since=since)
            if c is None:
                return ("I haven't had a payment message yet. Your UPI app shows whether it went through. "
                        "If your phone forwards bank messages to SENSE, I'll tell you as soon as one comes.")
            store.mark_spoken(self.conn, c["id"])
            return self._say_confirmation(c, now)
        return None

    # ------------------------------------------------------------ hand-off
    def _handoff(self, now):
        if not store.has_phone(self.conn):
            return ("To pay, open your UPI app and choose pay to UPI ID. Say: spell it, to hear the UPI ID "
                    "letter by letter. " + SAFETY)
        self.handoff_id = store.add_handoff(self.conn, self.payment, link.to_upi_uri(self.payment), now)
        self._opened_said = False
        if store.phone_online(self.conn, now):
            return "I've sent it to your phone. On the SENSE page, double-tap Pay to open your UPI app. " + SAFETY
        return ("I've sent it to your phone. Open the SENSE pay page on your phone in the next 5 minutes "
                "and double-tap Pay. " + SAFETY)

    def _read(self, text, now):
        result = link.parse_payload(text)
        self.scanning = False
        if isinstance(result, link.NotPayment):
            return result.text
        self.payment, self.payment_at = result, now
        said = link.describe(result) + self._amount_check(result)
        return said + " " + self._handoff(now)

    def _amount_check(self, p):
        """The amount the user asked for ("pay 100 rupees") against the code."""
        want, self.wanted = self.wanted, None
        if not want:
            return ""
        if p.amount:
            if float(p.amount) == float(want):
                return f" That matches the {link.rupees(want)} you said."
            return (f" Careful: you said {link.rupees(want)}, but this code asks for {link.rupees(p.amount)}. "
                    "Check with the shop before you pay.")
        if any(k == "sign" for k, _ in p.extra):     # a signed shop code: changing it can make the app refuse
            return f" Type {link.rupees(want)} in your UPI app."
        p.amount = want                              # a plain shop code: the amount goes to the UPI app
        return f" I've filled in {link.rupees(want)} for you."

    # ------------------------------------------------------------ camera
    def feed(self, frame, now=None, camera_moving=False):
        if not self.scanning:
            return
        now = self.clock() if now is None else now
        s = self._sighting
        every = LOOK_EVERY_S * 3 if s is not None and s.found else LOOK_EVERY_S   # unreadable code: slower retries
        if now - self._last_look < every:
            return
        self._last_look = now
        try:
            s = self.scanner.look(frame)
        except Exception as e:  # noqa: BLE001  (a bad frame must never stop SENSE)
            print(f"QR scan error: {e}")
            return
        if s.text:
            self._out = [m for m in self._out if m.key != "upi-hint"]
            self._out.append(UPIMessage(self._read(s.text, now), True, "upi-read"))
        else:
            self._sighting = s

    # ------------------------------------------------------------ messages
    def _say_confirmation(self, c, now):
        conf = confirm.Confirmation(c["kind"], c.get("amount") or "", c.get("party") or "")
        expected = self.payment if self.payment is not None and now - self.payment_at <= EXPECT_FOR_S else None
        if expected is None:   # SENSE restarted since the scan: the phone hand-off remembers it
            h = store.latest_handoff(self.conn, now - EXPECT_FOR_S)
            if h is not None:
                expected = link.Payment(vpa=h["vpa"], name=h["name"] or "", amount=h["amount"] or "")
        return confirm.speak(conf, expected)

    def _check_db(self, now):
        if now - self._checked_db < CHECK_DB_EVERY_S:
            return
        self._checked_db = now
        try:
            if self.handoff_id is not None and not self._opened_said:
                state, _ = store.handoff_state(self.conn, self.handoff_id)
                if state == "opened":
                    self._opened_said = True
                    self._out.append(UPIMessage("Your UPI app is opening on your phone. " + SAFETY, False,
                                                "upi-opened"))
                elif state in ("expired", "cancelled", "replaced", None):
                    self.handoff_id = None
            for c in store.unspoken(self.conn):
                store.mark_spoken(self.conn, c["id"])
                if now - c["received"] > 10 * 60:     # SENSE was off: old news, not said
                    continue
                key = "upi-request" if c["kind"] == "request" else f"upi-msg-{c['id']}"
                self._out.append(UPIMessage(self._say_confirmation(c, now), False, key))
        except Exception as e:  # noqa: BLE001
            print(f"UPI check error: {e}")

    def poll(self, now=None, can_speak=True):
        now = self.clock() if now is None else now
        if self.scanning:
            elapsed = now - self.scan_started
            s = self._sighting
            if elapsed > SCAN_TIMEOUT_S:
                self.scanning = False
                self._out.append(UPIMessage(
                    "I can see a QR code but couldn't read it. Try more light, or ask the shop for their UPI ID."
                    if s is not None and s.found else
                    "I couldn't find a QR code. Say: scan the QR code, to try again.", True, "upi-timeout"))
            elif s is not None and s.found and s.hint and now - self._last_hint >= HINT_EVERY_S:
                self._last_hint = now
                self._out.append(UPIMessage(s.hint, True, "upi-hint"))
            elif (s is None or not s.found) and not self._first_hint_done and elapsed >= FIRST_HINT_S:
                self._first_hint_done = True
                self._last_hint = now
                self._out.append(UPIMessage("I don't see a QR code yet. Hold it flat, facing the camera, "
                                            "and move it slowly.", True, "upi-hint"))
        self._check_db(now)
        if self._out and can_speak:
            return self._out.pop(0)
        return None


class _Disabled:
    available = False
    scanning = False

    def match_command(self, *a, **k):
        return None

    def handle(self, *a, **k):
        return None

    def feed(self, *a, **k):
        return None

    def poll(self, *a, **k):
        return None


def create(conn=None):
    """UPI help on memory_db's connection; never raises (SENSE runs without it)."""
    try:
        if conn is None:
            import memory_db
            conn = memory_db._get_conn()
        h = UPIHelper(conn)
        print("💳 UPI QR help on" + (" (phone linked)." if store.has_phone(conn) else
                                    " (no phone linked: dashboard > Settings)."))
        return h
    except Exception as e:  # noqa: BLE001
        print(f"💳 UPI QR help off ({e})")
        return _Disabled()
