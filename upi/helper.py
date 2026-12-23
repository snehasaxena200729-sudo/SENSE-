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
         * a phone is linked (dashboard > Settings > Payments on their phone): the payment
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

from . import confirm, guard, link, store

UPIMessage = namedtuple("UPIMessage", "text is_answer key")

SCAN_TIMEOUT_S = 25.0
DOUBLE_RECORD_S = 120        # a payment message this soon after one for the same UPI ID and amount is the same payment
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

# Scam guard (guard.py) commands.
_PAYEE = r"(?:shop|store|payee|person|upi ?id|upi|code|qr(?: code)?|merchant|vendor|dukaan|dukan)"
_ANYWAY = re.compile(r"\b(?:send|pay|open|put)\b.{0,15}\b(?:anyway|anyways|regardless|still)\b|"
                     r"\bi'?m sure\b.{0,15}\b(?:send|pay)\b|\b(?:phir bhi|fir bhi)\b.{0,12}\b(?:bhejo|bhej do|pay)\b|"
                     r"\b(?:bhejo|bhej do|pay karo)\b.{0,6}\b(?:phir bhi|fir bhi)\b|फिर भी भेजो", re.I)
_TRUST = re.compile(r"\b(?:trust|save|remember|add)\b (?:this|that|the) " + _PAYEE +
                    r"\b(?: (?:as|named|called) (?P<label>[\w .'-]{1,40}))?(?: (?:to|in) (?:my )?(?:trusted|contacts)\b.*)?$|"
                    r"\b(?:trust|save) (?:this|that|it)$|\bi trust (?:this|that|them|it)\b|"
                    r"\b(?:yeh|ye) (?:dukaan|dukan|shop) (?:yaad rakho|save karo)\b", re.I)
_UNTRUST = re.compile(r"\b(?:forget|remove|delete|untrust)\b (?:this|that|the) " + _PAYEE +
                      r"\b(?: from (?:my )?trusted\b.*)?$|\b(?:don'?t|do not|stop) trust(?:ing)? (?:this|that|it|them)\b|"
                      r"\buntrust\b", re.I)
_LIST_TRUSTED = re.compile(r"\bwho do i trust\b|\b(?:list|tell me|read|say|what are|who are)\b.{0,10}\btrusted\b|"
                           r"\btrusted (?:payees|contacts|shops|people|list)\b", re.I)
_WHY = re.compile(r"\bwhy\b.{0,30}\b(?:warn\w*|scam|careful|suspicious|held|hold|danger\w*|fake|not send|didn'?t send|"
                  r"stop\w*)\b|\bis (?:it|this|that)(?: code| payment)? (?:safe|a scam|fake|real|genuine|okay to pay|"
                  r"ok to pay|safe to pay)\b|\b(?:kya )?(?:ye|yeh) (?:safe|sahi|asli) hai\b|\bscam (?:hai|to nahi)\b", re.I)
