"""upi/link.py - what a payment QR code says, and how SENSE says it.

A shop's QR code holds one of two things:

* a UPI link:   upi://pay?pa=sharma@okaxis&pn=Sharma%20Stores&am=250.00&cu=INR
* a Bharat QR:  an EMVCo text ("000201010211...") whose fields hold the shop's
                name (tag 59), the amount (tag 54) and, in one of the account
                fields (tags 26 to 51), its UPI ID.

parse_payload() turns either into a Payment, or explains what else it is ("a
website link, not a payment code"). to_upi_uri() builds the link for the phone
again from the checked fields only, so nothing else from the code (a script, a
web address, an odd parameter) ever reaches the phone.

SENSE never moves money. The phone's own UPI app shows the payee and asks for
the PIN, as it always does.
"""

import re
import urllib.parse
from dataclasses import dataclass, field

# name@handle. The handle is the bank or app ("okaxis", "ybl", "paytm").
VPA_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{1,255}@[A-Za-z][A-Za-z0-9.-]{1,63}$")
VPA_IN_TEXT = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{1,255}@[A-Za-z][A-Za-z0-9]{1,63}")
AMOUNT_RE = re.compile(r"^[0-9]{1,7}(?:\.[0-9]{1,2})?$")      # [0-9], not \d: \d also takes Arabic and Hindi digits
# Merchant fields kept for the UPI app: a verified shop's code is signed ("sign", "orgid"),
# and some apps limit or warn about a shop payment without them. Never "url" (a web link).
KEEP_FIELDS = ("mam", "tid", "mode", "purpose", "orgid", "mid", "msid", "mtid", "sign", "qrmedium")
SAFE_VALUE = re.compile(r"^[A-Za-z0-9+/=._:-]{1,512}$")
MAX_NAME = 60
MAX_NOTE = 80

# Bank / app handles people hear often. Anything else is read as written.
HANDLES = {
    "okaxis": "ok axis", "okhdfcbank": "ok HDFC bank", "okicici": "ok ICICI", "oksbi": "ok SBI",
    "ybl": "Y B L, PhonePe", "ibl": "I B L, PhonePe", "axl": "A X L, PhonePe", "paytm": "Paytm",
    "ptyes": "P T yes, Paytm", "ptaxis": "P T axis, Paytm", "pthdfc": "P T HDFC, Paytm", "ptsbi": "P T SBI, Paytm",
    "upi": "U P I", "apl": "A P L, Amazon Pay", "yapl": "Y A P L, Amazon Pay", "axisbank": "axis bank",
    "sbi": "S B I", "icici": "I C I C I", "hdfcbank": "HDFC bank", "kotak": "Kotak", "jupiteraxis": "Jupiter axis",
    "fbl": "F B L", "idfcbank": "I D F C bank", "barodampay": "Baroda M Pay", "pnb": "P N B",
}


@dataclass
class Payment:
    vpa: str                       # UPI ID, "sharma@okaxis"
    name: str = ""                 # payee name as written in the code ("Sharma Stores")
    amount: str = ""               # "250.00", or "" when the user types it in the app
    note: str = ""                 # "tn": what the payment is for
    merchant_code: str = ""        # "mc": the shop category, for the UPI app
    ref: str = ""                  # "tr": the shop's bill number
    source: str = "upi"            # "upi" link or "bharatqr"
    warnings: list = field(default_factory=list)
    amount_raw: str = ""           # the amount exactly as written (a signed code is checked against it)
    extra: list = field(default_factory=list)   # merchant fields the UPI app checks (sign, orgid, mode...)

    @property
    def key(self):
        return (self.vpa.lower(), self.amount)


@dataclass
class NotPayment:
    kind: str                      # "website", "collect", "text", "invalid"
    text: str                      # what SENSE says


def _clean_text(value, limit):
    value = "".join(ch for ch in (value or "") if ch.isprintable())
    value = re.sub(r"\s+", " ", value).strip()
    return value[:limit]


def clean_amount(value):
    """'250', '250.5', '250.00' -> '250.00'. Anything else (negative, words, 0) -> ''."""
    v = (value or "").strip()
    if re.fullmatch(r"[0-9]{1,3}(?:,[0-9]{2,3})*,[0-9]{3}(?:\.[0-9]*)?", v):    # 1,50,000 or 150,000; not "1,2,5"
        v = v.replace(",", "")
    m = re.fullmatch(r"([0-9]*)\.([0-9]{0,2})0*", v)        # "250.", ".50", "250.000" are clear enough
    if m and (m.group(1) or m.group(2)):
        v = f"{m.group(1) or '0'}.{m.group(2) or '0'}"
    if not AMOUNT_RE.match(v):
        return ""
    if float(v) <= 0:
        return ""
    return f"{float(v):.2f}"


