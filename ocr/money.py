"""
ocr/money.py - "how much is this note?" for Indian rupee notes, offline.

How SENSE tells a note
  1. The NUMBER. Every rupee note prints its value in large digits several
     times (front: "₹500" bottom right and "500" top left; back: a big "500").
     Tesseract reads those digits from a few frames. Only a token that is
     exactly a note value counts ("500", "₹500", "500/-"), so serial numbers
     ("6EK 500123"), the year ("2017") and the licence text never do.
  2. The COLOUR, only as a check. Each note of the current (Mahatma Gandhi New)
     series has its own colour: ₹10 chocolate brown, ₹20 greenish yellow,
     ₹50 fluorescent blue, ₹100 lavender, ₹200 bright yellow, ₹500 stone grey,
     ₹2000 magenta. Webcam colour changes with the light, so colour alone never
     names a note. It can only make SENSE more sure, or make it say "please check".
  3. Words such as "Reserve Bank of India" or "rupees" tell SENSE it is a note
     even when the amount can't be read, so it can say what to change.

Spoken answers (never a guess):
    "This is a 500 rupee note."                       number read in 2+ frames (or twice in one)
    "This looks like a 500 rupee note. Please check it, ..."  number read once, or colour doesn't fit
    "I can see more than one note: 100 and 50 rupees. Hold up one note at a time."
    "I can see a note, but I can't read the amount. <tip>"
    "I can't see a rupee note. <tip>"

All pure Python + numpy on frames SENSE already has. Tesseract runs as its own
process (ocr_engine.py), so the camera loop never waits.
"""

import difflib
import re
from collections import defaultdict

import cv2
import numpy as np

DENOMINATIONS = (10, 20, 50, 100, 200, 500, 2000)

# OpenCV hue is 0..179. Ranges are wide on purpose (webcam white balance);
# a note value is "consistent" with the colour when its range contains it.
# grey = low saturation: the ₹500 note.
_COLOUR_HUES = {
    10: [(4, 22)],          # chocolate brown (dark orange)
    20: [(24, 48)],         # greenish yellow
    50: [(80, 112)],        # fluorescent blue / cyan
    100: [(112, 160), (70, 100)],   # lavender; the older ₹100 is blue-green
    200: [(14, 32)],        # bright yellow
    500: [],                # stone grey: low saturation, see colour_fits()
    2000: [(140, 179), (0, 4)],     # magenta
}
COLOUR_NAMES = {10: "brown", 20: "greenish yellow", 50: "blue", 100: "lavender",
                200: "yellow", 500: "grey", 2000: "magenta"}

NOTE_WORDS = {"reserve", "bank", "india", "rupees", "rupee", "promise", "bearer", "governor",
              "guaranteed", "government", "mahatma", "gandhi", "swachh", "bharat"}
# Only these back up "This is a ... note": "India" and "rupees" are on price
# tags and medicine boxes too ("MRP Rs. 500 ... Made in India").
STRONG_NOTE_WORDS = {"reserve", "bank", "promise", "bearer", "governor", "guaranteed"}

# "How much is this note?", "which note is this", "what currency is this",
# "how much money is this", "check this rupee note", "count this cash".
# "note" alone is not enough ("make a note"): it needs a question word or "this".
MONEY_RE = re.compile(
    r"\b(rupee|rupees|currency|banknote|bank note|cash)\b"
    r"|\b(how much|which|what|identify|check|tell me|recogni[sz]e)\b.{0,25}\b(note|notes|money)\b"
    r"|\b(this|that) (note|money)\b")


# "read this note" / "what does this note say" is a paper note: read it, don't count it
_NOT_MONEY_RE = re.compile(r"\b(where|find|lost|kept|left|remind|reminder|spend|spent|read|say|says|written|pay|paid|paying|payment|upi|qr)\b")


def is_money_question(text):
    """'how much is this note?' yes; 'where is my cash?' no (that is a find question)."""
    t = (text or "").lower()
    return bool(MONEY_RE.search(t)) and not _NOT_MONEY_RE.search(t)


