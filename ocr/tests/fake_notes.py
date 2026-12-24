"""Rendered test pictures for money and medicine reading (no real photos in git).

note_frame(500, side="front", ...)   a 1280x720 'webcam' frame with a rupee-note-like
                                      card on it: the note's colour, the value printed
                                      where real notes print it, the bank's name, a
                                      serial number, a year and some pattern.
strip_frame(["PARACETAMOL ...", "EXP. 03/2027"], ...)   a medicine strip / box label.

These are NOT real camera captures and NOT pictures of real notes: they have the
layout features SENSE relies on (big value digits, colour, bank words), so the
pipeline can be tested end to end with the real Tesseract. Real notes have
fine patterns, a portrait, a watermark and security thread that make reading
harder; see docs/MONEY_AND_MEDICINE.md for what still needs checking on the Mac.
"""
import os

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

# Main colour of each note of the current series (RGB), roughly as printed.
NOTE_RGB = {10: (150, 98, 62), 20: (196, 206, 112), 50: (112, 196, 214), 100: (172, 156, 212),
            200: (238, 196, 84), 500: (172, 172, 164), 2000: (206, 104, 168)}
WORDS = {10: "TEN", 20: "TWENTY", 50: "FIFTY", 100: "ONE HUNDRED", 200: "TWO HUNDRED",
         500: "FIVE HUNDRED", 2000: "TWO THOUSAND"}

_FONT_DIRS = ("/usr/share/fonts/truetype/dejavu", "/usr/share/fonts/truetype/liberation",
              "/System/Library/Fonts/Supplemental", "/Library/Fonts",
              os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "Fonts"))


def font(size, bold=True):
    names = (("DejaVuSans-Bold.ttf", "LiberationSans-Bold.ttf", "Arial Bold.ttf", "arialbd.ttf") if bold
             else ("DejaVuSans.ttf", "LiberationSans-Regular.ttf", "Arial.ttf", "arial.ttf"))
    for d in _FONT_DIRS:
        for n in names:
            p = os.path.join(d, n)
            if os.path.exists(p):
                return ImageFont.truetype(p, size)
    return ImageFont.load_default()


def _right(d, right_x, y, text, f, fill):
    """Text ending at right_x (real notes keep the big numeral inside the note)."""
    x0, _, x1, _ = d.textbbox((0, 0), text, font=f)
    d.text((right_x - (x1 - x0), y), text, font=f, fill=fill)


def _note_card(value, side, rng, w=1200):
    h = int(w * 66 / 150)                     # real notes are 66 mm tall (₹500: 150 mm wide)
    base = np.array(NOTE_RGB[value], float)
    img = np.ones((h, w, 3)) * base
    # soft pattern: lighter and darker waves, like the guilloche on a note
    yy, xx = np.mgrid[0:h, 0:w]
    img *= (0.92 + 0.08 * np.sin(xx / 23.0 + np.sin(yy / 41.0) * 3))[..., None]
    img = np.clip(img + rng.normal(0, 4, img.shape), 0, 255).astype(np.uint8)
    pil = Image.fromarray(img)
    d = ImageDraw.Draw(pil)
    dark = tuple(int(c * 0.35) for c in NOTE_RGB[value])
    s = w / 1200.0
    if side == "front":
        d.ellipse([int(w * 0.42), int(h * 0.12), int(w * 0.66), int(h * 0.86)], fill=tuple(int(c * 0.6) for c in NOTE_RGB[value]))
        d.text((int(40 * s), int(28 * s)), str(value), font=font(int(64 * s)), fill=dark)
        d.text((int(250 * s), int(40 * s)), "RESERVE BANK OF INDIA", font=font(int(34 * s)), fill=dark)
        d.text((int(250 * s), int(110 * s)), "GUARANTEED BY THE CENTRAL GOVERNMENT", font=font(int(16 * s), False), fill=dark)
        d.text((int(250 * s), int(140 * s)), f"I PROMISE TO PAY THE BEARER THE SUM OF {WORDS[value]} RUPEES",
               font=font(int(14 * s), False), fill=dark)
        d.text((int(60 * s), int(430 * s)), "6EK 512" + str(rng.integers(100, 999)), font=font(int(28 * s)), fill=(150, 30, 30))
        _right(d, w - int(40 * s), int(380 * s), "\u20b9" + str(value), font(int(110 * s)), dark)
    else:
        d.rectangle([int(w * 0.30), int(h * 0.20), int(w * 0.70), int(h * 0.75)], fill=tuple(int(c * 0.7) for c in NOTE_RGB[value]))
        _right(d, w - int(40 * s), int(40 * s), str(value), font(int(130 * s)), dark)
        d.text((int(40 * s), int(40 * s)), "2017", font=font(int(30 * s)), fill=dark)
        d.text((int(380 * s), int(440 * s)), "RESERVE BANK OF INDIA", font=font(int(30 * s)), fill=dark)
        d.text((int(40 * s), int(440 * s)), "\u20b9" + str(value), font=font(int(46 * s)), fill=dark)
    return cv2.cvtColor(np.array(pil), cv2.COLOR_RGB2BGR)