def _from_upi_uri(text):
    try:
        parsed = urllib.parse.urlsplit(text.strip())
    except ValueError:
        return NotPayment("invalid", "This QR code could not be read as a payment code.")
    action = (parsed.netloc or parsed.path.strip("/")).lower()
    q = {}
    for k, vals in urllib.parse.parse_qs(parsed.query, keep_blank_values=True).items():
        q.setdefault(k.lower(), []).extend(vals)            # "pa", "PA" and "Pa" are all in use

    def one(k):
        return (q.get(k) or [""])[0]

    if action in ("collect", "mandate"):
        return NotPayment("collect", "Careful. This code asks you to approve a money request or an auto pay. "
                          "Scanning a QR code never gives you money. Don't enter your PIN unless you meant to pay.")
    if action != "pay":
        return NotPayment("invalid", "This looks like a UPI code, but not a payment one. I won't send it to your phone.")
    vpa = one("pa").strip()
    if not VPA_RE.match(vpa):
        return NotPayment("invalid", "This payment code has no valid UPI ID, so I won't send it to your phone.")
    if len({v.strip().lower() for v in q["pa"]}) > 1:       # apps differ on which one they'd pay
        return NotPayment("invalid", "Careful. This payment code names two different UPI IDs, so I can't tell who it "
                          "pays. I won't send it to your phone.")
    raw_amount = one("am").strip()
    p = Payment(vpa=vpa, name=_clean_text(one("pn"), MAX_NAME), amount=clean_amount(raw_amount),
                note=_clean_text(one("tn"), MAX_NOTE), merchant_code=re.sub(r"\D", "", one("mc"))[:4],
                ref=re.sub(r"[^A-Za-z0-9._-]", "", one("tr"))[:35], source="upi")
    if len({clean_amount(v) for v in q.get("am", [])}) > 1:
        p.amount = ""
    if p.amount and AMOUNT_RE.match(raw_amount):
        p.amount_raw = raw_amount
    for k in KEEP_FIELDS:
        if SAFE_VALUE.match(one(k)):
            p.extra.append((k, one(k)))
    cur = one("cu").strip().upper()
    if cur and cur != "INR":
        p.warnings.append(f"The amount is in {_clean_text(cur, 10)}, not rupees, so I left it out.")
        p.amount = p.amount_raw = ""          # never 100 dollars sent on as 100 rupees
    elif raw_amount and not p.amount and not re.fullmatch(r"0*\.?0*", raw_amount):     # "am=0" is how some shops say "you choose"
        p.warnings.append("The amount in this code is not a valid number, so I left it out.")
    return p


# --------------------------------------------------------------- Bharat QR (EMVCo)
def _tlv(text):
    """'5904ABCD...' -> {'59': 'ABCD', ...}. None if it isn't a clean TLV text."""
    out, i = {}, 0
    while i < len(text):
        if i + 4 > len(text) or not text[i:i + 4].isdigit():
            return None
        tag, n = text[i:i + 2], int(text[i + 2:i + 4])
        val = text[i + 4:i + 4 + n]
        if len(val) != n:
            return None
        out[tag] = val
        i += 4 + n
    return out


def _tlv_bytes(text):
    """The same, for codes that count a Hindi shop name in bytes instead of letters."""
    if text.isascii():
        return None
    fields = _tlv(text.encode("utf-8").decode("latin-1"))
    return fields and {k: v.encode("latin-1").decode("utf-8", "ignore") for k, v in fields.items()}


def _from_emv(text):
    fields = _tlv(text.strip()) or _tlv_bytes(text.strip())
    if not fields or fields.get("00") != "01":
        return None
    vpa = ""
    for tag in range(26, 52):
        sub = _tlv(fields.get(f"{tag:02d}", "")) or {}
        for v in sub.values():
            if VPA_RE.match(v.strip()):
                vpa = v.strip()
                break
        if vpa:
            break
    if not vpa:
        return NotPayment("invalid", "This is a card payment code without a UPI ID. "
                          "Ask the shop for their UPI QR code or UPI ID.")
    p = Payment(vpa=vpa, name=_clean_text(fields.get("59", ""), MAX_NAME),
                amount=clean_amount(fields.get("54", "")), merchant_code=re.sub(r"\D", "", fields.get("52", ""))[:4],
                source="bharatqr")
    if fields.get("53") and fields["53"] != "356":   # ISO 4217: 356 = rupee
        p.warnings.append("The amount in this code is not in rupees, so I left it out.")
        p.amount = ""
    return p