# "₹" is read as F, Z, C, %... ("F100", "C100" on a tilted ₹100, 21 Dec)
_PREFIX = re.compile(r"^(?:rs\.?|inr|₹|[%z?fc&$¥~*])", re.I)
_SUFFIX = re.compile(r"(?:/-|/=|-|=|\.|,|/)+$")


def value_of(token):
    """'500' / '₹500' / 'Rs.500' / '500/-' -> 500. Anything else -> None."""
    t = (token or "").strip().strip("()[]{}\"'")
    t = _PREFIX.sub("", t)
    t = _SUFFIX.sub("", t)
    if not t.isdigit() or (len(t) > 1 and t[0] == "0"):
        return None
    v = int(t)
    return v if v in DENOMINATIONS else None


def read_values(words, min_conf):
    """[(value, word)] for every confidently read note value in one OCR result."""
    out = []
    for w in words:
        if w.conf < min_conf:
            continue
        v = value_of(w.text)
        if v is not None:
            out.append((v, w))
    return out


def note_words_in(words, min_conf):
    """Note words read, also when cut or slightly misread ('ESERV', 'BANKOF', 'INDlA')."""
    found = set()
    for w in words:
        if w.conf < min_conf:
            continue
        t = re.sub(r"[^a-z]", "", w.text.lower().replace("1", "i").replace("0", "o"))
        if len(t) < 4:
            continue
        for nw in NOTE_WORDS:
            if t == nw or (len(nw) >= 4 and nw in t) or \
                    (len(t) >= 5 and difflib.SequenceMatcher(None, t, nw).ratio() >= 0.8):
                found.add(nw)
    return found


