"""upi/guard.py - the UPI scam guard: is this QR code safe to pay?

Before SENSE hands a scanned payment to the phone, check() compares it with what
SENSE knows:

    trusted payees   family and friends added on the dashboard (name + UPI ID or
                     phone number), and shops the user saved by voice ("trust this shop")
    past payments    every payment SENSE saw go out (store.upi_paid)

and returns a Verdict:

    level   "known"    a trusted payee or one paid before, nothing odd
            "new"      never paid before, nothing odd
            "caution"  something to check (an unusual amount, a name that changed,
                       a payment made twice in a few minutes...)
            "danger"   looks like a scam: SENSE does NOT send it to the phone until
                       the user says "send it anyway"
    codes   why, as short names (tests and the dashboard use them)
    reasons the sentences SENSE says

What counts as a scam sign (each one is a code):

    lookalike       a UPI ID one or two letters away from a trusted payee's
                    (sharrna@okaxis for sharma@okaxis, 0 for o, rn for m): a fake
                    sticker over a shop's real code
    impersonation   the name of a trusted payee or regular shop, but a UPI ID SENSE
                    has never seen for them
    scam_words      "refund", "cashback", "KYC", "customer care", "lottery",
                    "receive money", "police"... in the name or note
    brand_personal  a bank, company or government name on a personal UPI ID
    mixed_script    Latin letters mixed with Cyrillic or Greek look-alikes
    wanted_mismatch the user said "pay Mom" and this isn't Mom's UPI ID
    name_unchecked  the name of someone saved with only a phone number, on a UPI ID that
                    isn't that number (caution)
    handle_changed  a regular payee's name before the @, at a different bank (caution)
    name_changed    a known UPI ID whose name is now different (caution)
    unusual_amount  much more than the user usually pays this payee (caution; an
                    extra zero is named as such)
    big_new         a large amount to someone never paid before (caution)
    over_limit      above the usual UPI limit of 1 lakh rupees a payment (caution)
    repeat          the same payee was paid a few minutes ago (caution)
    no_name         an unknown code with no payee name in it (caution)

SENSE never moves money and never blocks a payment for good: the user decides.
"""

import difflib
import re
import statistics
import unicodedata
from dataclasses import dataclass, field

from .link import nice_name, rupees, spoken_vpa
from .store import phone_digits

REPEAT_WINDOW_S = 15 * 60       # the same payee paid again within 15 minutes: "are you paying twice?"
BIG_NEW = 10_000.0              # rupees: a large first payment to someone unknown
UPI_LIMIT = 100_000.0           # the usual UPI limit per payment
UNUSUAL_RATIO = 3.0             # more than 3x the most ever paid to this payee...
UNUSUAL_MIN_GAP = 300.0         # ...and at least 300 rupees more

DANGER = ("wanted_mismatch", "lookalike", "impersonation", "scam_words", "brand_personal", "mixed_script")
CAUTION = ("handle_changed", "name_unchecked", "name_changed", "unusual_amount", "repeat", "over_limit", "big_new", "no_name")

# ------------------------------------------------------------------ words
# Phrases scammers put in a QR's name or note. Whole words, any case. A QR code never
# gives you money, banks never take a "KYC fee" by UPI, and police never ask for a UPI payment.
_SCAM = re.compile(
    r"\b(?:refunds?|refund(?:ed|ing)?|re fund|reversal|cash ?back|cash ?bak|reward(?:s)?|prizes?|lotter(?:y|ies)|lucky ?draw|"
    r"winners?|jackpot|inaam|inam|kyc|k\.y\.c|re-?kyc|customer ?care|customer ?support|customer ?service|"
    r"(?:phone ?pe|paytm|google ?pay|g ?pay|bhim|upi|amazon ?pay) ?(?:care|support|help|team|kyc|agent|office)|bank manager|"
    r"(?:traffic|e) ?challan|court fine|bijli (?:bill|office|board|vibhag)|accept (?:payment|money)|(?:money|payment|cash) receive|"
    r"help ?line|helpdesk|help desk|support ?team|tech ?support|bank ?officer|police|cyber ?cell|cyber ?crime|"
    r"income ?tax|customs|arrest|warrant|penalty|otp|upi ?pin|atm ?pin|processing ?fee|registration ?fee|"
    r"verification ?fee|verify (?:your )?(?:account|kyc|upi)|account ?(?:block(?:ed)?|suspend(?:ed)?|verification)|"
    r"receive (?:money|cash|payment|rs|₹|inr)|to receive|receiving (?:money|payment)|get (?:money|cash)|"
    r"claim (?:your )?(?:prize|reward|money|cash|refund|gift)|scratch ?card|electricity (?:disconnect\w*|cut)|"
    r"power ?cut|sim ?block\w*|aadhaa?r ?(?:update|link)|pan ?(?:update|link)|army ?officer|"
    r"work ?from ?home|task ?(?:job|income)|double (?:your )?money|loan ?approv\w*|instant ?loan)\b"
    r"|\b(?:paise?|paisa|rupay\w*) (?:paane|pane|milenge|milega|prapt)\b|\b(?:inaam|inam|lottery) (?:jeeta|jeete|mila)\b"
    r"|इनाम|लॉटरी|रिफंड|कैशबैक|केवाईसी|पैसे पाने|पैसा पाने|पैसे प्राप्त|राशि प्राप्त|प्राप्त करने|पुलिस|जुर्माना", re.I)

