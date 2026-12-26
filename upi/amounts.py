"""upi/amounts.py - the amount in "pay two hundred and fifty rupees" / "dhai sau rupaye bhejo".

    said_amount("pay 5 thousand rupees")   -> "5000.00"
    said_amount("pay two fifty")           -> "250.00"      (how prices are said in India)
    said_amount("pay fifty fifty rupees")  -> UNCLEAR       (an amount was said, but not a clear one)
    said_amount("pay attention")           -> None          (no amount at all)

A wrong amount costs the user money, so anything that doesn't read as exactly one number is
UNCLEAR: SENSE then says it didn't catch the amount instead of filling in a guess.
"""

import re
import unicodedata

UNCLEAR = "unclear"

_UNITS = {
    "zero": 0, "one": 1, "ek": 1, "two": 2, "do": 2, "three": 3, "teen": 3, "tin": 3, "four": 4, "char": 4,
    "chaar": 4, "five": 5, "paanch": 5, "panch": 5, "paach": 5, "six": 6, "chhe": 6, "chhah": 6, "seven": 7,
    "saat": 7, "eight": 8, "aath": 8, "nine": 9, "nau": 9,
    "एक": 1, "दो": 2, "तीन": 3, "चार": 4, "पाँच": 5, "पांच": 5, "छह": 6, "छः": 6, "छे": 6, "सात": 7, "आठ": 8, "नौ": 9}
_TEENS = {
    "ten": 10, "das": 10, "eleven": 11, "gyarah": 11, "twelve": 12, "barah": 12, "thirteen": 13, "terah": 13,
    "fourteen": 14, "chaudah": 14, "fifteen": 15, "pandrah": 15, "sixteen": 16, "solah": 16, "seventeen": 17,
    "satrah": 17, "eighteen": 18, "atharah": 18, "nineteen": 19, "unnis": 19,
    "दस": 10, "ग्यारह": 11, "बारह": 12, "तेरह": 13, "चौदह": 14, "पंद्रह": 15, "पन्द्रह": 15, "सोलह": 16, "सत्रह": 17,
    "अठारह": 18, "उन्नीस": 19,
    # Hindi has one word for each number up to 100; these are the ones prices use.
    "pachees": 25, "pacchis": 25, "pachchis": 25, "paintis": 35, "paintalis": 45, "pachpan": 55, "painsath": 65,
    "pachhattar": 75, "pachasi": 85, "pachanve": 95, "ninyanve": 99,
    "पच्चीस": 25, "पैंतीस": 35, "पैंतालीस": 45, "पचपन": 55, "पैंसठ": 65, "पचहत्तर": 75, "पचासी": 85, "पचानवे": 95,
    "निन्यानवे": 99}
_TENS = {
    "twenty": 20, "bees": 20, "bis": 20, "thirty": 30, "tees": 30, "forty": 40, "fourty": 40, "chalis": 40,
    "chaalis": 40, "fifty": 50, "pachas": 50, "pachaas": 50, "sixty": 60, "saath": 60, "seventy": 70, "sattar": 70,
    "eighty": 80, "assi": 80, "ninety": 90, "nabbe": 90,
    "बीस": 20, "तीस": 30, "चालीस": 40, "पचास": 50, "साठ": 60, "सत्तर": 70, "अस्सी": 80, "नब्बे": 90}
_SCALES = {
    "hundred": 100, "hundreds": 100, "sau": 100, "सौ": 100,
    "thousand": 1000, "thousands": 1000, "hazaar": 1000, "hazar": 1000, "hajar": 1000, "hajaar": 1000, "k": 1000,
    "हज़ार": 1000, "हजार": 1000,
    "lakh": 100_000, "lakhs": 100_000, "lac": 100_000, "lacs": 100_000, "लाख": 100_000,
    "crore": 10_000_000, "crores": 10_000_000, "करोड़": 10_000_000}
