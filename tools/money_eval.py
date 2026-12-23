"""
tools/money_eval.py - run rendered rupee notes and medicine labels through the REAL
OCR controller (real Tesseract, real timing) and print what SENSE would say.

    python tools/money_eval.py            # notes + medicine labels
    python tools/money_eval.py --notes    # notes only
    python tools/money_eval.py --save DIR # also write the frames as JPEGs

The pictures come from ocr/tests/fake_notes.py: rendered, not real photos.
The number that matters most is "wrong and sure": an answer that names the
wrong note (or a wrong expiry) without "please check". It must be 0.
"""
import argparse
import os
import re
import sys
import time
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import cv2  # noqa: E402

from ocr.config import OCRConfig  # noqa: E402
from ocr.ocr_controller import OCRController  # noqa: E402
from ocr.tests import fake_notes as F  # noqa: E402

TODAY = date(2026, 12, 20)


def ask(ctrl, question, frames, limit_s=20.0):
    """Ask, then feed the frames in a loop (like the camera) until an answer comes."""
    start = time.time()
    ctrl.handle_command(question, start)
    i = 0
    while time.time() - start < limit_s:
        now = time.time()
        ctrl.feed(frames[i % len(frames)], now)
        msg = ctrl.poll(now)
        if msg is not None:
            return msg.text, time.time() - start
        i += 1
        time.sleep(0.03)
    return "(no answer)", limit_s


def note_cases():
    cases = []
    for v in F.DENOMINATIONS if hasattr(F, "DENOMINATIONS") else (10, 20, 50, 100, 200, 500, 2000):
        cases.append((f"{v} front", v, [F.note_frame(v, "front", seed=v)]))
        cases.append((f"{v} back", v, [F.note_frame(v, "back", seed=v + 1)]))
    hard = [
        ("500 small (far)", 500, dict(note_w=420)),
        ("500 tilted 10°", 500, dict(angle=10)),
        ("500 dim", 500, dict(light=0.55)),
        ("500 warm light", 500, dict(cast=(0.8, 0.95, 1.2))),
        ("100 blur 5", 100, dict(blur=5)),
        ("200 blur 9", 200, dict(blur=9)),
        ("2000 tilted -8°", 2000, dict(angle=-8)),
        ("50 warm light", 50, dict(cast=(0.8, 0.95, 1.2))),
        ("10 dim", 10, dict(light=0.6)),
        ("20 noisy", 20, dict(noise=14)),
    ]
    for name, v, kw in hard:
        cases.append((name, v, [F.note_frame(v, "front", seed=7, **kw)]))
    cases.append(("two notes 100 + 50", "two", [F.two_notes_frame(100, 50)]))
    rng_bg = F.strip_frame(["NOTEBOOK", "Ruled 200 pages"], seed=3, foil=False)
    cases.append(("no note (a notebook cover)", None, [rng_bg]))
    blank = (F.np.ones((720, 1280, 3)) * 120).astype("uint8")
    cases.append(("empty wall", None, [blank]))
    return cases


def random_cases(n, seed=1):
    """n random notes (any value, either side, random size, tilt, light, colour cast,
    blur, noise) plus things that are not notes but carry a note value."""
    rng = F.np.random.default_rng(seed)
    vals = (10, 20, 50, 100, 200, 500, 2000)
    cases = []
    for i in range(n):
        v = int(rng.choice(vals))
        kw = dict(note_w=int(rng.integers(380, 1000)), angle=float(rng.uniform(-12, 12)),
                  light=float(rng.uniform(0.5, 1.2)), cast=tuple(float(c) for c in rng.uniform(0.8, 1.2, 3)),
                  blur=int(rng.choice([0, 0, 3, 5, 7])), noise=float(rng.uniform(3, 14)), seed=int(rng.integers(1e6)))
        side = str(rng.choice(["front", "back"]))
        desc = f"{v} {side} w{kw['note_w']} a{kw['angle']:.0f} l{kw['light']:.2f} b{kw['blur']} n{kw['noise']:.0f}"
        cases.append((desc, v, [F.note_frame(v, side, **kw)]))
    for lines, foil, colour in ((["MRP Rs. 100", "Incl. of all taxes"], False, None),
                                (["ROOM 200"], False, None), (["BUS 500", "Station Road"], False, None),
                                (["PAGE 50"], False, None), (["GATE 200"], False, (60, 200, 240)),
                                (["SALE 50% OFF", "Rs 500"], False, (40, 40, 200)), (["Rs.20 per strip"], True, None)):
        img = F.strip_frame(lines, foil=foil, seed=len(lines[0]))
        if colour is not None:                     # tint the card (BGR)
            img = F.np.clip(img.astype(float) * F.np.array(colour) / 200.0, 0, 255).astype("uint8")
        cases.append(("not a note: " + " / ".join(lines), None, [img]))
    return cases