# On their own these are scam words, but they are also in ordinary shop names ("Prize Bakery",
# "Police Canteen", "Winner Sports"): with a shop word in the name, and nothing in the note, they pass.
_WEAK = re.compile(r"(?:prizes?|winners?|rewards?|police|customs|penalty|warrant|jackpot|inaam|inam|help ?line|power ?cut)$", re.I)
_SHOP_WORD = re.compile(r"\b(?:bakery|sports?|gym|canteen|sweets?|cafe|restaurant|dhaba|medicals?|medicos|pharmacy|chemists?|"
                        r"tailors?|salon|parlou?r|dairy|kirana|general|garments?|textiles?|footwear|shoes|electricals?|"
                        r"electronics|hardware|stationery|books?|toys|jewell?ers|mobiles?|tea|juice|fruits?|vegetables?|"
                        r"hotel|studio|furniture|opticals?|clearing)\b", re.I)
# In the UPI ID itself: "refund.dept@ybl", "customercare99@paytm". "kyc" only as its own word ("skycafe").
_SCAM_ID = re.compile(r"refund|cashback|lottery|luckydraw|customercare|customersupport|helpline|helpdesk|"
                      r"(?:^|[^a-z])kyc(?![a-z]*cafe)|(?:sbi|hdfc|icici|axis|paytm|phonepe|bank)[._-]?kyc", re.I)

# Names of banks, payment apps, companies and the government. On a code with a personal
# UPI ID (a phone number, or a name that isn't the organisation's) they are a scam sign.
_ORGS = {
    "sbi": ("sbi", "statebank"), "state bank": ("sbi", "statebank"), "hdfc": ("hdfc",), "icici": ("icici",),
    "axis bank": ("axis",), "kotak bank": ("kotak",), "kotak mahindra": ("kotak",),
    "punjab national bank": ("pnb",), "pnb": ("pnb",), "bank of baroda": ("bob", "baroda"),
    "canara bank": ("canara",), "rbi": ("rbi",), "reserve bank": ("rbi",), "npci": ("npci",),
    "uidai": ("uidai",), "aadhaar": ("uidai",), "aadhar": ("uidai",), "government": ("gov",), "govt": ("gov",),
    "ministry": ("gov",), "pm kisan": ("pmkisan", "gov"), "pm cares": ("pmcares", "gov"),
    "income tax": ("incometax", "gov"), "irctc": ("irctc",), "lic": ("lic",), "electricity board": ("electricity",),
}
# Shops often carry a brand's name ("Airtel Gallery", "Jio Point", "Paytm recharge"), so only
# banks, the government and the like are listed: they never take payments on a personal UPI ID.
_ORG_RE = re.compile(r"\b(" + "|".join(re.escape(k) for k in sorted(_ORGS, key=len, reverse=True))
                     + r")(?:bank)?\b", re.I)
# Bank handles any person gets from Google Pay, PhonePe or Amazon Pay: "sbi.help@ybl" is a person, not SBI.
_PERSONAL_HANDLES = {"okaxis", "okhdfcbank", "okicici", "oksbi", "ybl", "ibl", "axl", "apl", "yapl", "ptyes", "ptaxis",
                     "pthdfc", "ptsbi"}