def note_colour(frame, box=None):
    """('grey', None) or ('hue', h): the main colour of the note area of a BGR frame.
    box = (x1, y1, x2, y2) of the note in the frame, or None for the middle half.
    Returns None when the area is too dark to judge."""
    h, w = frame.shape[:2]
    if box is None:
        box = (w // 4, h // 4, 3 * w // 4, 3 * h // 4)
    x1, y1, x2, y2 = [int(v) for v in box]
    x1, y1 = max(0, x1), max(0, y1)
    x2, y2 = min(w, x2), min(h, y2)
    if x2 - x1 < 8 or y2 - y1 < 8:
        return None
    crop = frame[y1:y2, x1:x2]
    if crop.shape[0] * crop.shape[1] > 160_000:          # speed: colour needs few pixels
        f = (160_000 / float(crop.shape[0] * crop.shape[1])) ** 0.5
        crop = cv2.resize(crop, None, fx=f, fy=f, interpolation=cv2.INTER_AREA)
    gains = _white_balance(frame, (x1, y1, x2, y2))
    if gains is not None:
        crop = np.clip(crop.astype(np.float32) * gains, 0, 255).astype(np.uint8)
    hsv = cv2.cvtColor(crop, cv2.COLOR_BGR2HSV)
    lit = hsv[(hsv[..., 2] > 50) & (hsv[..., 2] < 250)]
    if len(lit) < 50:
        return None
    sat = lit[:, 1]
    coloured = lit[sat >= 45]
    if len(coloured) < 0.25 * len(lit):
        return ("grey", None)
    hist = np.bincount(coloured[:, 0].astype(int), minlength=180).astype(float)
    hist = np.convolve(np.concatenate([hist[-6:], hist, hist[:6]]), np.ones(13), "valid")[:180]
    return ("hue", int(np.argmax(hist)))


def _white_balance(frame, box):
    """Per-channel gains that make the room AROUND the note average grey (the
    "grey world" assumption), so a yellow lamp doesn't turn a grey ₹500 orange.
    None when too little of the picture is outside the note to judge the light."""
    h, w = frame.shape[:2]
    small = cv2.resize(frame, (160, max(1, int(160 * h / w))), interpolation=cv2.INTER_AREA)
    sh, sw = small.shape[:2]
    mask = np.ones((sh, sw), bool)
    x1, y1, x2, y2 = box
    mask[int(y1 * sh / h):int(y2 * sh / h) + 1, int(x1 * sw / w):int(x2 * sw / w) + 1] = False
    px = small[mask].astype(np.float32)
    if len(px) < 0.3 * sh * sw:
        return None
    lum = px.mean(axis=1)
    px = px[(lum > 30) & (lum < 240)]
    if len(px) < 200:
        return None
    means = px.mean(axis=0) + 1e-3
    return np.clip(means.mean() / means, 0.7, 1.4).astype(np.float32)


def colour_fits(value, colour):
    """True / False when the colour fits / doesn't fit the note value; None = can't tell."""
    if colour is None:
        return None
    kind, hue = colour
    if kind == "grey":
        return value == 500
    if value == 500:
        return False
    return any(lo <= hue <= hi for lo, hi in _COLOUR_HUES[value])


# Pairs a misread can turn into each other ("2000" read as "200" when the last
# 0 is lost at the edge). The one seen more often wins; they are never
# announced as "two notes".
_LOOKALIKE = {frozenset(p) for p in ((2000, 200), (2000, 20), (200, 20), (100, 10), (500, 50))}


def cut_off(word, width, margin=3):
    """True when a number runs into the right edge of the picture: "20" there may be the start of "200"."""
    return word.width > 0 and word.left + word.width >= width - margin

TIP = "Hold the note flat, about 30 centimetres from the camera, in good light, with the big number facing it."


# Pictures tried in turn, one per Tesseract run: (background flattening sigma or
# None, width). Plain gray reads light notes (₹500, ₹50); dark notes (₹10 brown,
# ₹2000 magenta) and their wave pattern need the background divided out first.
# Chosen on the rendered test notes (tools/money_eval.py): each one read some
# note none of the others read. CLAHE is left out: it made stray "10"s.
READ_PLAN = ((None, 1280), (15, 1280), (15, 800), (30, 800), (None, 800))


def flatten(gray, sigma):
    """Divide by a heavily blurred copy: the note's smooth colour and wave pattern
    become even white, while the printed digits (small, sharp) stay dark."""
    bg = cv2.GaussianBlur(gray, (0, 0), sigma).astype(np.float32) + 1.0
    return np.clip(gray.astype(np.float32) / bg * 200.0, 0, 255).astype(np.uint8)


# A note held in the hand is tilted, and Tesseract reads tilted print badly. Sneha's
# ₹100 held up (21 Dec, about 15 degrees): nothing read straight; "100" and "BANK"
# read once turned 15 or 25 degrees. Each read takes the next (angle, READ_PLAN
# step) of this list, so one press tries straight, then both ways round.
VIEWS = ((0, 0), (0, 1), (15, 1), (0, 2), (-15, 1), (25, 1), (0, 3), (-25, 1), (8, 0), (-8, 0),
         (15, 2), (-15, 2), (0, 4), (25, 0), (-25, 0))


def rotate(image, angle):
    """Turn the picture by `angle` degrees (counter-clockwise) on a canvas big enough to
    keep the corners (a note's big number is often in a corner), edges repeated."""
    if not angle:
        return image
    h, w = image.shape[:2]
    m = cv2.getRotationMatrix2D((w / 2.0, h / 2.0), angle, 1.0)
    c, s = abs(m[0, 0]), abs(m[0, 1])
    nw, nh = int(h * s + w * c), int(h * c + w * s)
    m[0, 2] += nw / 2.0 - w / 2.0
    m[1, 2] += nh / 2.0 - h / 2.0
    return cv2.warpAffine(image, m, (nw, nh), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)


# Upside down or sideways (21 Dec: "what if the note is upside down?"): until something
# of a note has been read, the reads also try the picture turned half and quarter way
# round. Once a value or bank words are read, the check keeps to that way up (VIEWS).
SEARCH_VIEWS = ((0, 0), (0, 1), (180, 1), (90, 1), (-90, 1), (15, 1), (180, 0), (-15, 1),
                (195, 1), (165, 1), (90, 0), (-90, 0), (25, 1), (-25, 1), (205, 1), (155, 1),
                (0, 2), (180, 2), (105, 1), (75, 1), (-75, 1), (-105, 1))


def way_up(angle):
    """The quarter turn an angle is nearest to: 15 -> 0, 165 -> 180, -75 -> -90."""
    q = int(round(angle / 90.0)) % 4
    return (0, 90, 180, -90)[q]


def view_angle(i, base=None):
    """(angle, READ_PLAN step) of read number i: searching all ways up while base is
    None, else the small turns of VIEWS around `base`."""
    if base is None:
        return SEARCH_VIEWS[i % len(SEARCH_VIEWS)]
    angle, step = VIEWS[i % len(VIEWS)]
    return base + angle, step


def view_image(frame, i, base=None):
    """(gray image for Tesseract, scale, the turned colour picture the words sit on)
    for read number i of a note check (see view_angle)."""
    angle, step = view_angle(i, base)
    turned = rotate(frame, angle)
    gray, s = read_image(turned, step)
    return gray, s, turned


def read_image(frame, i):
    """(gray image for Tesseract, scale = image width / frame width) for read number i."""
    gray = frame if frame.ndim == 2 else cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    sigma, width = READ_PLAN[i % len(READ_PLAN)]
    s = width / float(gray.shape[1])
    if abs(s - 1.0) > 0.02:
        gray = cv2.resize(gray, None, fx=s, fy=s, interpolation=cv2.INTER_CUBIC if s > 1 else cv2.INTER_AREA)
    if sigma is not None:
        gray = flatten(gray, sigma * gray.shape[1] / 1280.0)
    return gray, s


class MoneyVotes:
    """Collects what several frames showed, then gives one honest answer."""

    def __init__(self):
        self.reads = 0
        self.seen_in = defaultdict(int)     # value -> number of reads it was seen in
        self.count = defaultdict(int)       # value -> number of tokens over all reads
        self.colour = defaultdict(list)     # value -> [True/False/None] colour checks
        self.longer_fits = defaultdict(int)  # value -> times the colour also fits the note it could be cut from
        self.height = defaultdict(float)    # value -> tallest token, in frame pixels
        self.note_words = set()

    def add(self, words, frame, min_conf, scale=1.0, colour=False):
        """One finished OCR read. `scale` = image size / frame size (for the colour box).
        colour: the note's colour when already known (the detector's box on the whole
        frame, see OCRController); False = judge it from `frame` around the words."""
        self.reads += 1
        self.note_words |= note_words_in(words, min_conf)
        vals = read_values(words, min_conf)
        if frame is not None:
            vals = [(v, word) for v, word in vals if not cut_off(word, frame.shape[1] * scale)]
        for v in {v for v, _ in vals}:
            self.seen_in[v] += 1
        for v, w in vals:
            self.count[v] += 1
            self.height[v] = max(self.height[v], w.height / scale)
        if vals and (frame is not None or colour is not False):
            if colour is False:
                colour = note_colour(frame, self._note_box(words, frame, min_conf, scale))
            for v in {v for v, _ in vals}:
                self.colour[v].append(colour_fits(v, colour))
                if any(colour_fits(k, colour) for k in self._longer(v)):
                    self.longer_fits[v] += 1
        return [v for v, _ in vals]

    @staticmethod
    def _note_box(words, frame, min_conf, scale):
        """Around the words that were read (they are on the note), with a margin;
        None (middle of the picture) when too few words to tell."""
        ws = [w for w in words if w.conf >= min_conf and w.width > 0]
        if len(ws) < 2:
            return None
        x1 = min(w.left for w in ws) / scale
        y1 = min(w.top for w in ws) / scale
        x2 = max(w.left + w.width for w in ws) / scale
        y2 = max(w.top + w.height for w in ws) / scale
        mx, my = 0.15 * (x2 - x1) + 10, 0.25 * (y2 - y1) + 10
        return (x1 - mx, y1 - my, x2 + mx, y2 + my)

    @staticmethod
    def _longer(v):
        """The notes `v` could be a cut-off reading of: 20 -> 200, 2000."""
        return [k for k in DENOMINATIONS if k > v and frozenset((v, k)) in _LOOKALIKE]

    def _ranked(self):
        vals = sorted(self.seen_in, key=lambda v: (-self.seen_in[v], -self.count[v], -v))
        # A finger or the edge hides the last 0 of "200", but nothing adds a 0 to "20":
        # the longer number wins unless it was seen far less often.
        longer = [k for k in self._longer(vals[0]) if self.seen_in.get(k, 0) * 3 >= self.seen_in[vals[0]]] if vals else []
        if longer:
            best = max(longer, key=lambda k: (self.seen_in[k], k))
            vals.remove(best)
            vals.insert(0, best)
        # fold look-alikes into the stronger reading
        out = []
        for v in vals:
            if any(frozenset((v, k)) in _LOOKALIKE for k in out):
                continue
            out.append(v)
        return out

    def _real_others(self, r):
        """Other values that look like a second NOTE, not a stray misread: seen in
        2+ reads, as often as half the main value, and printed as big (a note's
        value is its biggest print; a misread in the small print is small)."""
        top = r[0]
        return [v for v in r[1:]
                if self.seen_in[v] >= max(2, 0.5 * self.seen_in[top])
                and self.height[v] >= 0.6 * self.height[top]]

    def confident(self):
        """True once more reads won't change the answer: one value read in 2+
        frames and nothing that looks like a second note."""
        r = self._ranked()
        return bool(r) and self.seen_in[r[0]] >= 2 and not self._real_others(r) \
            and bool(self.note_words & STRONG_NOTE_WORDS) \
            and all(self.seen_in[v] * 3 <= self.seen_in[r[0]] for v in r[1:])

    def answer(self):
        r = self._ranked()
        if not r:
            if self.note_words:
                return "I can see a note, but I can't read the amount. " + TIP
            return "I can't see a rupee note. " + TIP
        top = r[0]
        others = self._real_others(r)
        if others:
            amounts = sorted([top] + others, reverse=True)
            listed = ", ".join(str(a) for a in amounts[:-1]) + " and " + str(amounts[-1])
            return f"I can see more than one note: {listed} rupees. Hold up one note at a time."
        fits = [c for c in self.colour.get(top, []) if c is not None]
        colour_ok = bool(fits) and sum(fits) > len(fits) / 2
        colour_bad = bool(fits) and not colour_ok
        if not (self.note_words & STRONG_NOTE_WORDS) and not colour_ok:
            # "Ruled 200 pages" on a notebook is not a note: no bank words, wrong colour
            return (f"I can see the number {top}, but this doesn't look like a rupee note. "
                    "If it is one, " + TIP[0].lower() + TIP[1:])
        twice = self.seen_in[top] >= 2 or self.count[top] >= 2
        # "This is a ... note" needs words printed on every note ("Reserve Bank of
        # India", "rupees", "promise"...) as well as the number: a yellow sign
        # saying "200" has the ₹200 colour, and a white price tag saying "500" is
        # grey like the ₹500 note.
        backed = bool(self.note_words & STRONG_NOTE_WORDS)
        if colour_bad:
            return (f"This looks like a {top} rupee note, but its colour doesn't look like one, "
                    "so please check it.")
        maybe = [k for k in self._longer(top) if self.seen_in.get(k)]
        if backed and maybe:
            return f"This looks like a {top} rupee note, but it could be {maybe[0]} rupees, so please check it."
        if backed and self.longer_fits[top] > len(fits) / 2:
            longer = self._longer(top)[0]
            return (f"This looks like a {top} rupee note, but its colour is close to a {longer} rupee note, "
                    "so please check it.")
        whole = colour_ok or not self._longer(top) or self.seen_in[top] >= 3   # not a "200" with its end hidden
        if twice and backed and whole:
            return f"This is a {top} rupee note."
        if not backed or (twice and not whole):
            return (f"This looks like a {top} rupee note, but I can't see enough of the note to be sure, "
                    "so please check it.")
        if colour_ok:
            return f"This looks like a {top} rupee note."
        return f"This looks like a {top} rupee note, but I read the number only once, so please check it."
