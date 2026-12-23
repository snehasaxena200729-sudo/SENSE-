"""Bugs found by tools/stress_detection.py (18 Dec), each pinned by a test."""
import os
import random
import sys
import unittest
from unittest import mock

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.insert(0, os.path.join(ROOT, "tests"))

import household as H  # noqa: E402


class StressToolReadsTheApp(unittest.TestCase):
    def test_tables_come_from_sense_master(self):
        import detect_images as D
        self.assertEqual(D.ALLOWED_ITEMS["cell phone"], "phone")
        self.assertEqual(D.ALLOWED_ITEMS["dining table"], "table")      # HAZARD_ITEMS merged in
        self.assertIn("chair", D.MIN_CONFIDENCE)
        self.assertEqual(D._K["MIN_FRAMES_TO_CONFIRM"], 4)

    def test_logic_areas_pass_small_run(self):
        import stress_detection as S
        self.assertEqual(S.main(["--logic-only", "--scale", "0.05"]), 0)


class MergedBoxKeepsRawScore(unittest.TestCase):
    def test_lookup_conf(self):
        coco = [H.Det("bottle", 3, 0.3, (100, 100, 200, 300), 39, "coco")]
        house = [H.Det("bottle", H.ID_OFFSET + 1, 0.8, (102, 100, 200, 298), -1, "household")]
        out = H.Merger({"bottle": "bottle"}.get).merge(coco, house)
        self.assertEqual((out[0].conf, out[0].lookup_conf), (0.8, 0.3))
        # merged again (both models raise it twice): still the detector's own score
        again = H.Merger({"bottle": "bottle"}.get).merge(out, [H.Det("bottle", H.ID_OFFSET + 2, 0.9,
                                                                     (100, 100, 200, 300), -1, "household")])
        self.assertEqual(again[0].lookup_conf, 0.3)

    def test_sense_master_uses_it(self):
        src = open(os.path.join(ROOT, "sense_master.py"), encoding="utf-8").read()
        self.assertIn("raw_detection_box((x1, y1, x2, y2), det.lookup_conf, det.cls_id)", src)
        self.assertIn('raw_detection_box(cand["box"], cand["lookup_conf"], cand["cls_id"])', src)


class OneLiveEntryPerTrack(unittest.TestCase):
    def test_stale_name_of_the_same_track_is_dropped(self):
        src = open(os.path.join(ROOT, "sense_master.py"), encoding="utf-8").read()
        self.assertIn('if v.get("tid") == tid and k != display_name', src)
        self.assertIn('"tid": tid,', src)


class ConfidenceProfile(unittest.TestCase):
    def test_recall_profile_never_lowers_safety_classes(self):
        import detect_images as D
        prof = D.sense_constants(("CONF_PROFILES",))["CONF_PROFILES"]["recall"]
        for cls in ("chair", "person", "bottle", "phone", "remote"):
            self.assertNotIn(cls, prof)
        for cls, v in prof.items():
            self.assertLess(v, D.MIN_CONFIDENCE.get(cls, D.DEFAULT_MIN_CONFIDENCE))
            self.assertGreaterEqual(v, 0.35)
        src = open(os.path.join(ROOT, "sense_master.py"), encoding="utf-8").read()
        self.assertIn('os.environ.get("SENSE_CONF_PROFILE", "")', src)   # off unless asked for


class Tracker(unittest.TestCase):
    def test_default_and_botsort(self):
        self.assertEqual(H.tracker_config({}), "bytetrack.yaml")
        self.assertEqual(H.tracker_config({"SENSE_TRACKER": "botsort"}), "botsort.yaml")
        self.assertEqual(H.tracker_config({"SENSE_TRACKER": "nonsense"}), "bytetrack.yaml")


class Colour(unittest.TestCase):
    def test_grain_does_not_make_grey_green(self):
        from interactive.colour import read_colour
        from interactive_fakes import get_dominant_color_name
        rng = np.random.default_rng(1)
        wrong = 0
        for _ in range(40):
            img = np.full((100, 100, 3), (105, 105, 100), np.float32)
            img = np.clip(img + rng.normal(0, 14, img.shape), 0, 255).astype(np.uint8)
            r = read_colour(img, get_dominant_color_name)
            wrong += r.name not in ("gray", "white", "black")
        self.assertLessEqual(wrong, 2)

    def test_white_balance_only_when_switched_on(self):
        import interactive.config as C
        from interactive.colour import read_colour, white_balance
        from interactive_fakes import get_dominant_color_name
        warm = np.array([0.70, 0.93, 1.08], np.float32)
        cup = np.clip(np.full((100, 100, 3), 230, np.float32) * warm, 0, 255).astype(np.uint8)
        cast = tuple(140 * warm)
        self.assertGreater(white_balance(cup, cast)[..., 0].mean(), cup[..., 0].mean() + 30)   # blue lifted
        with mock.patch.object(C, "COLOUR_WHITE_BALANCE", True):
            self.assertEqual(read_colour(cup, get_dominant_color_name, cast=cast).name, "white")
        neutral = np.full((10, 10, 3), 100, np.uint8)
        self.assertIs(white_balance(neutral, (120, 121, 119)), neutral)   # no tint: untouched


class Vocabulary(unittest.TestCase):
    def test_bag_is_a_bag(self):
        import interactive.text as T
        self.assertEqual(T.class_in("how many bags can you see"), "bag")
        self.assertEqual(T.class_in("where is the suitcase"), "suitcase")

    def test_household_names_become_detectable(self):
        import interactive.text as T
        with mock.patch.dict(T.CLASS_WORDS), mock.patch.object(T, "DETECTABLE", set(T.DETECTABLE)), \
                mock.patch.object(T, "UNDETECTABLE_WORDS", set(T.UNDETECTABLE_WORDS)):
            self.assertEqual(T.undetectable_in("what colour is the wallet"), "wallet")
            T.add_detectable(["wallet", "glasses", "pill bottle"])
            self.assertIsNone(T.undetectable_in("what colour is the wallet"))
            self.assertEqual(T.class_in("how many wallets"), "wallet")
            self.assertEqual(T.plural("glasses", 2), "glasses")
            self.assertNotIn("pill bottle", T.DETECTABLE)


if __name__ == "__main__":
    random.seed(0)
    unittest.main()
