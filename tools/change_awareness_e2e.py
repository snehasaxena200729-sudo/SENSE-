"""
tools/change_awareness_e2e.py - change awareness through the REAL sense_master.py
loop, with a restart in between.

    python tools/change_awareness_e2e.py [--out DIR]

No camera or photos needed: synthetic clips with solid coloured boxes, and
tools/fake_yolo.py "detecting" them, stand in for the camera and YOLO.
Everything after detection is SENSE's own code (tracking glue, identity,
events, whereabouts, change awareness, notifier, speech), run through
tools/smoke_run.py with a shared memory database between the two runs.

Scenarios (each: run 1, quit, run 2 with the same memory):
  1. the phone was on the table, now it is on the bed     -> "... was moved ..."
  2. the phone was next to the plant, now at the far end of the table
     (the move in docs/DEMO.md)                            -> "... it was next to the green plant ..."
  3. the chair was next to the bed, now it is far from it -> "Careful, the chair ..."
  4. "my phone" (taught) moved: after a restart SENSE only says it "looks
     like yours", so it says where YOUR phone was and where the look-alike is
  5. nothing moved                                         -> nothing about a move
"""
import argparse
import json
import os
import subprocess
import sys
import tempfile

import cv2
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
from fake_yolo import MARKERS  # noqa: E402

W, H, FPS = 1280, 720, 15
COLOUR = {cls: bgr for bgr, cls in MARKERS.items()}
PHONE, TABLE, BED, PLANT, CHAIR = 67, 60, 59, 58, 56

_rng = np.random.default_rng(7)
BACKGROUND = (_rng.integers(70, 110, (H, W, 1)) * np.ones((1, 1, 3))).astype(np.uint8)   # still texture


def scene(*objects):
    """objects: (class id, (x1, y1, x2, y2)), drawn back to front."""
    img = BACKGROUND.copy()
    for cls, (x1, y1, x2, y2) in objects:
        img[y1:y2, x1:x2] = COLOUR[cls]
    return img


def write(path, frame, seconds):
    vw = cv2.VideoWriter(path, cv2.VideoWriter_fourcc(*"mp4v"), FPS, (W, H))
    for _ in range(int(seconds * FPS)):
        vw.write(frame)
    vw.release()


def run(video, frames, db, out_json, questions=()):
    code = ("import sys, runpy; sys.path.insert(0, 'tools'); import fake_yolo; fake_yolo.install(); "
            f"sys.argv = ['smoke_run.py'] + {json.dumps([video, str(frames), *[f'{q}@{f}' for q, f in questions], '--json', out_json, '--db', db])}; "
            "runpy.run_path('tools/smoke_run.py', run_name='__main__')")
    subprocess.run([sys.executable, "-c", code], cwd=ROOT, stdout=subprocess.DEVNULL,
                   stderr=subprocess.DEVNULL, timeout=600)
    with open(out_json) as f:
        return json.load(f)


SCENARIOS = {
    "phone: table -> bed": (
        scene((TABLE, (200, 380, 1000, 700)), (PLANT, (520, 330, 620, 480)), (PHONE, (430, 440, 490, 480))),
        scene((BED, (100, 300, 1100, 700)), (PHONE, (600, 450, 660, 490))),
        lambda said: any("moved" in s and "on the table" in s and "on the bed" in s for s in said)),
    "demo: phone moved away from the plant, same table": (
        scene((TABLE, (100, 380, 1200, 700)), (PLANT, (520, 330, 620, 480)), (PHONE, (450, 440, 510, 480))),
        scene((TABLE, (100, 380, 1200, 700)), (PLANT, (520, 330, 620, 480)), (PHONE, (1000, 440, 1060, 480))),
        lambda said: any("moved" in s and "next to the green plant" in s for s in said)),
    "chair: next to the bed -> far from it": (
        scene((BED, (500, 300, 1150, 700)), (CHAIR, (330, 380, 480, 700))),
        scene((BED, (500, 300, 1150, 700)), (CHAIR, (40, 380, 180, 700))),
        lambda said: any(s.startswith("Careful, the") and "chair" in s and "moved" in s
                         and "next to the" in s and "bed" in s for s in said)),
    "taught 'my phone' moved: after a restart it only 'looks like yours'": (
        scene((TABLE, (100, 380, 1200, 700)), (PLANT, (520, 330, 620, 480)), (PHONE, (450, 440, 510, 480))),
        scene((TABLE, (100, 380, 1200, 700)), (PLANT, (520, 330, 620, 480)), (PHONE, (1000, 440, 1060, 480))),
        lambda said: any("your phone was next to the green plant" in s and "looks like yours" in s for s in said),
        [("this is my phone", 60)]),
    "nothing moved": (
        scene((TABLE, (200, 380, 1000, 700)), (PLANT, (520, 330, 620, 480)), (PHONE, (430, 440, 490, 480))),
        scene((TABLE, (200, 380, 1000, 700)), (PLANT, (520, 330, 620, 480)), (PHONE, (430, 440, 490, 480))),
        lambda said: not any("moved" in s for s in said)),
}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=None)
    ap.add_argument("--seconds", type=float, default=10.0)
    a = ap.parse_args()
    out = a.out or tempfile.mkdtemp(prefix="changes_e2e_")
    os.makedirs(out, exist_ok=True)
    n = int(a.seconds * FPS)
    failed = 0
    for k, (label, spec) in enumerate(SCENARIOS.items()):
        before, after, check = spec[:3]
        teach = spec[3] if len(spec) > 3 else []
        p1, p2 = os.path.join(out, f"s{k}_run1.mp4"), os.path.join(out, f"s{k}_run2.mp4")
        write(p1, before, a.seconds)
        write(p2, after, a.seconds)
        db = os.path.join(out, f"s{k}_memory.db")
        if os.path.exists(db):
            os.remove(db)
        open(db, "w").close()
        r1 = run(p1, n, db, os.path.join(out, f"s{k}_run1.json"), teach)
        r2 = run(p2, n, db, os.path.join(out, f"s{k}_run2.json"), [("what changed today", n - 20)])
        said = [t for _, t in r2["spoken"] if not t.startswith("[asked:")]
        ok = r1["error"] is None and r2["error"] is None and check(said)
        failed += not ok
        print(("PASS " if ok else "FAIL ") + label)
        for name, r in (("run 1", r1), ("run 2", r2)):
            if r["error"]:
                print(f"   {name} crashed:\n{r['error']}")
            for f, t in r["spoken"]:
                print(f"   {name} [{f}] {t}")
    print(f"\n{len(SCENARIOS) - failed} of {len(SCENARIOS)} scenarios passed. Clips and logs: {out}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
