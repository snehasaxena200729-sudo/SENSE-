"""
tools/spatial_sound_e2e.py - the REAL sense_master.py loop, headless, with spatial pings recorded

    python tools/spatial_sound_e2e.py

Synthetic clips (coloured boxes, "detected" by tools/fake_yolo.py) run through
tools/smoke_run.py. The ping player is replaced by a recorder, so we can check
what the user would have heard, frame by frame:

  * "find my bottle" with the bottle on the LEFT  -> pings come from the left
  * ... on the RIGHT                               -> pings come from the right
  * ... straight ahead                             -> pings from the middle (within 10 deg)
  * no ping in a frame where SENSE spoke
  * "pings off" first -> no pings at all, spoken guidance still works
  * no "find" -> no pings

Needs only OpenCV and numpy: when the real ultralytics package is missing, a
stub module stands in (fake_yolo replaces YOLO anyway).
"""
import json
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))

import cv2  # noqa: E402
import numpy as np  # noqa: E402

W, H, FPS = 1280, 720, 15.0
YELLOW = (0, 200, 230)    # fake_yolo: bottle

WRAPPER = r"""
import json, sys, types, runpy, atexit
sys.path.insert(0, 'tools')
try:
    import ultralytics  # noqa: F401
except ImportError:
    sys.modules['ultralytics'] = types.ModuleType('ultralytics')
import fake_yolo
fake_yolo.install()
import cv2
cv2.destroyAllWindows = lambda *a, **k: None   # headless OpenCV has no windows
import spatial_audio
pings = []
def _play(self, ping):
    g = sys._getframe(1).f_globals
    pings.append({"frame": g.get("frame_count", 0) - 1, "az": ping["az"], "mode": ping["mode"],
                  "volume": ping["volume"]})
    return True
spatial_audio.PingPlayer.play = _play
atexit.register(lambda: json.dump(pings, open(PINGS, "w")))
sys.argv = ['smoke_run.py'] + ARGS
runpy.run_path('tools/smoke_run.py', run_name='__main__')
"""


def clip(path, x_centre, seconds=14):
    rng = np.random.default_rng(3)
    img = (rng.integers(70, 110, (H, W, 1)) * np.ones((1, 1, 3))).astype(np.uint8)
    x1 = int(x_centre - 30)
    img[420:560, x1:x1 + 60] = YELLOW
    vw = cv2.VideoWriter(path, cv2.VideoWriter_fourcc(*"mp4v"), FPS, (W, H))
    for _ in range(int(seconds * FPS)):
        vw.write(img)
    vw.release()


def run(video, frames, questions, tmp, tag):
    out_json = os.path.join(tmp, f"{tag}.json")
    pings_json = os.path.join(tmp, f"{tag}_pings.json")
    args = [video, str(frames), *[f"{q}@{f}" for q, f in questions], "--json", out_json, "--fast",
            "--db", os.path.join(tmp, f"{tag}.db")]
    code = WRAPPER.replace("PINGS", json.dumps(pings_json)).replace("ARGS", json.dumps(args))
    r = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True, timeout=900)
    if not os.path.exists(out_json):
        raise RuntimeError(f"{tag}: SENSE did not finish\n{r.stdout[-3000:]}\n{r.stderr[-3000:]}")
    with open(out_json) as f:
        run_ = json.load(f)
    run_["pings"] = json.load(open(pings_json)) if os.path.exists(pings_json) else []
    return run_


def main():
    tmp = tempfile.mkdtemp(prefix="spatial_e2e_")
    cases = [
        # (tag, bottle x, questions, check)
        ("left", 200, [("find the bottle", 40)], lambda p: p and all(x["az"] < -15 for x in p)),
        ("right", 1080, [("find the bottle", 40)], lambda p: p and all(x["az"] > 15 for x in p)),
        ("ahead", 640, [("find the bottle", 40)], lambda p: p and all(abs(x["az"]) <= 10 for x in p)),
        ("pings off", 200, [("pings off", 20), ("find the bottle", 60)], lambda p: not p),
        ("no find", 200, [], lambda p: not p),
    ]
    failures = 0
    for tag, x, questions, check in cases:
        path = os.path.join(tmp, f"{tag.replace(' ', '_')}.mp4")
        clip(path, x)
        r = run(path, 200, questions, tmp, tag.replace(" ", "_"))
        pings = r["pings"]
        said = [s for _, s in r["spoken"]]
        spoke_frames = {f for f, s in r["spoken"] if not s.startswith("[asked")}
        problems = []
        if r.get("error"):
            problems.append("crash: " + r["error"].strip().splitlines()[-1])
        if not check(pings):
            problems.append(f"pings wrong: {[round(p['az']) for p in pings][:12]}")
        clash = [p["frame"] for p in pings if p["frame"] in spoke_frames]
        if clash:
            problems.append(f"ping in a frame where SENSE spoke: {clash[:5]}")
        if questions and "find" in questions[-1][0] and not any("bottle" in s.lower() and "found" in s.lower() for s in said):
            problems.append("no spoken 'Found the bottle'")
        expected_az = (x / W - 0.5) * 65.0
        status = "PASS" if not problems else "FAIL"
        failures += bool(problems)
        print(f"{status}  {tag:10s} bottle at {expected_az:+5.1f} deg: {len(pings)} pings"
              + (f", az {min(p['az'] for p in pings):+.0f}..{max(p['az'] for p in pings):+.0f}" if pings else "")
              + f", {len(spoke_frames)} sentences")
        for p in problems:
            print("      " + p)
        if problems:
            for s in said[:12]:
                print("      said: " + s)
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
