"""What the Android app asks of SENSE's Python (called from MainActivity.kt).

describe() turns the detector's boxes into the sentence SENSE would say, with SENSE's own
direction, distance and Hindi code. check() proves the rest of the Python works on this phone.
"""
import io
import json
import math
import os
import platform
import sys
import tempfile
import time
import unittest

import distance
import multilingual_tts
import spatial

# COCO names -> the names SENSE uses (as in sense_master.py)
SENSE_NAMES = {"cell phone": "phone", "dining table": "table", "potted plant": "plant"}
MAX_THINGS = 4

# SENSE's own tests that need no computer program (Tesseract), Pillow or the source tree
TEST_MODULES = [
    "changes.tests.test_changes", "diary.tests.test_diary", "guardian.tests.test_guardian",
    "lostfound.tests.test_lostfound", "mapping.tests.test_home_model", "mapping.tests.test_mapping",
    "mapping.tests.test_navigation", "mapping.tests.test_phase1", "mapping.tests.test_plan_from_image",
    "ocr.tests.test_controller", "ocr.tests.test_preprocessing", "ocr.tests.test_target_reading",
    "ocr.tests.test_text_filter", "ocr.tests.test_unclear", "reminders.tests.test_reminders",
    "upi.tests.test_amounts", "upi.tests.test_confirm", "upi.tests.test_guard", "upi.tests.test_link",
    "whereabouts.tests.test_whereabouts",
]
# three tests in those files look at the dashboard, sense_master.py or tools/, which the app does not carry
NOT_IN_APP = {
    "diary.tests.test_diary.DashboardTests.test_api",
    "diary.tests.test_diary.RoutingTests.test_diary_after_sos_and_reminders_before_upi",
    "lostfound.tests.test_lostfound.Stress.test_short_stress_run",
}


def describe(boxes_json, width, height, hindi=False):
    """[{"name", "score", "box": [x1, y1, x2, y2]}] -> {"text", "language"} as JSON."""
    long_side = max(width, height)
    f_px = distance.focal_px(long_side)      # the 65 degree view is along the long side
    said, seen = [], set()
    for d in sorted(json.loads(boxes_json), key=lambda d: -d["score"]):
        name = SENSE_NAMES.get(d["name"], d["name"])
        x1, _, x2, _ = d["box"]
        angle = math.degrees(math.atan(((x1 + x2) / 2 - width / 2) / f_px))
        where = spatial.direction_phrase(angle)
        if (name, where) in seen:
            continue
        seen.add((name, where))
        if name == "person":
            est = distance.person_distance(tuple(d["box"]), width, height, f_px)
        else:
            est = distance.object_distance(name, tuple(d["box"]), width, height, f_px)
        far = f", {distance.phrase(est)}" if est.known else ""
        article = "an" if name[0] in "aeiou" else "a"
        said.append(f"{article} {name} {where}{far}")
        if len(said) == MAX_THINGS:
            break
    if not said:
        text = "I do not see any familiar objects or people right now."
    else:
        text = "Currently, I see " + " and ".join(said) + "."
    if hindi:
        spoken = multilingual_tts.translate(text, multilingual_tts.HINDI)
        if spoken:
            return json.dumps({"text": spoken, "language": "hi"})
    return json.dumps({"text": text, "language": "en"})


def _picture_work_ms():
    """The optical flow SENSE does on every camera picture, on a made-up 640x480 picture."""
    import cv2
    import numpy as np
    rng = np.random.default_rng(1)
    a = cv2.GaussianBlur(rng.integers(0, 255, (480, 640), np.uint8), (0, 0), 3)
    a = cv2.normalize(a, None, 0, 255, cv2.NORM_MINMAX)
    b = np.roll(a, 4, axis=1)
    times = []
    for _ in range(10):
        t = time.perf_counter()
        points = cv2.goodFeaturesToTrack(a, 150, 0.25, 12, blockSize=7)
        moved, ok, _err = cv2.calcOpticalFlowPyrLK(a, b, points, None, winSize=(31, 31), maxLevel=3)
        times.append((time.perf_counter() - t) * 1000)
    shift = float(np.median((moved - points)[ok == 1][:, 0]))
    return sorted(times)[len(times) // 2], abs(shift - 4) < 0.5


def _memory_works(folder):
    import memory_db
    memory_db.close()
    memory_db.DB_PATH = os.path.join(folder, "check.db")
    memory_db.init_database()
    memory_db.set_setting("phone_test", "yes")
    memory_db.close()
    memory_db._get_conn()
    works = memory_db.get_setting("phone_test") == "yes"
    memory_db.close()
    return works


def check():
    """Everything as lines of text for the screen. Never raises."""
    import cv2
    import numpy
    lines = [f"Python {platform.python_version()}, OpenCV {cv2.__version__}, NumPy {numpy.__version__}"]
    folder = tempfile.mkdtemp()
    os.environ["SENSE_PRIVATE_DIR"] = os.path.join(folder, "private")
    try:
        ms, right = _picture_work_ms()
        lines.append(f"Movement tracking: {ms:.0f} ms a picture, {'correct' if right else 'WRONG RESULT'}")
    except Exception as e:  # noqa: BLE001
        lines.append(f"Movement tracking FAILED: {e!r}")
    try:
        lines.append("Memory database: " + ("works" if _memory_works(folder) else "FAILED"))
    except Exception as e:  # noqa: BLE001
        lines.append(f"Memory database FAILED: {e!r}")
    lines.append(run_tests())
    return "\n".join(lines)


def _each_test(suite):
    for t in suite:
        if isinstance(t, unittest.TestSuite):
            yield from _each_test(t)
        else:
            yield t


def run_tests():
    started = time.time()
    log = io.StringIO()
    everything = unittest.defaultTestLoader.loadTestsFromNames(TEST_MODULES)
    suite = unittest.TestSuite(t for t in _each_test(everything) if t.id() not in NOT_IN_APP)
    out, sys.stdout = sys.stdout, io.StringIO()
    try:
        result = unittest.TextTestRunner(stream=log, verbosity=0).run(suite)
    finally:
        sys.stdout = out
    bad = result.failures + result.errors
    print(log.getvalue())                    # full details in the phone's log
    text = (f"SENSE's own tests: {result.testsRun - len(bad) - len(result.skipped)} passed, {len(bad)} failed, "
            f"{len(result.skipped)} skipped, in {time.time() - started:.0f} s")
    for test, trace in bad[:15]:
        text += f"\n  FAILED {test.id()}: {trace.strip().splitlines()[-1][:160]}"
    return text
