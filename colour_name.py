"""
colour_name.py - the colour word SENSE puts in front of an object ("white cup").

Field test 18 Dec: a dark-brown wooden chair was called "Orange Chair" and an
amber medicine jar (blue cap, yellow pills, green label) held in the hand was
called "Red Bottle". Three causes, three rules:

  1. CORE ONLY   The box also holds wall, table and the hand around the object;
                 only the middle 60% of the box is read.
  2. NO SKIN     Light, moderately saturated skin-tone pixels (YCrCb skin range)
                 are left out, so the hand holding a thing does not colour it.
                 Vivid orange (high saturation) and dark browns are kept.
  3. BROWN       A red/orange hue that is dark is brown (wood, amber glass,
                 leather), not red or orange.
  4. NOT SURE -> NO WORD   When no colour has at least MIN_SHARE of the coloured
                 pixels (a jar that is blue, yellow and green), the answer is ""
                 and SENSE just says "pill bottle". A wrong colour is worse
                 than none for someone who cannot check it.

Big hollow furniture (a chair is mostly the wall seen through it) gets no
colour word at all: see NO_COLOUR_CATEGORIES.
"""

import numpy as np

try:
    import cv2
except ImportError:  # pure-logic tests without OpenCV
    cv2 = None

CORE_FRACTION = 0.6
SAT_MIN, VAL_MIN = 70, 60          # "strongly coloured" pixel (same as before)
NEUTRAL_SHARE = 0.15               # under this share of coloured pixels: white / gray / black
MIN_SHARE = 0.5                    # the winning colour needs this share, else no word
BROWN_MAX_V = {"red": 120, "orange": 150}   # darker than this: brown
SKIN_MIN_V, SKIN_MAX_S = 110, 150  # skin: light-ish and not vivid

# Hue bands, OpenCV hue 0-179
BANDS = [("red", 0, 10), ("orange", 10, 25), ("yellow", 25, 35), ("green", 35, 85),
         ("cyan", 85, 100), ("blue", 100, 130), ("purple", 130, 170), ("red", 170, 180)]

# Furniture: the box is mostly what is behind or through it, so a colour word misleads.
NO_COLOUR_CATEGORIES = {"chair", "couch", "bed", "table", "bench", "plant", "dining table", "potted plant"}


def core(crop, frac=CORE_FRACTION):
    h, w = crop.shape[:2]
    dy, dx = int(h * (1 - frac) / 2), int(w * (1 - frac) / 2)
    return crop[dy:h - dy, dx:w - dx]


def _skin(crop, hsv):
    ycc = cv2.cvtColor(crop, cv2.COLOR_BGR2YCrCb)
    cr, cb = ycc[..., 1], ycc[..., 2]
    s, v = hsv[..., 1], hsv[..., 2]
    return (cr >= 135) & (cr <= 173) & (cb >= 77) & (cb <= 127) & (v >= SKIN_MIN_V) & (s <= SKIN_MAX_S)


def colour_shares(crop):
    """({colour: share of coloured pixels}, coloured share of all non-skin pixels, hsv)."""
    hsv = cv2.cvtColor(crop, cv2.COLOR_BGR2HSV)
    h, s, v = hsv[..., 0], hsv[..., 1], hsv[..., 2]
    keep = ~_skin(crop, hsv)
    coloured = keep & (s >= SAT_MIN) & (v >= VAL_MIN)
    n_keep = int(np.count_nonzero(keep))
    n = int(np.count_nonzero(coloured))
    if n == 0 or n_keep == 0:
        return {}, 0.0, hsv, keep
    hues, vals = h[coloured], v[coloured]
    shares = {}
    for name, lo, hi in BANDS:
        band = (hues >= lo) & (hues < hi)
        if name in BROWN_MAX_V:
            dark = band & (vals < BROWN_MAX_V[name])
            if dark.any():
                shares["brown"] = shares.get("brown", 0.0) + np.count_nonzero(dark) / n
            band = band & ~dark
        c = int(np.count_nonzero(band))
        if c:
            shares[name] = shares.get(name, 0.0) + c / n
    return shares, n / n_keep, hsv, keep


def dominant_colour(crop, category=None):
    """'white', 'brown', ... or '' when SENSE should not say a colour."""
    if crop is None or crop.size == 0 or cv2 is None:
        return ""
    if category in NO_COLOUR_CATEGORIES:
        return ""
    c = core(crop)
    if c.size == 0:
        return ""
    shares, coloured, hsv, keep = colour_shares(c)
    if coloured < NEUTRAL_SHARE:
        v = hsv[..., 2][keep] if keep.any() else hsv[..., 2].ravel()
        median_v = float(np.median(v))
        return "black" if median_v < 60 else "white" if median_v > 125 else "gray"
    name, share = max(shares.items(), key=lambda kv: kv[1])
    return name if share >= MIN_SHARE else ""