SURE_AFTER = 3        # payments before an unsaved payee that looks like a known one stops being questioned
_SIGNED = {"sign", "orgid", "mid"}        # a registered merchant's code carries these

# Words that say what kind of shop it is, not which one ("Sharma Stores" and "Sharma General
# Store" are the same shop; "Gupta Stores" is not).
_GENERIC = {"store", "stores", "shop", "shoppe", "general", "the", "and", "enterprises", "enterprise", "traders",
            "trader", "trading", "mart", "supermarket", "kirana", "co", "company", "pvt", "ltd", "private",
            "limited", "services", "service", "centre", "center", "agency", "agencies", "sons", "brothers", "bros",
            "mr", "mrs", "ms", "shri", "sri", "smt", "dr", "ji", "bhai", "and", "&", "corner", "point"}

# Letters a fake UPI ID swaps for ones that look or sound the same on a sticker or in speech.
_CONFUSE = [("rn", "m"), ("vv", "w"), ("cl", "d"), ("0", "o"), ("1", "l"), ("i", "l"), ("|", "l"),
            ("5", "s"), ("8", "b"), ("3", "e"), ("4", "a"), ("7", "t"), ("2", "z"), ("6", "g"), ("9", "g")]


@dataclass
class Verdict:
    level: str = "new"
    codes: list = field(default_factory=list)
    reasons: list = field(default_factory=list)
    known_as: str = ""             # the trusted label or the name paid before ("Mom", "Sharma Stores")
    times_paid: int = 0

    @property
    def hold(self):
        """Don't send it to the phone until the user says "send it anyway"."""
        return self.level == "danger"

    def add(self, code, reason):
        if code not in self.codes:
            self.codes.append(code)
            self.reasons.append(reason)

    def finish(self):
        if any(c in DANGER for c in self.codes):
            self.level = "danger"
        elif any(c in CAUTION for c in self.codes):
            self.level = "caution"
        elif self.known_as or self.times_paid:
            self.level = "known"
        else:
            self.level = "new"
        # Most serious first.
        order = {c: i for i, c in enumerate(DANGER + CAUTION)}
        pairs = sorted(zip(self.codes, self.reasons), key=lambda p: order.get(p[0], 99))
        self.codes = [c for c, _ in pairs]
        self.reasons = [r for _, r in pairs]
        return self


# ------------------------------------------------------------------ helpers
def _letters(s):
    return re.sub(r"[^a-z0-9]", "", (s or "").lower())


_LEET = str.maketrans("0134578$@", "oieastbsa")


def _readings(text):
    """The ways a person could read a name written to slip past a word check: as it is, with
    "KYC_UPDATE2024" taken apart, with "R3FUND" as letters, and with "R E F U N D" joined."""
    t = unicodedata.normalize("NFKC", text or "")
    t = "".join(ch for ch in unicodedata.normalize("NFD", t) if not "\u0300" <= ch <= "\u036f")
    t = unicodedata.normalize("NFC", t)
    apart = re.sub(r"[_\-./|*~+:]+", " ", t)
    apart = re.sub(r"(?<=[A-Za-z])(?=\d)|(?<=\d)(?=[A-Za-z])|(?<=[a-z])(?=[A-Z])", " ", apart)
    apart = re.sub(r"\s+", " ", apart).strip()
    leet = " ".join(w.translate(_LEET) if re.search(r"[A-Za-z]", w) else w for w in re.split(r"[\s_\-./|]+", t))
    joined = re.sub(r"\b(?:[A-Za-z0-9] ){2,}[A-Za-z0-9]\b", lambda m: m.group(0).replace(" ", "").translate(_LEET),
                    re.sub(r"\s+", " ", re.sub(r"[_\-./|*~+:]+", " ", t)))
    out = []
    for x in (t, apart, leet, joined):
        if x and x not in out:
            out.append(x)
    return out


def _scam_word(name, note):
    """The scam word in a payee's name or note ("" when there is none)."""
    for where, text in (("note", note), ("name", name)):
        for x in _readings(text):
            for m in _SCAM.finditer(x):
                if where == "name" and _WEAK.match(m.group(0)) and _SHOP_WORD.search(x):
                    continue
                return m.group(0)
    return ""


