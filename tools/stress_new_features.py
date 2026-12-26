"""
tools/stress_new_features.py - 10,000 random cases for each new feature that has no stress tool of its own.

    python tools/stress_new_features.py                    # every area, 10,000 cases each, about a minute
    python tools/stress_new_features.py 2000 --only money medicine --seed 3

  medicine  labels in every layout Indian strips use (one line, two lines, headings above the dates),
            with OCR slips, prices and batch numbers: the expiry date is right, or SENSE says it isn't
            sure, or it says it can't find one. A good medicine is never called expired for sure, an
            expired one is never called good for sure
  money     what Tesseract reads from a note over several pictures (last 0 hidden, stray numbers,
            other colours of light): "This is a ... note" is only said when it is that note
  held      things held up to the camera: no crash on odd boxes, furniture is never "held",
            a jar is never a phone
  camera    a camera that drops out, stops, comes back or raises: SENSE says so once, keeps going,
            says when it is back, and stops only after the limit
  frames    the background picture reader with a real thread: no picture twice, none out of order
  depth     the depth picture with random frames and broken models: right size or nothing, no crash
  gas       a stove seen on, off, by glimpses: no alarm from one stray box, always one when it is on

Pure logic: no camera, no Tesseract, no model. What only a real note, strip or camera
can show is in docs/PHYSICAL_TESTS.md.
"""
import argparse
import calendar
import contextlib
import io
import os
import random
import re
import sys
import time
from collections import Counter
from datetime import date

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import numpy as np  # noqa: E402

import camera_guard  # noqa: E402
import depth_cue  # noqa: E402
import gas_watch  # noqa: E402
import held  # noqa: E402
import latest_frame  # noqa: E402
import multilingual_tts as tts  # noqa: E402
from ocr import medicine, money  # noqa: E402
from ocr.config import OCRConfig  # noqa: E402
from ocr.ocr_engine import Word  # noqa: E402

CFG = OCRConfig()
TODAY = date(2026, 12, 24)
MONTHS = "JAN FEB MAR APR MAY JUN JUL AUG SEP OCT NOV DEC".split()


# ---------------------------------------------------------------- medicine
def _words(rng, lines, slip):
    out = []
    for li, line in enumerate(lines):
        for i, tok in enumerate(line.split()):
            conf = rng.uniform(88, 97)
            if slip and rng.random() < 0.08:
                conf = rng.uniform(20, 84)
            out.append(Word(tok, conf, 1, 1, li + 1, i + 1, 60 * i, 50 * li, 50, 30))
    return out


def _print_date(rng, y, m, d):
    yy = y if rng.random() < 0.6 else f"{y % 100:02d}"
    mm = f"{m:02d}" if rng.random() < 0.85 else str(m)
    sep = rng.choice("//-.")
    if d:
        return rng.choice([f"{d:02d}{sep}{mm}{sep}{y}", f"{d:02d} {MONTHS[m - 1]} {y}", f"{y}-{m:02d}-{d:02d}"])
    return rng.choice([f"{mm}{sep}{yy}", f"{mm}{sep}{yy}", f"{MONTHS[m - 1]}.{yy}", f"{MONTHS[m - 1]} {y}",
                       f"{MONTHS[m - 1]}-{yy}", f"{calendar.month_name[m]} {y}", f"{m:02d} / {y}", f"{y}/{m:02d}"])


def _slip(rng, text):
    """Letters Tesseract mixes up with digits, in the numbers only."""
    return re.sub(r"\d", lambda k: {"0": "O", "1": "l", "5": "S"}.get(k.group(0), k.group(0))
                  if rng.random() < 0.12 else k.group(0), text)


