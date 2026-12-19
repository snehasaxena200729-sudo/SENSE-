"""frame_pick.py: sharpest frame while walking (same YOLO budget), low-light averaging."""
import os
import sys
import unittest

import cv2
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import frame_pick as FP  # noqa: E402


def textured(seed=0):
    rng = np.random.default_rng(seed)
    return cv2.resize(rng.integers(0, 255, (45, 80), dtype=np.uint8), (1280, 720), interpolation=cv2.INTER_NEAREST)


def blur(img, k):
    return cv2.blur(img, (k, k)) if k > 1 else img


class SharpPick(unittest.TestCase):
    def test_off_is_the_old_rule(self):
        p = FP.SharpPicker(enabled=False)
        g = textured()
        self.assertEqual([p.should_run(g, i, False) for i in range(6)], [True, False, False, True, False, False])
        self.assertTrue(p.should_run(g, 7, True))

    def test_one_run_per_group_of_three(self):
        p = FP.SharpPicker(enabled=True)
        rng = np.random.default_rng(0)
        base = textured()
        runs = [p.should_run(blur(base, int(rng.choice([1, 9, 21]))), i, False) for i in range(30)]
        for g in range(10):
            self.assertEqual(sum(runs[3 * g:3 * g + 3]), 1)

    def test_prefers_the_sharp_frame(self):
        p = FP.SharpPicker(enabled=True)
        base = textured()
        for i in range(9):                                   # history: mixed blur
            p.should_run(blur(base, [3, 15, 25][i % 3]), i, False)
        got = [p.should_run(blur(base, k), 9 + j, False) for j, k in enumerate([25, 1, 25])]
        self.assertEqual(got, [False, True, False])          # the sharp middle frame, not the first

    def test_still_camera_runs_every_frame(self):
        p = FP.SharpPicker(enabled=True)
        self.assertTrue(all(p.should_run(textured(), i, True) for i in range(5)))


class LowLight(unittest.TestCase):
    def test_off_or_bright_or_moving_returns_the_frame(self):
        dark = np.full((72, 128, 3), 20, np.uint8)
        bright = np.full((72, 128, 3), 150, np.uint8)
        self.assertIs(FP.LowLight(enabled=False).frame_for_detector(dark, dark[..., 0], True), dark)
        self.assertIs(FP.LowLight(enabled=True).frame_for_detector(bright, bright[..., 0], True), bright)
        self.assertIs(FP.LowLight(enabled=True).frame_for_detector(dark, dark[..., 0], False), dark)

    def test_dark_still_frames_are_averaged_and_brightened(self):
        ll = FP.LowLight(enabled=True)
        rng = np.random.default_rng(0)
        scene = np.full((72, 128, 3), 30.0)
        outs = []
        for _ in range(4):
            f = np.clip(scene + rng.normal(0, 10, scene.shape), 0, 255).astype(np.uint8)
            outs.append(ll.frame_for_detector(f, f[..., 0], True))
        self.assertGreater(outs[-1].mean(), 60)                  # brighter
        self.assertLess(outs[-1].std(), outs[0].std() * 0.7)     # less noise than one frame
        ll.frame_for_detector(f, f[..., 0], False)               # moving: the average restarts
        self.assertEqual(len(ll.buf), 0)

    def test_env_flags(self):
        self.assertFalse(FP.SharpPicker().enabled if "SENSE_SHARP_PICK" not in os.environ else False)
        self.assertTrue(FP._on("SENSE_LOWLIGHT", {"SENSE_LOWLIGHT": "on"}))
        self.assertFalse(FP._on("SENSE_LOWLIGHT", {}))


if __name__ == "__main__":
    unittest.main()
