"""
tools/demo_rehearsal.py - the docs/DEMO.md sequence through the REAL
sense_master.py loop, with the restart, on synthetic clips.

    python tools/demo_rehearsal.py [--out DIR]

Run 1 (setup): the camera looks at the table: plant, phone next to it, bottle.
Run 2 (on stage, after a judge moved the phone along the table):
    the camera looks at the table          -> "The blue phone was moved ..."
    turns about 90 degrees away            -> "where is the bottle?" answered from memory
                                              with "on the table" and a turn hint
    walks toward a chair                   -> one "Careful, a chair ..." warning
    "what changed today?"                  -> the phone move
tools/fake_yolo.py stands in for YOLO (coloured boxes); everything after
detection is SENSE's own code. Camera, microphone, voice and real objects are
not covered: rehearse those on the Mac.
"""
import argparse
import os
import sys
import tempfile

import cv2
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
from change_awareness_e2e import run       # noqa: E402
from fake_yolo import MARKERS              # noqa: E402

W, H, FPS = 1280, 720, 15
C = {cls: bgr for bgr, cls in MARKERS.items()}
PHONE, TABLE, PLANT, BOTTLE, CHAIR = 67, 60, 58, 39, 56
TEACH = []


def room(objects, seed=3):
    """A still room three pictures wide; the camera sees a 1280-wide window of it."""
    rng = np.random.default_rng(seed)
    bg = (rng.integers(60, 120, (H, W * 3 // 8, 1)).repeat(8, 1) * np.ones((1, 1, 3))).astype(np.uint8)
    img = cv2.GaussianBlur(cv2.resize(bg, (W * 3, H)), (0, 0), 3)
    for cls, (x1, y1, x2, y2) in objects:
        img[y1:y2, x1:x2] = C[cls]
    return img


def walk_to_chair(wall, seconds=8):
    """1:10 - walking toward a chair from about 5 m to 1 m: it grows as 1/distance
    and the room around it zooms a little."""
    frames, n = [], int(seconds * FPS)
    for i in range(n + 2 * FPS):
        d = 5 - 4 * min(i, n) / n
        s = 1 + 0.15 * (5 / d - 1)
        f = cv2.resize(wall, None, fx=s, fy=s)
        oy, ox = (f.shape[0] - H) // 2, (f.shape[1] - W) // 2
        f = f[oy:oy + H, ox:ox + W].copy()
        ch = int(min(700, 160 * 5 / d))
        cw = int(ch * 0.6)
        x1, y2 = W // 2 - cw // 2, min(H, 420 + int(ch * 0.55))
        f[max(0, y2 - ch):y2, x1:x1 + cw] = C[CHAIR]
        frames.append(f)
    return frames


def write(path, frames):
    vw = cv2.VideoWriter(path, cv2.VideoWriter_fourcc(*"mp4v"), FPS, (W, H))
    for f in frames:
        vw.write(f)
    vw.release()
    return len(frames)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=None)
    a = ap.parse_args()
    out = a.out or tempfile.mkdtemp(prefix="demo_rehearsal_")
    os.makedirs(out, exist_ok=True)
    table = [(TABLE, (100, 380, 1200, 700)), (PLANT, (520, 330, 620, 480)), (BOTTLE, (800, 400, 850, 480))]
    before = room(table + [(PHONE, (450, 440, 510, 480))])
    after = room(table + [(PHONE, (1000, 440, 1060, 480))])
    turn, pan = W * 1.6, 2 * FPS
    n1 = write(os.path.join(out, "run1.mp4"), [before[:, :W].copy()] * (10 * FPS))
    frames = [after[:, :W].copy()] * (6 * FPS)
    for i in range(pan):
        x = int(turn * (0.5 - 0.5 * np.cos(np.pi * i / pan)))
        frames.append(after[:, x:x + W].copy())
    wall = after[:, int(turn):int(turn) + W].copy()
    frames += [wall] * (8 * FPS)
    walk_start = len(frames)
    frames += walk_to_chair(wall)
    n2 = write(os.path.join(out, "run2.mp4"), frames)
    db = os.path.join(out, "memory.db")
    if os.path.exists(db):
        os.remove(db)
    open(db, "w").close()
    r1 = run(os.path.join(out, "run1.mp4"), n1, db, os.path.join(out, "run1.json"), TEACH)
    ask_where = 6 * FPS + pan + 4 * FPS
    r2 = run(os.path.join(out, "run2.mp4"), n2, db, os.path.join(out, "run2.json"),
             [("where is the bottle", ask_where), ("what changed today", n2 - 10)])
    said = [(f, t) for f, t in r2["spoken"] if t != "?"]
    answer = {}
    for k, (_, t) in enumerate(said):
        if t.startswith("[asked: ") and k + 1 < len(said):
            answer[t[8:-1]] = said[k + 1][1]
    where = answer.get("where is the bottle", "")
    checks = [
        ("no crash", r1["error"] is None and r2["error"] is None),
        ("0:30 the phone move is announced before the turn",
         any(f < 6 * FPS and "phone was moved" in t and "next to the green plant" in t for f, t in said)),
        ("0:50 'where is the bottle?' says 'on the table'", "on the table" in where),
        ("0:50 ... and how to turn to face it", "turn about" in where and "to your left" in where),
        ("'what changed today?' names the phone", "phone was moved" in answer.get("what changed today", "")),
        ("1:10 one chair warning while walking toward it",
         sum(1 for f, t in said if f >= walk_start and t.startswith("Careful, a chair")) == 1),
    ]
    for f, t in said:
        print(f"   [{f}] {t}")
    failed = 0
    for label, ok in checks:
        failed += not ok
        print(("PASS " if ok else "FAIL ") + label)
    print(f"Clips and logs: {out}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