def skeleton(user):
    """What a UPI ID's name part looks like, with look-alike letters made the same:
    'sharrna.st0res' -> 'shamastoes'... used only to compare two IDs."""
    s = _letters(user)
    for a, b in _CONFUSE:
        s = s.replace(a, b)
    return s


def _distance(a, b, limit=3):
    """Damerau-Levenshtein (adjacent swaps count as one), stopping early above `limit`."""
    if abs(len(a) - len(b)) > limit:
        return limit + 1
    prev2, prev = None, list(range(len(b) + 1))
    for i in range(1, len(a) + 1):
        cur = [i] + [0] * len(b)
        for j in range(1, len(b) + 1):
            cost = 0 if a[i - 1] == b[j - 1] else 1
            cur[j] = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + cost)
            if prev2 is not None and i > 1 and j > 1 and a[i - 1] == b[j - 2] and a[i - 2] == b[j - 1]:
                cur[j] = min(cur[j], prev2[j - 2] + 1)
        if min(cur) > limit:
            return limit + 1
        prev2, prev = prev, cur
    return prev[-1]


_ADDED = re.compile(r"^(?:the|real|new|my)?\0(?:official|real|new|pay|payments?|upi|qr|shop|store|stores|india|in|online)?$")


def _padded(l1, l2):
    """'sharmastoresofficial' for 'sharmastores': the real name with a word stuck on."""
    return len(l2) >= 6 and not l2.isdigit() and l1 != l2 and l2 in l1 and bool(_ADDED.match(l1.replace(l2, "\0", 1)))


def looks_like(vpa, known):
    """Is `vpa` a near copy of `known` (both 'user@handle', lower case), and not the same?"""
    if vpa == known:
        return False
    u1, _, h1 = vpa.partition("@")
    u2, _, h2 = known.partition("@")
    l1, l2 = _letters(u1), _letters(u2)
    if not l1 or not l2:
        return False
    if l1 == l2 and h1 != h2:            # same name, different bank: handle_changed, not a look-alike...
        return _letters(h1) != _letters(h2) and skeleton(h1) == skeleton(h2)   # ...unless the bank is faked too
    if l1 == l2:                          # only dots / dashes differ: sharma.stores vs sharmastores
        return True
    if _padded(l1, l2):
        return True
    if skeleton(u1) == skeleton(u2) and (h1 == h2 or skeleton(h1) == skeleton(h2)):
        return True
    if l1.isdigit() or l2.isdigit():      # phone-number IDs: one digit off is just another person
        return False
    if h1 != h2 and skeleton(h1) != skeleton(h2):
        return False
    short = min(len(l1), len(l2))
    if short < 4:
        return False
    return _distance(l1, l2, 2) <= (1 if short < 8 else 2)


def _name_words(name):
    t = unicodedata.normalize("NFKC", name or "").lower()
    t = re.sub(r"^\s*m\s*/\s*s\.?\s+|^\s*messrs\.?\s+", " ", t)      # "M/S Sharma Stores": "messrs", a business
    words = re.findall(r"[a-z0-9]+", t)
    return [w for w in words if w not in _GENERIC]


def same_name(a, b):
    """Do two payee names mean the same person or shop? ('SHARMA GENERAL STORE' ~ 'Sharma Stores')."""
    wa, wb = _name_words(a), _name_words(b)
    if not wa or not wb:
        return False
    ja, jb = "".join(wa), "".join(wb)
    if ja == jb:
        return True
    full_a, full_b = skeleton(unicodedata.normalize("NFKC", a)), skeleton(unicodedata.normalize("NFKC", b))
    if len(full_a) >= 6 and full_a == full_b:          # "sharmastores" for "Sharma Stores", "Sharrna Stores"
        return True
    if len(ja) >= 4 and len(jb) >= 4 and difflib.SequenceMatcher(None, ja, jb).ratio() >= 0.85:
        return True
    small, big = (wa, wb) if len(wa) <= len(wb) else (wb, wa)
    if len(small) < 2:
        return False

    def fits(w):   # a whole word, or an initial ("Sunita S" for "Sunita Saxena")
        return w in big or (len(w) == 1 and any(b.startswith(w) for b in big))
    # "Ramesh Kumar" ~ "Ramesh Kumar Gupta"; but one shared word of two isn't enough ("Ramesh Tea" vs
    # "Ramesh Kumar"), and the first word must be a whole one ("S Kumar" is anyone).
    return all(fits(w) for w in small) and len(small[0]) > 1 and small[0] in big