def _place(card, rng, note_w=760, angle=0.0, frame_wh=(1280, 720), centre=(0.5, 0.5)):
    fw, fh = frame_wh
    bg = cv2.GaussianBlur(rng.integers(70, 150, (fh, fw, 3)).astype(np.uint8), (31, 31), 0)
    cv2.rectangle(bg, (0, int(fh * 0.7)), (fw, fh), (90, 110, 130), -1)          # a table edge
    ch, cw = card.shape[:2]
    s = note_w / float(cw)
    M = cv2.getRotationMatrix2D((cw / 2, ch / 2), angle, s)
    M[0, 2] += fw * centre[0] - cw / 2
    M[1, 2] += fh * centre[1] - ch / 2
    warped = cv2.warpAffine(card, M, (fw, fh), flags=cv2.INTER_AREA)
    mask = cv2.warpAffine(np.full((ch, cw), 255, np.uint8), M, (fw, fh))
    out = bg.copy()
    out[mask > 128] = warped[mask > 128]
    return out


def degrade(img, rng, light=1.0, cast=(1.0, 1.0, 1.0), blur=0, noise=6, jpeg=80):
    out = img.astype(float) * light * np.array(cast)[None, None, :]
    out = np.clip(out + rng.normal(0, noise, out.shape), 0, 255).astype(np.uint8)
    if blur:
        out = cv2.GaussianBlur(out, (blur | 1, blur | 1), 0)
    ok, enc = cv2.imencode(".jpg", out, [cv2.IMWRITE_JPEG_QUALITY, jpeg])
    return cv2.imdecode(enc, cv2.IMREAD_COLOR)


def note_frame(value, side="front", note_w=760, angle=0.0, light=1.0, cast=(1.0, 1.0, 1.0),
               blur=0, noise=6, seed=0, centre=(0.5, 0.5)):
    rng = np.random.default_rng(seed)
    return degrade(_place(_note_card(value, side, rng), rng, note_w, angle, centre=centre),
                   rng, light, cast, blur, noise)


def two_notes_frame(a, b, seed=0):
    rng = np.random.default_rng(seed)
    left = _place(_note_card(a, "front", rng), rng, 600, 0, centre=(0.27, 0.45))
    right = _place(_note_card(b, "front", rng), rng, 600, 0, centre=(0.75, 0.45))
    both = left.copy()
    both[:, 640:] = right[:, 640:]
    return degrade(both, rng)


def strip_frame(lines, card_w=700, angle=0.0, light=1.0, blur=0, seed=0, foil=True, sizes=None):
    """A medicine strip (silver foil) or box label with the given lines of text."""
    rng = np.random.default_rng(seed)
    h = 90 + 62 * len(lines)
    w = 1100
    base = (205, 208, 212) if foil else (245, 245, 240)
    img = np.ones((h, w, 3)) * np.array(base, float)
    if foil:
        yy, xx = np.mgrid[0:h, 0:w]
        img *= (0.9 + 0.1 * np.sin(xx / 9.0 + yy / 17.0))[..., None]
    pil = Image.fromarray(np.clip(img, 0, 255).astype(np.uint8))
    d = ImageDraw.Draw(pil)
    y = 40
    for i, t in enumerate(lines):
        size = (sizes or {}).get(i, 52 if i == 0 else 34)
        d.text((40, y), t, font=font(size, bold=i == 0), fill=(25, 40, 120) if i == 0 else (30, 30, 30))
        y += size + 24
    card = cv2.cvtColor(np.array(pil)[:y + 30], cv2.COLOR_RGB2BGR)
    return degrade(_place(card, rng, card_w, angle), rng, light, blur=blur)