_FRACTIONS = {"dedh": 1.5, "dhai": 2.5, "adhai": 2.5, "dhaai": 2.5, "sava": 1.25, "डेढ़": 1.5, "ढाई": 2.5, "सवा": 1.25}
_PLUS = {"saadhe": 0.5, "sadhe": 0.5, "साढ़े": 0.5, "paune": -0.25, "पौने": -0.25}      # "saadhe teen sau" = 350
_AND = {"and", "aur", "और"}
_ARTICLE = {"a"}


def _nfc(d):
    return {unicodedata.normalize("NFC", k): v for k, v in d.items()}


_UNITS, _TEENS, _TENS, _SCALES, _FRACTIONS, _PLUS = map(_nfc, (_UNITS, _TEENS, _TENS, _SCALES, _FRACTIONS, _PLUS))
_AND = {unicodedata.normalize("NFC", w) for w in _AND}
_WORDS = sorted({*_UNITS, *_TEENS, *_TENS, *_SCALES, *_FRACTIONS, *_PLUS, *_AND, *_ARTICLE}, key=len, reverse=True)

_LETTER = r"a-z\u0900-\u097f"
_WORD = r"(?:" + "|".join(map(re.escape, _WORDS)) + r")(?![" + _LETTER + r"])"
_DIGITS = r"\d[\d,]*(?:\.\d+)?"
_ONE = r"(?:" + _DIGITS + r"|" + _WORD + r")"
NUMBER = r"(?<![" + _LETTER + r"\d.,-])" + _ONE + r"(?:[ -]?" + _ONE + r")*"
# Whisper hears "rupees" as "rubles" (field test 21 Dec), so those count as rupees too.
CURRENCY = (r"(?:(?:rupees?|rubles?|roubles?|rupay\w*|rupaiy\w*|rupiya|rupaye|rupe|rs|inr|bucks)(?![" + _LETTER +
            r"])\.?|₹|/-|रुपये|रुपए|रुपया|रूपये|रूपए)")
_PAISE = r"(?:paise|paisa|paisas|पैसे|पैसा)(?![" + _LETTER + r"])"

_MONEY = (r"(?:(?:rs\.?|inr|₹) ?)?(?P<{0}>" + NUMBER + r")(?: ?" + CURRENCY + r"(?:,? ?(?:(?:and|aur|और) )?(?P<{0}p>"
          + NUMBER + r") ?" + _PAISE + r")?(?P<{0}c>)| ?(?P<{0}o>" + _PAISE + r"))")
_PRE = r"^(?:please |i want to |i need to |i have to |help me |can you |can i |let me |now |i'?ll |i will )*"
_PATTERNS = [re.compile(p, re.I) for p in (
    # "pay 100 rupees [50 paise]", "give the shop 100 rupees", "transfer ₹20"
    r"\b(?:pay|give|transfer)\b(?! me\b)(?: .{0,30}?)??[ :]?" + _MONEY.format("m"),
    # "100 rupaye bhejo", "200 रुपये दो"
    _MONEY.format("n") + r" ?(?:pay|bhejo|bhej do|dena|de do|do|dene hain|ka payment|ka bhugtan|भेजो|दो|देने|दे दो|का पेमेंट)"
    r"(?![" + _LETTER + r"])",
    # "pay 100", "pay him two hundred": no currency word, so nothing else may be in the sentence
    _PRE + r"pay (?:him |her |them |the shop |the shopkeeper |it )?(?:(?:rs\.?|inr|₹|rupees) ?)?(?P<b>" + NUMBER
    + r")(?: ?" + CURRENCY + r")?(?: only| please| now)*$")]
# About a payment, not an order to pay ("did I pay 100 rupees", "I will pay 100 rupees tomorrow").
_NOT_NOW = re.compile(r"^(?:did|have i|has|had|when|why|if|should|would|remind|note|remember|i (?:already )?paid|i have paid)\b|"
                      r"\b(?:tomorrow|yesterday|later|next (?:week|month)|don'?t|do not|never|mat)\b", re.I)