def parse_payload(text):
    """Whatever a QR code held -> Payment or NotPayment."""
    t = (text or "").strip("\ufeff\u200b\x00 \t\r\n")
    if not t:
        return NotPayment("invalid", "I found a QR code but couldn't read it.")
    low = t.lower()
    for app in ("tez://upi/", "phonepe://", "paytmmp://", "gpay://upi/", "bhim://"):    # one app's own link: same fields
        if low.startswith(app):
            t = "upi://" + t[len(app):]
            low = t.lower()
            break
    if low.startswith("upi:"):
        return _from_upi_uri(t)
    if t[:6] == "000201":
        p = _from_emv(t)
        if p is not None:
            return p
    if low.startswith(("http://", "https://", "www.")):
        try:
            host = urllib.parse.urlsplit(t if "://" in t else "https://" + t).hostname or "a website"
        except ValueError:
            host = "a website"
        return NotPayment("website", f"This QR code is a website link to {spoken_host(host)}, not a payment code. "
                          "I won't open it.")
    if VPA_RE.match(t):     # some stickers hold just the UPI ID
        return Payment(vpa=t, source="upi")
    if low.startswith("wifi:"):         # never read a password out in a shop
        return NotPayment("text", "This QR code is a Wi-Fi login, not a payment code.")
    if low.startswith(("begin:vcard", "mecard:")):
        return NotPayment("text", "This QR code is a contact card, not a payment code.")
    return NotPayment("text", "This QR code is not a payment code. It says: " + _clean_text(t, 120))


def to_upi_uri(p):
    """The link for the phone, rebuilt from checked fields only."""
    params = [("pa", p.vpa)]
    if p.name:
        params.append(("pn", p.name))
    if p.amount:
        params.append(("am", p.amount_raw or p.amount))
    params.append(("cu", "INR"))
    if p.note:
        params.append(("tn", p.note))
    if p.merchant_code:
        params.append(("mc", p.merchant_code))
    if p.ref:
        params.append(("tr", p.ref))
    params.extend(p.extra)
    return "upi://pay?" + urllib.parse.urlencode(params, quote_via=urllib.parse.quote)


# --------------------------------------------------------------- speech
def spoken_host(host):
    host = host.lower()
    host = host[4:] if host.startswith("www.") else host
    return host.replace(".", " dot ")


def _chunk(word):
    """'9876543210' -> '98765 43210' so a phone number is read in groups, not as billions."""
    return re.sub(r"\d{4,}", lambda m: " ".join(m.group(0)[i:i + 5] for i in range(0, len(m.group(0)), 5)), word)


def spoken_vpa(vpa):
    """'sharma.stores@okaxis' -> 'sharma dot stores, at ok axis'."""
    user, _, handle = vpa.partition("@")
    user = _chunk(user).replace(".", " dot ").replace("_", " underscore ").replace("-", " dash ")
    return f"{re.sub(' +', ' ', user).strip()}, at {HANDLES.get(handle.lower(), handle)}"


def spelled_vpa(vpa):
    """Letter by letter, for writing it down: 's, h, a, r, m, a, at, o, k, a, x, i, s'."""
    names = {".": "dot", "@": "at", "_": "underscore", "-": "dash"}
    return ", ".join(names.get(ch, ch.upper() if ch.isalpha() else ch) for ch in vpa)


def rupees(amount):
    """'250.00' -> '250 rupees'; '99.50' -> '99 rupees 50 paise'; '1.00' -> '1 rupee'."""
    if not amount:
        return ""
    r, _, p = f"{float(amount):.2f}".partition(".")
    r_i = int(r)
    out = f"{r_i:,} rupee{'s' if r_i != 1 else ''}" if r_i else ""
    if p != "00":
        out = (out + " " if out else "") + f"{int(p)} paise"
    return out


def nice_name(name):
    """'SHARMA GENERAL STORE' -> 'Sharma General Store' (the speech voice can spell out capitals)."""
    if name and (name.isupper() or name.islower()):
        return " ".join(w.capitalize() for w in name.split())
    return name or ""


def describe(p):
    """What SENSE says after a scan."""
    who = f"Pay to {nice_name(p.name)}." if p.name else "This code has no shop name, only a UPI ID."
    parts = [f"UPI payment code. {who}", f"UPI ID: {spoken_vpa(p.vpa)}."]
    if p.amount:
        parts.append(f"Amount: {rupees(p.amount)}.")
    else:
        parts.append("No amount in the code; you'll type it in your UPI app." if not p.warnings else
                     "You'll type the amount in your UPI app.")
    if p.note:
        parts.append(f"Note: {p.note}.")
    parts.extend(p.warnings)
    return " ".join(parts)


# iPhone: a plain upi:// link shows no app picker (it can even open WhatsApp), so the
# phone page offers each app's own link. Android: upi:// shows the installed UPI apps.
IOS_APPS = (("Google Pay", "tez://upi/pay?"), ("PhonePe", "phonepe://pay?"), ("Paytm", "paytmmp://upi/pay?"))


def app_links(uri):
    """upi://pay?... -> [("Google Pay", "tez://upi/pay?..."), ...] for an iPhone."""
    if not uri.startswith("upi://pay?"):
        return []
    query = uri[len("upi://pay?"):]
    return [(name, prefix + query) for name, prefix in IOS_APPS]
