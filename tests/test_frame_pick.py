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


class StillSkip(unittest.TestCase):
    def setUp(self):
        self.s = FP.StillSkip(enabled=True)
        self.g = textured()

    def runs(self, pics, stable=True, busy=False, t0=0.0, fps=15):
        return [not self.s.skip(p, stable, t0 + i / fps, busy) for i, p in enumerate(pics)]

    def test_off_never_skips(self):
        s = FP.StillSkip(enabled=False)
        self.assertFalse(any(s.skip(self.g, True, i / 15) for i in range(60)))

    def test_still_picture_settles_then_runs_twice_a_second(self):
        runs = self.runs([self.g] * 75)
        self.assertTrue(all(runs[:FP.StillSkip.SETTLE_RUNS]))
        self.assertLessEqual(sum(runs[30:75]), 7)            # 3 s: about 2 runs a second instead of 15
        gaps = [i for i, r in enumerate(runs) if r]
        self.assertLessEqual(max(b - a for a, b in zip(gaps, gaps[1:])), 8)

    def test_something_small_and_new_runs_at_once_and_settles_again(self):
        self.runs([self.g] * 40)
        changed = self.g.copy()
        changed[300:340, 600:640] = 255 - changed[300:340, 600:640]
        self.assertTrue(all(self.runs([changed] * 15, t0=40 / 15)))

    def test_slow_change_adds_up(self):
        flat = np.full((720, 1280), 100, np.uint8)
        self.runs([flat] * 40)
        fade = []
        for k in range(1, 8):                                 # 1 grey level a frame in one corner
            f = flat.copy()
            f[:80, :80] += k
            fade.append(f)
        self.assertIn(True, self.runs(fade, t0=40 / 15))

    def test_noise_is_not_a_change(self):
        rng = np.random.default_rng(0)
        pics = [np.clip(self.g + rng.normal(0, 10, self.g.shape), 0, 255).astype(np.uint8) for _ in range(40)]
        self.assertLess(sum(self.runs(pics)[20:]), 6)

    def test_moving_or_busy_runs_every_time(self):
        self.assertTrue(all(self.runs([self.g] * 30, stable=False)))
        self.assertTrue(all(self.runs([self.g] * 30, busy=True)))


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
