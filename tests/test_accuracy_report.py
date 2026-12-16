"""tools/accuracy_report.py: the simulated report runs, and the clip scorer counts right."""

import contextlib
import io
import os
import random
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import accuracy_report as ar  # noqa: E402
from personal_sim import chroma_signature, cv2, render  # noqa: E402


class TestSimulated(unittest.TestCase):
    def test_small_report_passes_the_safety_bars(self):
        with contextlib.redirect_stdout(io.StringIO()) as out:
            code = ar.main(["--cases", "60", "--seed", "3"])
        self.assertEqual(code, 0, out.getvalue())
        text = out.getvalue()
        for words in ("Object class held steady", "My phone", "Room recognition", "Home directions"):
            self.assertIn(words, text)

    def test_held_class_beats_the_detector(self):
        r = ar.run_objects(300, random.Random(5))
        self.assertGreater(r["held_frame_accuracy"], r["raw_frame_accuracy"] + 10)

    def test_start_answers(self):
        with contextlib.redirect_stdout(io.StringIO()):
            r = ar.run_nav(150, random.Random(8))
        self.assertGreaterEqual(r["start_understood"] + r["start_asked_which"], 99.0)
        self.assertEqual(r["arrived"], 100.0)


@unittest.skipIf(cv2 is None, "needs OpenCV")
class TestClipScorer(unittest.TestCase):
    def test_flipping_phone_on_a_clip(self):
        import numpy as np
        rng = np.random.default_rng(2)
        frames = []
        for k in range(60):
            cls = "remote" if k % 5 == 3 else "cell phone"
            crop = render("black", rng, size=(120, 70))
            dets = [(4, cls, 0.7 if cls == "cell phone" else 0.45, (100, 100, 170, 220), crop)]
            if k % 10 == 9:
                dets = []                                  # missed on this frame
            frames.append(dets)
        with contextlib.redirect_stdout(io.StringIO()):
            r = ar.score_clip(frames, "cell phone", "my phone", chroma_signature)
        self.assertEqual(r["frames"], 60)
        self.assertAlmostEqual(r["found"], 90.0)
        self.assertLess(r["raw_right"], 85.0)
        self.assertEqual(r["held_right"], 100.0)
        self.assertGreater(r["item_named"], 95.0)

    def test_unknown_class_and_missing_ultralytics(self):
        with contextlib.redirect_stdout(io.StringIO()) as out:
            code = ar.main(["clip", "nothing.mp4", "--expect", "cell phone"])
        try:
            import ultralytics  # noqa: F401
        except ImportError:
            self.assertEqual(code, 1)
            self.assertIn("pip install ultralytics", out.getvalue())


if __name__ == "__main__":
    unittest.main()