def _mixed_script(name):
    scripts = set()
    for ch in name or "":
        if not ch.isalpha():
            continue
        try:
            n = unicodedata.name(ch)
        except ValueError:
            continue
        for s in ("LATIN", "CYRILLIC", "GREEK", "ARMENIAN", "CHEROKEE"):
            if n.startswith(s):
                scripts.add(s)
    return bool(scripts - {"LATIN"})


def _org_in(name, note):
    for x in _readings(f"{name} {note}"):
        m = _ORG_RE.search(x)
        if m:
            return m.group(1)
    return ""


def _org_account(vpa, org):
    """Does the UPI ID belong to the organisation the name claims (sbi.bills@sbi, airtel@icici)?"""
    user, _, handle = vpa.partition("@")
    if handle in _PERSONAL_HANDLES:
        return False
    user = _letters(user)
    hints = _ORGS.get(org.lower(), (_letters(org),))
    # Not the bank part: "@sbi" or "@kotak" is every customer of that bank, not the bank itself.
    return any(h in user for h in hints)


def _why_scam(word):
    w = word.lower()
    if re.search(r"police|challan|court fine|bijli|cyber|tax|customs|arrest|warrant|penalty|court|army|electricity|power|sim|aadha|pan", w):
        return "Police and government offices never ask for money by QR code."
    if re.search(r"job|work|task|loan|double", w):
        return "A job or a loan that asks you to pay first is a common scam."
    if re.search(r"kyc|k\.y|care|support|service|help|manager|agent|team|officer|otp|pin|fee|verif|block|suspend|केवाईसी", w):
        return "Banks and customer care never ask you to pay by QR code, and never need your PIN."
    return "Scanning a QR code never gives you money. Entering your PIN only ever sends money."


def possessive(name):
    return name + ("'" if name.endswith("s") else "'s")


def _ago(seconds):
    m = max(1, int(round(seconds / 60.0)))
    return f"{m} minute{'s' if m != 1 else ''} ago"


def _times(n):
    return {1: "once", 2: "twice"}.get(n, f"{n} times")


def _said_vpa(vpa):
    return spoken_vpa(vpa)


# ------------------------------------------------------------------ the check
def _trusted_vpas(t):
    return {t["vpa"].lower()} if t.get("vpa") else set()


def _phone_match(vpa, t):
    ph = phone_digits(t.get("phone"))
    if not ph:
        return False
    digits = "".join(ch for ch in vpa.partition("@")[0] if ch.isdigit())
    return digits[-10:] == ph and len(_letters(vpa.partition("@")[0])) - len(digits) <= 0


def _trusted_for(vpa, trusted):
    for t in trusted:
        if vpa in _trusted_vpas(t) or _phone_match(vpa, t):
            return t
    return None