def _clean(text):
    t = unicodedata.normalize("NFKC", text or "").lower()
    t = unicodedata.normalize("NFC", t)
    t = "".join(str(unicodedata.digit(ch)) if ch.isdigit() else ch for ch in t)
    t = re.sub(r"\b(rs\.?|inr)(?=\d)", r"\1 ", t)                   # "rs250"
    return re.sub(r"\s+", " ", t).strip(" .?!")


def number(words):
    """'two hundred fifty' -> 250, '2 lakh' -> 200000, 'two fifty' -> 250; None when unclear."""
    toks = re.findall(_DIGITS + r"|[" + _LETTER + r"]+", _clean(words))
    total, cur, last = 0.0, None, None          # last: "unit" (1-9), "tens", "teens", "digits", "frac", or a scale
    plus, top = 0.0, float("inf")
    for i, w in enumerate(toks):
        if w in _AND:
            if i == 0 or i == len(toks) - 1:
                return None
            continue
        if w in _ARTICLE:
            if i or (len(toks) > 1 and toks[1] not in _SCALES):
                return None
            cur, last = 1.0, "unit"
            continue
        if w in _PLUS:
            if plus or cur is not None:
                return None
            plus = _PLUS[w]
            continue
        if w in _SCALES:
            s = _SCALES[w]
            if s == 100:
                if last == 100 or (cur or 1) >= 100:
                    return None
                cur, last = ((1.0 if cur is None else cur) + plus) * 100, 100
            else:
                if s >= top or (cur is None and last is not None):
                    return None
                total += ((1.0 if cur is None else cur) + plus) * s
                cur, last, top = None, s, s
            plus = 0.0
            continue
        if w[0].isdigit():
            if "," in w and not re.fullmatch(r"\d{1,3}(?:,\d{2,3})*,\d{3}(?:\.\d+)?", w):
                return None
            v = float(w.replace(",", ""))
            if len(w) > 1 and w[0] == "0" and w[1] != ".":
                return None
            kind = "unit" if v in range(1, 10) and "." not in w else "digits"
        elif w in _UNITS:
            v, kind = float(_UNITS[w]), "unit"
        elif w in _TEENS:
            v, kind = float(_TEENS[w]), "teens"
        elif w in _TENS:
            v, kind = float(_TENS[w]), "tens"
        elif w in _FRACTIONS:
            v, kind = _FRACTIONS[w], "frac"
        else:
            return None
        if cur is None:
            if last is not None and v >= last:          # "two thousand 5000"
                return None
            cur = v
        elif last == 100 and v < 100 and kind != "frac":
            cur += v
        elif last == "tens" and kind == "unit":
            cur += v
        elif last == "unit" and kind in ("tens", "teens", "digits") and 10 <= v < 100 and cur < 10 and not total:
            cur = cur * 100 + v                         # "two fifty" is 250
        else:
            return None
        last = kind
    if plus and cur is not None:                        # "saadhe teen" = 3.50
        cur += plus
    elif plus:
        return None
    n = total + (cur or 0.0)
    return n if n > 0 else None


def said_amount(text):
    """'pay 100 rupees' -> '100.00'; UNCLEAR when an amount is said but can't be trusted; else None."""
    from .link import clean_amount
    t = _clean(text)
    if _NOT_NOW.search(t):
        return None
    for rx in _PATTERNS:
        m = rx.search(t)
        if not m:
            continue
        g = m.groupdict()
        key = next(k for k in "mnb" if k in g)
        raw = g[key]
        if key == "b" and raw.strip() in ("a", "do", "and", "teen"):     # "pay a ...", "pay do": no amount
            continue
        n = number(raw)
        if g.get(key + "o") is not None:                 # only paise: "50 paise"
            n = n / 100 if n is not None and n < 100 else None
        elif g.get(key + "p"):
            p = number(g[key + "p"])
            n = n + p / 100 if n is not None and p is not None and p < 100 and n == int(n) else None
        if n is None or abs(n * 100 - round(n * 100)) > 1e-6:
            return UNCLEAR
        return clean_amount(f"{n:.2f}") or UNCLEAR
    return None