_PAY_NAMED = re.compile(r"^(?:please |i want to |i need to |i have to |help me |can you |let me |now )*"
                        r"(?:pay|send money to|send (?:rs\.? ?|₹ ?)?\d[\d,]* (?:rupees? )?to|transfer (?:money )?to)\b", re.I)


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
        self.wanted_payee = None       # "pay Mom": the trusted payee the user named (a store row)
        self.verdict = None            # the scam guard's Verdict for self.payment
        self.held = False              # the guard held this payment back: "send it anyway" sends it
        self._learned = set()          # payment message ids already added to the history
        self._last_handoff = None      # (id, Payment) of the last hand-off, for the history

    def _trusted(self):
        try:
            return store.list_trusted(self.conn)
        except Exception as e:  # noqa: BLE001
            print(f"UPI trusted list error: {e}")
            return []

    # ------------------------------------------------------------ voice
    def match_command(self, text):
        t = _clean(text)
        if not t:
            return None
        if _STOP.search(t):
            return "STOP"
        # Scam-guard commands only in the minutes after a scan ("trust this" an hour later is about something else).
        recent = self.payment is not None and self.clock() - self.payment_at <= store.HANDOFF_TTL_S
        if recent and _ANYWAY.search(t):
            return "SEND_ANYWAY"
        if recent and _WHY.search(t):
            return "WHY"
        if recent and _UNTRUST.search(t):
            return "UNTRUST"
        if recent and _TRUST.search(t):
            return "TRUST"
        if _LIST_TRUSTED.search(t):
            return "LIST_TRUSTED"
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
        if _PAY_NAMED.match(t) and guard.find_label(t, self._trusted()) is not None:   # "pay mom", "pay sharma stores"
            return "SCAN"
        return None

    def _wanted(self, text):
        """(amount, trusted payee) from "pay Mom 500" / "pay 100 rupees"."""
        payee = guard.find_label(text, self._trusted()) if _PAY_NAMED.match(_clean(text)) or \
            re.search(r"\b(?:pay|bhejo|send|transfer|de do|dena)\b", _clean(text)) else None
        rest = _clean(text)
        if payee is not None:
            lab = re.escape(payee["label"].lower())
            rest = re.sub(r"(?:\bto )?\b" + lab + r"(?:'s)?\b", " ", rest)
            rest = re.sub(r" +", " ", rest).strip()
        return wanted_amount(rest), payee

    def handle(self, text, now=None):
        cmd = self.match_command(text)
        if cmd is None:
            return None
        now = self.clock() if now is None else now
        if cmd == "SCAN":
            self.scanning, self.scan_started = True, now
            self._sighting, self._first_hint_done = None, False
            self._last_hint = now
            self.wanted, self.wanted_payee = self._wanted(text)
            to = f" to {self.wanted_payee['label']}" if self.wanted_payee else ""
            start = f"Okay, {link.rupees(self.wanted)}{to}. " if self.wanted else (f"Okay, paying {self.wanted_payee['label']}. "
                                                                              if self.wanted_payee else "")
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
        if cmd in ("SEND", "SEND_ANYWAY"):
            if self.payment is None or now - self.payment_at > store.HANDOFF_TTL_S:
                return "Scan the shop's QR code first. Say: scan the QR code."
            if self.held and cmd == "SEND":
                return ("I held this payment back because it could be a scam. " + " ".join(self.verdict.reasons) +
                        " If you're sure, say: send it anyway.")
            if self.held:
                self.held = False
                return "Okay, you've decided. " + self._handoff(now)
            return self._handoff(now)
        if cmd == "WHY":
            v = self.verdict
            if v is None:
                return "I haven't checked a code yet."
            if v.level in ("danger", "caution"):
                first = "This code could be a scam. " if v.level == "danger" else "This code needs a check. "
                return first + " ".join(v.reasons)
            return "I found nothing wrong with this code. " + guard.say(v)[1] + " " + SAFETY
        if cmd == "TRUST":
            return self._trust(text, now)
        if cmd == "UNTRUST":
            n = store.remove_trusted(self.conn, vpa=self.payment.vpa)
            return ("Okay, I've taken it off your trusted payees." if n else
                    "This UPI ID isn't in your trusted payees.")
        if cmd == "LIST_TRUSTED":
            rows = self._trusted()
            if not rows:
                return ("You have no trusted payees yet. Add family on the SENSE dashboard, or after scanning a "
                        "shop's code say: trust this shop.")
            names = [r["label"] for r in rows]
            more = f", and {len(names) - 10} more" if len(names) > 10 else ""
            return f"Your trusted payees: {', '.join(names[:10])}{more}."
        if cmd == "STATUS":
            since = self.payment_at - 60 if self.payment is not None else now - EXPECT_FOR_S
            c = store.latest_confirmation(self.conn, since=since)
            if c is None:
                return ("I haven't had a payment message yet. Your UPI app shows whether it went through. "
                        "If your phone forwards bank messages to SENSE, I'll tell you as soon as one comes.")
            store.mark_spoken(self.conn, c["id"])
            return self._say_confirmation(c, now)
        return None

    def _trust(self, text, now):
        m = _TRUST.search(_clean(text))
        label = (m.group("label") or "").strip() if m and m.groupdict().get("label") else ""
        label = link.nice_name(label) if label else link.nice_name(self.payment.name)
        if not label:
            return "This code has no name. Say: save this payee as, and then a name, like: save this payee as milkman."
        try:
            store.add_trusted(self.conn, label, vpa=self.payment.vpa, payee_name=self.payment.name,
                              source="voice", now=now)
        except ValueError as e:
            return str(e)
        warn = " You saved it even though I warned you, so check it with them in person." if \
            self.verdict is not None and self.verdict.level == "danger" else ""
        if self.verdict is not None:
            self.verdict.known_as = label
        return f"Okay, {label} is now a trusted payee. Next time I'll tell you it's them.{warn}"

    # ------------------------------------------------------------ hand-off
    def _handoff(self, now):
        if not store.has_phone(self.conn):
            return ("To pay, open your UPI app and choose pay to UPI ID. Say: spell it, to hear the UPI ID "
                    "letter by letter. " + SAFETY)
        warning = guard.spoken_warning(self.verdict) if self.verdict is not None else ""
        self.handoff_id = store.add_handoff(self.conn, self.payment, link.to_upi_uri(self.payment), now, warning)
        self._last_handoff = (self.handoff_id, self.payment)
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
        want, payee = self.wanted, self.wanted_payee
        self.wanted_payee = None
        said = link.describe(result) + self._amount_check(result)
        try:
            v = guard.check(result, self._trusted(), store.paid_history(self.conn, now - store.PAID_KEEP_S), now,
                            wanted_payee=payee, amount=want)
        except Exception as e:  # noqa: BLE001  (the guard must never stop a payment being read)
            print(f"UPI scam guard error: {e}")
            v = None
        self.verdict, self.held = v, False
        if v is None:
            return said + " " + self._handoff(now)
        if payee is not None and not (payee.get("vpa") or payee.get("phone")) and v.level != "danger":
            said += (f" I don't have {guard.possessive(payee['label'])} UPI ID saved, so I can't check this is theirs.")
        phone = store.has_phone(self.conn)
        before, after = guard.say(v, has_phone=phone)
        if v.hold:
            self.held = phone
            out = before + " " + said
            if not phone:
                out += " " + SAFETY
            return out
        return said + (" " + after if after else "") + " " + self._handoff(now)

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
        self._learn(c, conf, expected, now)
        return confirm.speak(conf, expected)

    def _learn(self, c, conf, expected, now):
        """A "paid" message goes into the payment history the scam guard checks against."""
        if conf.kind != "paid" or c.get("id") in self._learned:
            return
        self._learned.add(c.get("id"))
        try:
            vpa = name = ""
            if expected is not None and confirm.same_party(conf.party, expected) is not False and \
                    (not expected.amount or not conf.amount or expected.amount == conf.amount):
                vpa, name = expected.vpa, expected.name
            elif "@" in (conf.party or ""):
                vpa = conf.party
            if not vpa:
                return
            hid = None
            if self._last_handoff and self._last_handoff[1].vpa.lower() == vpa.lower():
                hid = self._last_handoff[0]
            if hid is None:   # the same message forwarded twice (SMS and app notification)
                for h in store.paid_history(self.conn, now - DOUBLE_RECORD_S):
                    if h["vpa"] == vpa.lower() and (h.get("amount") or "") == (conf.amount or ""):
                        return
            store.record_paid(self.conn, vpa, name, conf.amount, now, "message", hid)
        except Exception as e:  # noqa: BLE001
            print(f"UPI history error: {e}")

    def _check_db(self, now):
        if now - self._checked_db < CHECK_DB_EVERY_S:
            return
        self._checked_db = now
        try:
            if self.handoff_id is not None and not self._opened_said:
                state, _ = store.handoff_state(self.conn, self.handoff_id)
                if state == "opened":
                    self._opened_said = True
                    if self._last_handoff and self._last_handoff[0] == self.handoff_id:
                        p = self._last_handoff[1]
                        store.record_paid(self.conn, p.vpa, p.name, p.amount, now, "opened", self.handoff_id)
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