def check(payment, trusted=(), history=(), now=0.0, wanted_payee=None, amount=None):
    """payment: link.Payment; trusted: store.list_trusted(); history: store.paid_history();
    wanted_payee: the trusted entry the user named ("pay Mom"), or None; amount: what will be paid
    when the code has none (the user said it), "250.00"."""
    v = Verdict()
    vpa = payment.vpa.strip().lower()
    name = payment.name or ""
    note = payment.note or ""
    trusted = list(trusted)
    history = [h for h in history if h.get("vpa")]
    t = _trusted_for(vpa, trusted)
    mine = [h for h in history if h["vpa"].lower() == vpa]
    v.times_paid = len(mine)
    if t is not None:
        v.known_as = t["label"]
    elif mine:
        v.known_as = nice_name(next((h["name"] for h in reversed(mine) if h.get("name")), "")) or ""
    known = t is not None or bool(mine)
    # Paying a fake once must not make it a friend: until an unsaved payee has been paid a few times,
    # it is still compared with the trusted payees and with everyone paid more often.
    unsure = t is None and 0 < len(mine) < SURE_AFTER

    # --- the payee the user asked for ("pay Mom 500")
    if wanted_payee is not None:
        w = wanted_payee
        if vpa in _trusted_vpas(w) or _phone_match(vpa, w):
            pass
        elif w.get("vpa") or w.get("phone"):
            who = nice_name(name) or _said_vpa(vpa)
            v.add("wanted_mismatch", f"You said {w['label']}, but this code is not {possessive(w['label'])} saved UPI ID. "
                                     f"It pays {who}.")
        # no UPI ID or phone saved for them: nothing to compare (said in describe())

    # --- look-alike UPI IDs and borrowed names
    if not known or unsure:
        counts = {}
        for h in history:
            counts[h["vpa"].lower()] = counts.get(h["vpa"].lower(), 0) + 1
        if unsure:
            history = [h for h in history if counts[h["vpa"].lower()] > len(mine)]
        others = [(tt["label"], tv) for tt in trusted for tv in _trusted_vpas(tt)]
        seen_names = {}
        for h in history:
            others.append((nice_name(h.get("name") or "") or _said_vpa(h["vpa"]), h["vpa"].lower()))
            if h.get("name"):
                seen_names.setdefault(h["vpa"].lower(), set()).add(h["name"])
        for tt in trusted:
            for tv in _trusted_vpas(tt):
                seen_names.setdefault(tv, set()).update(x for x in (tt.get("payee_name"), tt["label"]) if x)
        for label, other in others:
            if looks_like(vpa, other):
                v.add("lookalike", f"This UPI ID looks like {possessive(label)}, {_said_vpa(other)}, but it is not the same. "
                                   "It could be a fake sticker over the real code.")
                break
        if "lookalike" not in v.codes and not unsure:
            u = _letters(vpa.partition("@")[0])
            for label, other in others:
                k = _letters(other.partition("@")[0])
                near = len(k) >= 8 and not (u.isdigit() or k.isdigit()) and \
                    (skeleton(u) == skeleton(k) or _distance(u, k, 1) <= 1)
                if u and len(u) >= 4 and (k == u or near) and other != vpa:
                    v.add("handle_changed", f"{label} used {_said_vpa(other)} before. This code has {'the same' if k == u else 'nearly the same'} name "
                                            "at a different bank. Check with them.")
                    break
        if name and not v.codes:
            for other, names in seen_names.items():
                if other == vpa:
                    continue
                hit = next((n for n in names if same_name(name, n)), None)
                if hit:
                    v.add("impersonation", f"The code says {nice_name(name)}, but the UPI ID is not the one "
                                           f"you've paid {nice_name(hit)} at before. It could be a fake code.")
                    break
        if name and not v.codes:          # saved with a phone number only: the name fits, the number doesn't
            hit = next((tt for tt in trusted if not tt.get("vpa") and tt.get("phone")
                        and any(same_name(name, n) for n in (tt.get("payee_name"), tt["label"]) if n)), None)
            if hit:
                v.add("name_unchecked", f"The code says {nice_name(name)}, like your trusted payee {hit['label']}, but it "
                                        f"doesn't use the phone number you saved. Check with {hit['label']}.")
        if unsure and v.codes:
            last = max(mine, key=lambda h: h["at"])
            v.reasons[-1] += (f" You {'opened a payment to' if last.get('source') == 'opened' else 'paid'} this UPI ID before, "
                              "but that doesn't make it safe. If you have checked it is really them, say: trust this shop.")
    if known:
        # A known UPI ID whose name changed.
        names = {h["name"] for h in mine if h.get("name")}
        if t is not None and t.get("payee_name"):
            names.add(t["payee_name"])
        if name and names and not any(same_name(name, n) for n in names):
            was = nice_name(sorted(names)[0])
            v.add("name_changed", f"This UPI ID was {was} before, but the code now says {nice_name(name)}.")

    # --- what the code says about itself
    word = _scam_word(name, note)
    in_id = None if t is not None else _SCAM_ID.search(vpa.partition("@")[0])
    if word:
        v.add("scam_words", f"The code says \"{word.lower()}\". " + _why_scam(word))
    elif in_id:
        w = re.sub(r"[^a-z]", "", in_id.group(0))
        v.add("scam_words", f"The UPI ID has \"{w}\" in it. " + _why_scam(w))
    org = _org_in(name, note)
    if org and not _org_account(vpa, org) and not (set(k.lower() for k, _ in payment.extra) & _SIGNED):
        v.add("brand_personal", f"The code uses the name {org}, but its UPI ID, {_said_vpa(vpa)}, is not {possessive(org)}. "
                                "Banks and companies don't take payments to personal UPI IDs.")
    if _mixed_script(name):
        v.add("mixed_script", "The name in this code uses foreign letters that look like English ones. "
                              "That is a trick to copy a real name.")
    if not name and not known:
        v.add("no_name", "This code has no name, and you haven't paid this UPI ID before.")

    # --- the amount
    amount = payment.amount or amount or ""
    amt = float(amount) if amount else 0.0
    if amt:
        past = [float(h["amount"]) for h in mine if h.get("amount")]
        if past:
            top, mid = max(past), statistics.median(past)
            if amt > UNUSUAL_RATIO * top and amt >= 100 and (
                    amt - top >= UNUSUAL_MIN_GAP or amt >= 5 * top or amt >= 9.9 * mid):
                ratio = amt / mid if mid else 0
                zero = " That's one zero more than usual." if abs(ratio - 10) < 0.01 else \
                    " That's two zeros more than usual." if abs(ratio - 100) < 0.01 else ""
                who = v.known_as or "this payee"
                v.add("unusual_amount", f"You usually pay {who} about {rupees(f'{max(1, int(mid + 0.5))}.00')}. "
                                        f"This one is {rupees(amount)}.{zero}")
        elif not known and amt >= BIG_NEW:
            v.add("big_new", f"{rupees(amount)} is a lot for someone you haven't paid before.")
        if amt > UPI_LIMIT:
            v.add("over_limit", f"{rupees(amount)} is more than the usual UPI limit of 1 lakh rupees "
                                "a payment.")

    # --- paying twice
    recent = [h for h in mine if 0 <= now - h["at"] <= REPEAT_WINDOW_S]
    if recent:
        last = recent[-1]
        who = v.known_as or "this UPI ID"
        opened = last.get("source") == "opened"       # the UPI app was opened; no bank message came
        if last.get("amount"):
            same = ", the same amount," if amt and float(last["amount"]) == amt else ""
            did = f"{rupees(last['amount'])}{same} {_ago(now - last['at'])}."
            did = f"You opened a payment to {who}, {did}" if opened else f"You paid {who} {did}"
        else:
            did = f"You {'opened a payment to' if opened else 'paid'} {who} {_ago(now - last['at'])}."
        v.add("repeat", did + " Make sure you're not paying twice.")
    return v.finish()