def medicine_case(rng):
    y, m = rng.randint(2022, 2031), rng.randint(1, 12)
    d = rng.randint(1, 28) if rng.random() < 0.2 else None
    k = y * 12 + m - 1 - rng.choice([12, 18, 24, 30, 36, 48])
    my, mm = k // 12, k % 12 + 1
    exp, mfg = _print_date(rng, y, m, d), _print_date(rng, my, mm, None)
    slips = rng.random() < 0.3
    if slips:
        exp, mfg = _slip(rng, exp), _slip(rng, mfg)
    el = rng.choice(["EXP.", "EXP", "Exp.Date:", "EXPIRY", "Exp. Dt.", "Expiry Date", "USE BEFORE", "Exp:", "E.D.", "USE BY"])
    ml = rng.choice(["MFG.", "MFG", "Mfg.Date:", "MFD", "Mfd. Dt.", "MFG. DATE", "M.Date", "Mfd:", "PKD."])
    price = rng.choice(["M.R.P. Rs 25.00", "MRP 2.10", "Rs.112.50 PER STRIP", "M.R.P. 48.75 INCL. OF ALL TAXES"])
    batch = rng.choice(["B.No. AB1234", "BATCH NO. 7HX02", "B. No. T2104", "Lot 88123"])
    kind = rng.choice(["line", "line", "lines", "table", "column", "price table", "swapped table", "exp only",
                       "mfg only", "none", "shelf", "glued"])
    want = (y, m)
    if kind == "line":
        lines = [f"{batch} {ml} {mfg} {el} {exp} {price}"]
    elif kind == "lines":
        lines = [batch, f"{ml} {mfg}", f"{el} {exp}", price]
        rng.shuffle(lines)
    elif kind == "table":
        lines = [f"{ml} {el}", f"{mfg} {exp}"]
    elif kind == "column":
        lines = [ml, el, mfg, exp]
    elif kind == "price table":
        lines = [f"B.No. {ml} {el} M.R.P.", f"AB{rng.randint(10, 99)} {mfg} {exp} {rng.randint(10, 99)}.00"]
    elif kind == "swapped table":
        lines = [f"{el} {ml}", f"{exp} {mfg}"]
    elif kind == "exp only":
        lines = ["PARACETAMOL TABLETS IP 500 mg", f"{el} {exp}", price]
    elif kind == "mfg only":
        lines, want = [batch, f"{ml} {mfg}", price], None
    elif kind == "none":
        lines, want = ["Mfg. Lic. No. 12/UA/2019", exp, price, "Store below 25 C"], None
    elif kind == "shelf":
        n = rng.choice([12, 18, 24, 36])
        k = my * 12 + mm - 1 + n - 1
        lines, want, d = [f"{ml} {mfg}", f"BEST BEFORE {n} MONTHS FROM MANUFACTURE"], (k // 12, k % 12 + 1), None
    else:
        exp, mfg, d = f"{m:02d}/{y}", f"{mm:02d}/{my}", None
        lines = [f"MFD.{mfg}EXP.{exp}"]
    ws = _words(rng, lines, slips)
    dates = medicine.find_dates(ws, CFG)
    s, expired = medicine.expiry_sentence(dates, TODAY)
    exps = [x for x in dates if x.kind == "expiry"]
    label = f"{kind} {lines}"
    if want is None:
        return [f"{label}: made up an expiry date: {s}"] if exps else []
    if not exps:
        return [] if slips else [f"{label}: expiry date not found ({s})"]
    errs = []
    good = (exps[0].year, exps[0].month) == want
    sure = "not sure" not in s
    if not good and sure:
        errs.append(f"{label}: said for sure {s!r}, it is {want}")
    if not slips and not (good and sure):
        errs.append(f"{label}: {s!r}, it is {want}")
    past = want < (TODAY.year, TODAY.month) or bool(d and want == (TODAY.year, TODAY.month) and d < TODAY.day)
    if good and expired != past:
        errs.append(f"{label}: expired={expired}, should be {past}")
    for lang in (tts.HINDI, tts.HINGLISH):
        t = tts.translate(s, lang)
        if t is None or str(want[0]) not in t and good:
            errs.append(f"no {lang} for {s!r}: {t!r}")
    return errs


# ---------------------------------------------------------------- money
HUES = {10: (8, 18), 20: (32, 44), 50: (86, 108), 100: (118, 154), 200: (18, 29), 500: None, 2000: (146, 176)}
BANK = ["RESERVE", "BANK", "INDIA", "GOVERNOR", "PROMISE", "BEARER", "GUARANTEED", "RUPEES"]


def money_case(rng):
    v = rng.choice(money.DENOMINATIONS)
    votes = money.MoneyVotes()
    hidden = rng.random() < 0.35                     # a finger over the last 0 in some pictures
    clean = rng.random() < 0.4
    shown = []
    for _ in range(rng.randint(2, 8)):
        toks = []
        for _ in range(rng.choice([0, 1, 1, 2, 3])):
            t = str(v)
            if not clean and hidden and rng.random() < 0.5:
                t = t[:-1]
            toks.append((rng.choice(["", "₹", "F", "Rs.", "%", ""]) + t + rng.choice(["", "", "/-", "."]), rng.uniform(76, 97), 90))
        for _ in range(rng.choice([0, 1, 2, 4])):
            toks.append((rng.choice(BANK), rng.uniform(76, 97), 25))
        if not clean and rng.random() < 0.15:        # small print and serial numbers
            toks.append((rng.choice(["2017", "6EK500123", "1", "10", "SOO", "1935"]), rng.uniform(40, 97), 20))
        ws = [Word(t, c, 1, 1, 1, i + 1, 40 + 70 * i, 60, 60, h) for i, (t, c, h) in enumerate(toks)]
        shown.append([w.text for w in ws])
        hue = HUES[v]
        colour = ("grey", None) if hue is None else ("hue", rng.randint(*hue))
        if not clean and rng.random() < 0.2:
            colour = rng.choice([None, ("grey", None)] + ([("hue", (colour[1] + rng.randint(-5, 5)) % 180)] if hue else []))
        votes.add(ws, None, CFG.money_min_conf, 1.0, colour=colour)
        if votes.reads >= CFG.money_min_reads and votes.confident():
            break
    a = votes.answer()
    errs = []
    m = re.match(r"This is a (\d+) rupee note\.", a)
    if m and int(m.group(1)) != v:
        errs.append(f"{v} note: {a!r} from {shown}")
    if clean and "more than one" in a:
        errs.append(f"{v} note: {a!r} from {shown}")
    if clean and f"{v} rupee note" not in a and sum(str(v) in t for r in shown for t in r) \
            and any(w in money.STRONG_NOTE_WORDS for w in votes.note_words):
        errs.append(f"{v} note, all clear: {a!r} from {shown}")
    for lang in (tts.HINDI, tts.HINGLISH):
        t = tts.translate(a, lang)
        if t is None or re.sub(r"\D", "", a) != re.sub(r"\D", "", t):
            errs.append(f"no {lang} for {a!r}: {t!r}")
    return errs


# ---------------------------------------------------------------- held
FURNITURE = ["chair", "couch", "bed", "dining table", "tv", "door", "refrigerator", "person", "toilet", "stairs"]


def held_case(rng):
    w, h = rng.choice([(1280, 720), (640, 480), (1920, 1080), (720, 1280), (0, 0)])

    def box():
        a, b = sorted(rng.uniform(-20, w + 20) for _ in range(2))
        c, d = sorted(rng.uniform(-20, h + 20) for _ in range(2))
        if rng.random() < 0.05:
            b = a
        return (a, c, b, d)
    name = rng.choice(sorted(held.HAND_ITEMS) + FURNITURE)
    b, people = box(), [box() for _ in range(rng.randint(0, 3))]
    on = held.is_held(name, b, people, w, h)
    new = held.held_name(name, b, [box() for _ in range(rng.randint(0, 2))])
    errs = []
    if on and (name in FURNITURE or not people or not w):
        errs.append(f"{name} {b} called held, people {people}, picture {w}x{h}")
    if on:
        share = (b[2] - b[0]) * (b[3] - b[1]) / (w * h)
        if not held.HELD_MIN_AREA <= share <= held.HELD_MAX_AREA:
            errs.append(f"{name} held at {share:.3f} of the picture")
    if new in ("cell phone", "phone") and held.ratio(b) < held.PHONE_MIN_RATIO:
        errs.append(f"{name} {b}: a squat thing is still called a phone")
    if new != name and name not in ("cell phone", "phone", "toothbrush"):
        errs.append(f"{name} renamed to {new}")
    # the same thing in a hand in the middle of the picture is always held
    if name in held.HAND_ITEMS and w:
        mid = (0.4 * w, 0.4 * h, 0.6 * w, 0.6 * h)
        if not held.is_held(name, mid, [(0.3 * w, 0.1 * h, 0.7 * w, h)], w, h):
            errs.append(f"{name} in the hand is not seen as held")
    return errs


# ---------------------------------------------------------------- camera
class _Camera:
    def __init__(self, state):
        self.state = state

    def read(self):
        if self.state["mode"] == "ok":
            return True, "picture"
        if self.state["mode"] == "raise":
            raise RuntimeError("camera")
        return (True, None) if self.state["mode"] == "none" else (False, None)

    def release(self):
        if self.state["mode"] == "raise":
            raise RuntimeError("release")


def camera_case(rng):
    state, now, errs = {"mode": "ok"}, 0.0, []

    def opener():
        if rng.random() < 0.3:
            raise RuntimeError("can't open")
        return _Camera(state)
    own = rng.random() < 0.5
    guard = camera_guard.CameraGuard(_Camera(state), opener, True, self_reconnecting=own)
    said, bad_since, lost = [], None, False
    for _ in range(rng.randint(20, 300)):
        now += rng.choice([0.03, 0.03, 0.4, 1.5])
        if rng.random() < 0.06:
            state["mode"] = rng.choice(["ok", "ok", "fail", "raise", "none"])
        good = state["mode"] == "ok"
        st, frame, words = guard.read(now)
        if good != (frame is not None):
            errs.append(f"camera {state['mode']} but frame={frame}")
        if words:
            said.append(words)
        if words == camera_guard.LOST:
            if lost:
                errs.append("said 'lost' twice")
            lost, bad_since = True, now
        if words == camera_guard.BACK:
            if not lost:
                errs.append("said 'back' without 'lost'")
            lost = False
        if good and lost:
            errs.append("the camera is back but SENSE did not say so")
        if st == "end":
            if now - bad_since < guard.give_up_s - 1e-6:
                errs.append("gave up too early")
            break
        if lost and now - bad_since > guard.give_up_s + 2:
            errs.append("never gave up")
    guard.release()
    return errs


# ---------------------------------------------------------------- frames (real threads)
class _Numbers:
    """A camera whose pictures are the numbers 1, 2, 3 ... with drop-outs."""

    def __init__(self, box, rng):
        self.box, self.rng = box, rng

    def read(self):
        r = self.rng.random()
        if r < 0.002:
            raise RuntimeError("camera")
        if r < 0.01:
            return False, None
        time.sleep(0.0005)            # a real camera waits for its next picture too
        self.box[0] += 1
        return True, self.box[0]

    def set(self, *_):
        return True

    def release(self):
        pass


def frames_area(rng, n):
    errs, used = [], 0
    for kind in ("phone", "webcam"):
        box, last = [0], 0
        if kind == "phone":
            reader = latest_frame.LatestFrameStream(lambda: _Numbers(box, rng), wait_s=0.2, reopen_every_s=0.002)
        else:
            reader = latest_frame.LatestFrame(lambda: _Numbers(box, rng))
        misses, end = 0, time.monotonic() + 25
        got = 0
        while got < n // 2 and time.monotonic() < end:
            ok, pic = reader.read()
            if not ok:
                misses += 1
                if misses > n:
                    errs.append(f"{kind}: no pictures")
                    break
                continue
            got += 1
            if pic <= last:
                errs.append(f"{kind}: picture {pic} after {last}")
            if reader.frame_time is None or abs(time.time() - reader.frame_time) > 1.5:
                errs.append(f"{kind}: wrong time on a picture")
            last = pic
        t = time.monotonic()
        reader.release()
        if time.monotonic() - t > 2.5:
            errs.append(f"{kind}: closing took too long")
        if got < n // 2:
            errs.append(f"{kind}: only {got} pictures in time")
        used += got
    return used, errs


# ---------------------------------------------------------------- depth
def depth_case(rng):
    h, w = rng.randint(1, 90), rng.randint(1, 120)
    frame = np.full((h, w, 3), rng.randint(0, 255), np.uint8)
    kind = rng.choice(["good", "good", "list", "nan", "none", "empty", "flat", "raise", "cube", "odd frame"])

    def model(img):
        a = np.random.default_rng(rng.randint(0, 9999)).random((rng.randint(2, 40), rng.randint(2, 40)), np.float32)
        if kind == "raise":
            raise RuntimeError("model")
        if kind == "nan":
            a[0, 0] = np.nan
            a[-1, -1] = np.inf
        return {"good": {"predicted_depth": a[None]}, "list": [{"depth": a}], "nan": {"depth": a}, "none": None,
                "empty": {"depth": np.zeros((0, 0))}, "flat": {"depth": a.ravel()}, "cube": {"depth": np.stack([a, a])}
                }.get(kind, {"depth": a})
    if kind == "odd frame":
        frame = rng.choice([None, np.zeros((0, 4, 3), np.uint8), "x", np.zeros(5)])
    cue = depth_cue.DepthCue(estimator=model, log=lambda *_: None)
    out = cue.estimate(frame)
    errs = []
    if kind in ("good", "list", "nan"):
        if out is None or out.shape != (h, w) or not np.isfinite(out).all() or out.dtype != np.float32:
            errs.append(f"{kind} {w}x{h}: got {None if out is None else (out.shape, out.dtype)}")
    elif out is not None and kind not in ("flat",):
        errs.append(f"{kind}: made up a depth picture")
    every = rng.randint(1, 20)
    overlay = depth_cue.DepthOverlay(cue=cue, every=every, log=lambda *_: None)
    for i in range(rng.randint(1, 25)):
        moving = rng.random() < 0.3
        before = overlay.call_count
        overlay.maybe_update(frame, i, moving)
        if overlay.call_count > before and (moving or i % every):
            errs.append("depth ran while moving or off its turn")
    if isinstance(frame, np.ndarray) and frame.ndim == 3:
        big = np.zeros((rng.randint(1, 300), rng.randint(1, 400), 3), np.uint8)
        overlay.draw(big)
        if big[: big.shape[0] // 2, : big.shape[1] // 2].any():
            errs.append("the depth picture covers the camera picture")
    return errs


# ---------------------------------------------------------------- gas
def gas_case(rng):
    g, now, errs = gas_watch.GasWatch(), 0.0, []
    on_run, last_warn, warned = [], None, False
    for _ in range(rng.randint(3, 8)):
        phase = rng.choice(["flame on", "knob on", "off", "nothing", "stray"])
        for i in range(rng.randint(5, 60)):
            now += rng.uniform(0.05, 0.25)
            dets = [("bottle", 0.9)]
            if phase in ("flame on", "knob on") and rng.random() < 0.8:
                dets.append((phase, rng.uniform(0.5, 0.95)))
            elif phase == "off" and rng.random() < 0.8:
                dets.append((rng.choice(["flame off", "knob off"]), rng.uniform(0.5, 0.95)))
            elif phase == "stray" and i == 4:
                dets.append(("flame on", rng.uniform(0.3, 0.95)))
            seen = any(n in gas_watch.ON_NAMES and c >= g.MIN_CONF for n, c in dets)
            on_run = [t for t in on_run if now - t <= g.WINDOW_S] + ([now] if seen else [])
            words = g.update(dets, now)
            if words in (gas_watch.WARN_FLAME, gas_watch.WARN_KNOB):
                if len(on_run) < g.CONFIRM_FRAMES:
                    errs.append("alarm from a stray box")
                last_warn, warned = now, True
            elif words == gas_watch.NOW_OFF:
                if not warned or now - g.last_on_at < g.OFF_CONFIRM_S:
                    errs.append("said 'off now' too early")
                warned = False
            elif seen and len(on_run) >= g.CONFIRM_FRAMES and (last_warn is None or now - last_warn > g.REPEAT_S):
                errs.append("the gas is on and nothing was said")
        a = g.answer(now, lambda s: "a moment ago")
        if phase in ("flame on", "knob on") and len(on_run) >= g.CONFIRM_FRAMES and "gas is on" not in a \
                and "gas was on" not in a:
            errs.append(f"the gas is on, answered {a!r}")
    return errs


CASES = {"medicine": medicine_case, "money": money_case, "held": held_case, "camera": camera_case,
         "depth": depth_case, "gas": gas_case}


def run(area, n, seed, show):
    t0, rng, bad, n_bad = time.time(), random.Random(f"{area}{seed}"), Counter(), 0
    with contextlib.redirect_stdout(io.StringIO()):      # the camera code writes a line per drop-out
        if area == "frames":
            done, errs = frames_area(rng, n)
            n_bad = len(errs)
            bad.update(errs)
        else:
            done = n
            for i in range(n):
                try:
                    errs = CASES[area](random.Random(f"{area}{seed}:{i}"))
                except Exception as e:                   # noqa: BLE001  a crash is a failed case
                    errs = [f"crash {type(e).__name__}: {e}"]
                n_bad += bool(errs)
                bad.update(f"case {i}: {e}" for e in errs)
    print(f"{area:9s} {done:6d} cases  {n_bad:5d} failed  {time.time() - t0:5.1f} s")
    for e in list(bad)[:show]:
        print("     ", e[:300])
    return n_bad


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("n", nargs="?", type=int, default=10000, help="cases per feature")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--show", type=int, default=6)
    ap.add_argument("--only", nargs="*", choices=list(CASES) + ["frames"])
    a = ap.parse_args()
    failed = sum(run(area, a.n, a.seed, a.show) for area in (a.only or list(CASES) + ["frames"]))
    print("PASS" if not failed else f"FAIL: {failed}")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
