"""Offline unit tests for Stage A: depth_cue.py and tools/depth_benchmark.py."""

import os
import sys
import types
import unittest

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
TOOLS = os.path.join(ROOT, "tools")
if TOOLS not in sys.path:
    sys.path.insert(0, TOOLS)

import depth_cue  # noqa: E402
import depth_benchmark  # noqa: E402


class _FakeTensor:
    def __init__(self, arr):
        self._arr = np.asarray(arr, dtype=np.float32)

    def detach(self):
        return self

    def cpu(self):
        return self

    def numpy(self):
        return self._arr


class TestDepthCue(unittest.TestCase):
    def test_lazy_load_does_not_initialize_in_init(self):
        calls = []

        def fake_pipeline(task, model, device):
            calls.append((task, model, device))
            return lambda img: {"predicted_depth": _FakeTensor(np.ones((img.size[1], img.size[0])))}

        fake_torch = types.SimpleNamespace(cuda=types.SimpleNamespace(is_available=lambda: False))
        cue = depth_cue.DepthCue(pipeline_fn=fake_pipeline, torch_mod=fake_torch)
        self.assertEqual(calls, [])

        frame = np.zeros((480, 640, 3), dtype=np.uint8)
        out = cue.estimate(frame)
        self.assertIsNotNone(out)
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0], ("depth-estimation", depth_cue.MODEL_ID, -1))
        self.assertEqual(cue.device, "cpu")
        self.assertGreaterEqual(cue.last_cost_ms, 0.0)

        # Second frame reuses loaded pipeline without calling pipeline_fn again
        cue.estimate(frame)
        self.assertEqual(len(calls), 1)

    def test_selects_gpu_when_cuda_available(self):
        calls = []

        def fake_pipeline(task, model, device):
            calls.append(device)
            return lambda img: {"predicted_depth": np.ones((img.size[1], img.size[0]), dtype=np.float32)}

        fake_torch = types.SimpleNamespace(cuda=types.SimpleNamespace(is_available=lambda: True))
        cue = depth_cue.DepthCue(pipeline_fn=fake_pipeline, torch_mod=fake_torch)
        cue.estimate(np.zeros((240, 320, 3), dtype=np.uint8))
        self.assertEqual(calls, [0])
        self.assertEqual(cue.device, "cuda:0")

    def test_resizes_input_to_max_width_and_restores_output_shape(self):
        seen_sizes = []

        def fake_estimator(pil_img):
            w, h = pil_img.size
            seen_sizes.append((w, h))
            # Top half closer (10.0), bottom half farther (2.0)
            depth = np.full((h, w), 2.0, dtype=np.float32)
            depth[: h // 2, :] = 10.0
            return {"predicted_depth": depth}

        frame = np.zeros((720, 1280, 3), dtype=np.uint8)
        cue = depth_cue.DepthCue(max_width=384, estimator=fake_estimator)
        depth_map = cue.estimate(frame)

        self.assertEqual(seen_sizes, [(384, 216)])
        self.assertEqual(depth_map.shape, (720, 1280))
        self.assertEqual(depth_map.dtype, np.float32)
        # Bigger value means closer: top region > bottom region preserved after resize
        self.assertGreater(float(depth_map[:200, :].mean()), float(depth_map[-200:, :].mean()))

    def test_safe_failure_when_model_or_transformers_missing(self):
        logs = []

        def broken_pipeline(*_a, **_k):
            raise ModuleNotFoundError("No module named 'transformers'")

        fake_torch = types.SimpleNamespace(cuda=types.SimpleNamespace(is_available=lambda: False))
        cue = depth_cue.DepthCue(pipeline_fn=broken_pipeline, torch_mod=fake_torch, log=logs.append)
        frame = np.zeros((240, 320, 3), dtype=np.uint8)

        self.assertIsNone(cue.estimate(frame))
        self.assertIsNone(cue.estimate(frame))
        self.assertFalse(cue.available)
        self.assertEqual(len(logs), 1)
        self.assertIn("Depth disabled", logs[0])

    def test_invalid_frame_or_inference_error_returns_none(self):
        logs = []
        cue_none = depth_cue.DepthCue(estimator=lambda _img: {"predicted_depth": np.ones((2, 2))})
        self.assertIsNone(cue_none.estimate(None))
        self.assertIsNone(cue_none.estimate(np.zeros((0, 0, 3), dtype=np.uint8)))

        def failing_est(_img):
            raise RuntimeError("boom")

        cue_err = depth_cue.DepthCue(estimator=failing_est, log=logs.append)
        self.assertIsNone(cue_err.estimate(np.zeros((100, 100, 3), dtype=np.uint8)))
        self.assertEqual(len(logs), 1)
        self.assertGreaterEqual(cue_err.last_cost_ms, 0.0)


class TestDepthBenchmark(unittest.TestCase):
    def test_summarize_timings_and_main_fake(self):
        stats = depth_benchmark.summarize_timings([10.0, 20.0, 30.0, 40.0, 100.0])
        self.assertEqual(stats["count"], 5)
        self.assertAlmostEqual(stats["median_ms"], 30.0)
        self.assertGreater(stats["p95_ms"], stats["median_ms"])
        self.assertEqual(depth_benchmark.summarize_timings([])["count"], 0)
        self.assertEqual(depth_benchmark.main(["--fake", "--frames", "5"]), 0)


class TestDepthOverlay(unittest.TestCase):
    def test_env_defaults_and_overrides(self):
        self.assertFalse(depth_cue.depth_enabled({}))
        self.assertFalse(depth_cue.depth_enabled({"SENSE_DEPTH": "off"}))
        self.assertTrue(depth_cue.depth_enabled({"SENSE_DEPTH": "on"}))
        self.assertTrue(depth_cue.depth_enabled({"SENSE_DEPTH": "ON"}))
        self.assertEqual(depth_cue.depth_interval({}), 15)
        self.assertEqual(depth_cue.depth_interval({"SENSE_DEPTH_EVERY": "25"}), 25)
        self.assertEqual(depth_cue.depth_interval({"SENSE_DEPTH_EVERY": "bad"}), 15)

    def test_steady_gating_cadence_budget_skip_and_100_call_log(self):
        calls = []
        logs = []

        class FakeCue:
            device = "cpu"
            last_cost_ms = 20.0

            def estimate(self, frame):
                calls.append(len(calls))
                return np.linspace(1.0, 10.0, frame.shape[0] * frame.shape[1], dtype=np.float32).reshape(
                    frame.shape[:2]
                )

        cue = FakeCue()
        overlay = depth_cue.DepthOverlay(cue=cue, every=15, max_cost_ms=150.0, log_every=100, log=logs.append)
        frame = np.zeros((240, 320, 3), dtype=np.uint8)

        # Skipped when moving or not Nth frame
        self.assertFalse(overlay.maybe_update(frame, 14, is_moving=False))
        self.assertFalse(overlay.maybe_update(frame, 15, is_moving=True))
        self.assertEqual(overlay.call_count, 0)

        # Runs on 15th steady frame
        self.assertTrue(overlay.maybe_update(frame, 15, is_moving=False))
        self.assertEqual(overlay.call_count, 1)
        self.assertIsNotNone(overlay.last_map)

        # If previous call cost > 150 ms, next scheduled call is skipped once
        cue.last_cost_ms = 220.0
        self.assertTrue(overlay.maybe_update(frame, 30, is_moving=False))   # records 220ms -> arms skip
        self.assertFalse(overlay.maybe_update(frame, 45, is_moving=False))  # skipped!
        self.assertEqual(overlay.skipped_count, 1)
        cue.last_cost_ms = 25.0
        self.assertTrue(overlay.maybe_update(frame, 60, is_moving=False))   # resumes cleanly

        # Logs measured cost every 100 depth calls
        while overlay.call_count < 100:
            overlay.maybe_update(frame, 15, is_moving=False)
        self.assertEqual(len(logs), 1)
        self.assertIn("100 calls", logs[0])
        self.assertIn("median=", logs[0])

    def test_draw_overlay_modifies_bottom_right_corner_only(self):
        class FakeCue:
            device = "cpu"
            last_cost_ms = 5.0

            def estimate(self, frame):
                h, w = frame.shape[:2]
                return np.linspace(0.0, 5.0, h * w, dtype=np.float32).reshape(h, w)

        overlay = depth_cue.DepthOverlay(cue=FakeCue(), every=1)
        frame = np.zeros((360, 640, 3), dtype=np.uint8)
        overlay.draw(frame)  # no-op before first map
        self.assertEqual(int(frame.sum()), 0)

        overlay.maybe_update(frame, 1, is_moving=False)
        overlay.draw(frame)
        # Top-left HUD area untouched; bottom-right corner contains the colored depth thumbnail
        self.assertEqual(int(frame[:100, :200].sum()), 0)
        self.assertGreater(int(frame[-120:, -180:].sum()), 0)

    def test_warmup_preloads_once_and_resets_cost(self):
        calls = []

        def fake_pipeline(task, model, device):
            calls.append((task, model, device))
            return lambda img: {"predicted_depth": np.ones((img.size[1], img.size[0]), dtype=np.float32)}

        fake_torch = types.SimpleNamespace(cuda=types.SimpleNamespace(is_available=lambda: False))
        cue = depth_cue.DepthCue(pipeline_fn=fake_pipeline, torch_mod=fake_torch)
        ov = depth_cue.DepthOverlay(cue=cue, every=15)
        self.assertEqual(calls, [])
        self.assertTrue(ov.warmup())
        self.assertEqual(len(calls), 1)
        self.assertEqual(cue.last_cost_ms, 0.0)


if __name__ == "__main__":
    unittest.main()
