"""check() proves that SENSE's Python works on this phone (called from CheckActivity.kt)."""
import io
import os
import platform
import sys
import tempfile
import time
import unittest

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
# needs Tesseract, so it runs in the emulator test
READING_TESTS = ["ocr.tests.test_engine_real"]
# three tests in those files look at the source tree or tools/, which the app does not carry
NOT_IN_APP = {
    "diary.tests.test_diary.DashboardTests.test_api",
    "diary.tests.test_diary.RoutingTests.test_diary_after_sos_and_reminders_before_upi",
    "lostfound.tests.test_lostfound.Stress.test_short_stress_run",
}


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


def run_tests(modules=TEST_MODULES):
    started = time.time()
    log = io.StringIO()
    everything = unittest.defaultTestLoader.loadTestsFromNames(list(modules))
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