def say(v, has_phone=True):
    """(before, after): what SENSE says before the code's description, and after it."""
    if v.level == "danger":
        tail = ("I haven't sent it to your phone. If you're sure, say: send it anyway." if has_phone else
                "Don't pay unless you're sure.")
        return "Warning. This code could be a scam. " + " ".join(v.reasons) + " " + tail, ""
    if v.level == "caution":
        return "", "Careful. " + " ".join(v.reasons)
    if v.level == "known":
        if v.times_paid:
            return "", f"You've paid {v.known_as or 'this UPI ID'} {_times(v.times_paid)} before."
        return "", f"This is {possessive(v.known_as)} UPI ID, from your trusted payees."
    return "", "You haven't paid this UPI ID before."


def spoken_warning(v):
    """One line for the phone page ("" when there is nothing to warn about)."""
    if v.level not in ("danger", "caution"):
        return ""
    return ("Possible scam. " if v.level == "danger" else "Check first. ") + " ".join(v.reasons)


def find_label(text, trusted):
    """The trusted payee named in a sentence ("pay mom 500" -> Mom's entry), longest name first."""
    t = " " + re.sub(r"[^a-z0-9\u0900-\u097f ]", " ", (text or "").lower()) + " "
    t = re.sub(r" +", " ", t)
    for e in sorted(trusted, key=lambda e: -len(e["label"])):
        lab = re.sub(r"[^a-z0-9\u0900-\u097f ]", " ", e["label"].lower()).strip()
        lab = re.sub(r" +", " ", lab)
        if lab and len(lab) >= 2 and f" {lab} " in t:
            return e
    return None