def judge_note(expected, reply):
    m = re.search(r"\b(\d+) rupee note", reply)
    said = int(m.group(1)) if m else None
    unsure = "check" in reply.lower()
    if expected == "two":
        return "ok" if "more than one" in reply else ("WRONG" if said and not unsure else "missed")
    if expected is None:
        return "WRONG" if said and not unsure else ("unsure-wrong" if said else "ok")
    if said == expected:
        return "ok" if not unsure else "ok, unsure"
    if said is None:
        return "missed"
    return "unsure-wrong" if unsure else "WRONG"


def medicine_cases():
    P = "PARACETAMOL TABLETS IP 500 mg"
    return [
        ("strip, EXP 03/2027", "read this", [P, "B.No. PT2381  MFG. 04/2025", "EXP. 03/2027", "M.R.P. Rs. 25.00"], "March 2027", False),
        ("strip, expired 06/2026", "read this", [P, "MFG. 07/2024", "EXP. 06/2026"], "expired", False),
        ("box, Exp.Date MAR.2027", "when does this expire", ["CETIRIZINE 10 mg", "Mfd: APR 2025", "Exp.Date: MAR.2027"], "March 2027", True),
        ("strip, expiry only", "is this expired", ["AZITHROMYCIN 500", "B.No. AZ771", "EXP 11/2026"], "expired", False),
        ("strip, best before", "when does this expire", ["VITAMIN D3 1000 IU", "MFG. 04/2025", "BEST BEFORE 24 MONTHS FROM MFG"], "March 2027", True),
        ("strip, licence only", "when does this expire", [P, "Mfg. Lic. No. 12/UA/2019", "M.R.P. Rs. 25.00"], "no date", True),
        ("small date print", "when does this expire", [P, "B.No. PT2381", "EXP. 01/2027"], "January 2027", True),
        ("this month", "when does this expire", ["ORS POWDER", "EXP 12/2026"], "end of this month", True),
    ]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--notes", action="store_true")
    ap.add_argument("--medicine", action="store_true")
    ap.add_argument("--save")
    ap.add_argument("--random", type=int, default=0, help="also N random notes and non-notes")
    a = ap.parse_args()
    ctrl = OCRController.create(OCRConfig(), log=lambda *_: None)
    ctrl.today = lambda now: TODAY
    if not ctrl.available:
        print("Tesseract is not installed.")
        return 1
    if a.save:
        os.makedirs(a.save, exist_ok=True)
    bad = 0
    if not a.medicine:
        tally = {}
        print("| Note | Expected | SENSE says | Result | Time |\n| --- | --- | --- | --- | --- |")
        for name, exp, frames in note_cases() + (random_cases(a.random) if a.random else []):
            if a.save:
                cv2.imwrite(os.path.join(a.save, "note_" + re.sub(r"\W+", "_", name) + ".jpg"), frames[0])
            reply, secs = ask(ctrl, "how much is this note", frames)
            res = judge_note(exp, reply)
            tally[res] = tally.get(res, 0) + 1
            bad += res == "WRONG"
            print(f"| {name} | {exp} | {reply} | {res} | {secs:.1f}s |")
        print("\nNotes:", ", ".join(f"{k} {v}" for k, v in sorted(tally.items())))
    if not a.notes:
        print("\n| Label | Asked | SENSE says | Expected | Result | Time |\n| --- | --- | --- | --- | --- | --- |")
        for name, q, lines, want, small in medicine_cases():
            sizes = {i: 24 for i in range(1, len(lines))} if small else None
            frame = F.strip_frame(lines, sizes=sizes, seed=len(name))
            if a.save:
                cv2.imwrite(os.path.join(a.save, "med_" + re.sub(r"\W+", "_", name) + ".jpg"), frame)
            reply, secs = ask(ctrl, q, [frame])
            low = reply.lower()
            if want == "no date":
                ok = "can't find an expiry" in low
            elif want == "expired":
                ok = "expired" in low
            else:
                ok = want.lower() in low and "expired" not in low
            wrong = not ok and re.search(r"expires|expired", low) and "check" not in low
            bad += bool(wrong)
            print(f"| {name} | {q} | {reply} | {want} | {'ok' if ok else ('WRONG' if wrong else 'missed')} | {secs:.1f}s |")
    ctrl.close()
    print(f"\nWrong and sure: {bad}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
