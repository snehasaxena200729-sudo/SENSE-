"""Optional monocular relative-depth estimator (Depth Anything V2 Small).

Stage A module: standalone and off by default unless explicitly enabled.
Returns float32 relative-depth maps where BIGGER values mean CLOSER (not metres).
Fails safely (logs one line and returns None) if dependencies or weights are missing.
"""

import os
import threading
import time

import cv2
import numpy as np

MODEL_ID = "depth-anything/Depth-Anything-V2-Small-hf"
DEFAULT_WIDTH = 384
DEFAULT_EVERY = 15
MAX_STEP_COST_MS = 150.0
LOG_EVERY_CALLS = 100


def depth_enabled(env=None):
    """True only when SENSE_DEPTH=on (off by default)."""
    env_map = os.environ if env is None else env
    return str(env_map.get("SENSE_DEPTH", "")).strip().lower() == "on"


def depth_interval(env=None, default=DEFAULT_EVERY):
    """Frame stride from SENSE_DEPTH_EVERY (default 15, >= 1)."""
    env_map = os.environ if env is None else env
    raw = str(env_map.get("SENSE_DEPTH_EVERY", default)).strip()
    try:
        return max(1, int(raw))
    except ValueError:
        return default


def colorize_depth(depth_map):
    """Convert float32 relative-depth map (bigger=closer) to a BGR heat image."""
    if depth_map is None or not isinstance(depth_map, np.ndarray) or depth_map.size == 0:
        return None
    d = depth_map.astype(np.float32, copy=False)
    lo, hi = float(np.min(d)), float(np.max(d))
    if hi - lo > 1e-6:
        norm = np.clip((d - lo) * (255.0 / (hi - lo)), 0, 255).astype(np.uint8)
    else:
        norm = np.zeros(d.shape, dtype=np.uint8)
    return cv2.applyColorMap(norm, cv2.COLORMAP_INFERNO)


def _pick_device(requested=None, torch_mod=None):
    """Choose 'cuda:0' when CUDA is available else 'cpu' (no model loaded yet)."""
    if requested is not None:
        return str(requested)
    if torch_mod is None:
        import torch as torch_mod
    return "cuda:0" if torch_mod.cuda.is_available() else "cpu"


class DepthCue:
    """Lazy-loaded relative-depth estimator with bounded cost tracking."""

    def __init__(self, model_id=MODEL_ID, max_width=DEFAULT_WIDTH, device=None,
                 estimator=None, pipeline_fn=None, torch_mod=None, log=print):
        self.model_id = model_id
        self.max_width = max(16, int(max_width))
        self._requested_device = device
        self.device = device if device is not None else "cpu"
        self._estimator = estimator
        self._pipeline_fn = pipeline_fn
        self._torch_mod = torch_mod
        self._log = log or (lambda *_a, **_k: None)
        self._failed = False
        self._logged_error = False
        self.last_cost_ms = 0.0

    @property
    def available(self):
        return not self._failed

    def _log_once(self, message):
        if not self._logged_error:
            self._logged_error = True
            self._log(message)

    def _load(self):
        if self._estimator is not None:
            return self._estimator
        if self._failed:
            return None
        try:
            torch_mod = self._torch_mod
            if torch_mod is None:
                import torch as torch_mod
            self.device = _pick_device(self._requested_device, torch_mod=torch_mod)
            pipe_fn = self._pipeline_fn
            if pipe_fn is None:
                from transformers import pipeline as pipe_fn
            pipe_device = 0 if self.device.startswith("cuda") else -1
            self._estimator = pipe_fn("depth-estimation", model=self.model_id, device=pipe_device)
            return self._estimator
        except Exception as exc:           # noqa: BLE001
            self._failed = True
            self._log_once(f"Depth disabled ({type(exc).__name__}: {exc})")
            return None

    def _resize_input(self, frame):
        h, w = frame.shape[:2]
        if w > self.max_width:
            new_w = self.max_width
            new_h = max(1, int(round(h * (new_w / float(w)))))
            return cv2.resize(frame, (new_w, new_h), interpolation=cv2.INTER_AREA)
        return frame

    @staticmethod
    def _to_pil_rgb(bgr_frame):
        from PIL import Image
        rgb = cv2.cvtColor(bgr_frame, cv2.COLOR_BGR2RGB)
        return Image.fromarray(rgb)

    @staticmethod
    def _extract_array(result):
        if isinstance(result, list):
            result = result[0] if result else None
        if isinstance(result, dict):
            raw = result.get("predicted_depth")
            if raw is None:
                raw = result.get("depth")
        else:
            raw = result
        if raw is None:
            return None
        if hasattr(raw, "detach"):
            raw = raw.detach()
        if hasattr(raw, "cpu"):
            raw = raw.cpu()
        if hasattr(raw, "numpy"):
            arr = raw.numpy()
        else:
            arr = np.asarray(raw)
        arr = np.squeeze(arr).astype(np.float32, copy=False)
        if arr.ndim != 2 or arr.size == 0:
            return None
        if not np.all(np.isfinite(arr)):
            arr = np.nan_to_num(arr, nan=0.0, posinf=0.0, neginf=0.0)
        return arr

    def estimate(self, frame):
        """Return float32 relative-depth map matching `frame` HxW (bigger = closer), or None."""
        t0 = time.perf_counter()
        try:
            if frame is None or not isinstance(frame, np.ndarray) or frame.ndim < 2 or frame.size == 0:
                return None
            h, w = frame.shape[:2]
            if h == 0 or w == 0:
                return None
            est = self._load()
            if est is None:
                return None
            small = self._resize_input(frame)
            pil_img = self._to_pil_rgb(small)
            out = est(pil_img)
            arr = self._extract_array(out)
            if arr is None:
                self._log_once("Depth disabled (estimator returned invalid depth map)")
                return None
            if arr.shape != (h, w):
                arr = cv2.resize(arr, (w, h), interpolation=cv2.INTER_LINEAR)
            return np.asarray(arr, dtype=np.float32)
        except Exception as exc:           # noqa: BLE001
            self._log_once(f"Depth inference failed ({type(exc).__name__}: {exc})")
            return None
        finally:
            self.last_cost_ms = (time.perf_counter() - t0) * 1000.0

    def warmup(self):
        """Preload weights and warm up inference kernels; never raises."""
        if self._failed:
            return False
        dummy = np.zeros((32, 32, 3), dtype=np.uint8)
        ok = self.estimate(dummy) is not None
        self.last_cost_ms = 0.0
        return ok


class BackgroundCue:
    """Runs a DepthCue on its own thread, so a depth picture never delays a warning.
    estimate() hands over the newest frame and returns the last finished map (or None)."""

    def __init__(self, cue):
        self.cue = cue
        self.last_cost_ms = 0.0
        self._wake = threading.Event()
        self._frame = None
        self._map = None
        threading.Thread(target=self._run, name="depth", daemon=True).start()

    @property
    def device(self):
        return self.cue.device

    def warmup(self):
        return self.cue.warmup()

    def estimate(self, frame):
        self._frame = frame
        self._wake.set()
        return self._map

    def _run(self):
        while True:
            self._wake.wait()
            self._wake.clear()
            result = self.cue.estimate(self._frame)
            self.last_cost_ms = self.cue.last_cost_ms
            if result is not None:
                self._map = result


class DepthOverlay:
    """Optional Stage B debug overlay: cadence, steady-camera gate, budget skip, HUD pip."""

    def __init__(self, cue=None, every=None, max_cost_ms=MAX_STEP_COST_MS,
                 log_every=LOG_EVERY_CALLS, log=print, env=None):
        self.cue = cue if cue is not None else DepthCue(log=log)
        self.every = max(1, int(every)) if every is not None else depth_interval(env)
        self.max_cost_ms = float(max_cost_ms)
        self.log_every = max(1, int(log_every))
        self._log = log or (lambda *_a, **_k: None)
        self.last_map = None
        self.call_count = 0
        self.skipped_count = 0
        self._costs = []
        self._over_budget = False

    def warmup(self):
        """Preload DepthCue before the camera loop so the first depth frame never stalls."""
        fn = getattr(self.cue, "warmup", None)
        return fn() if callable(fn) else False

    def maybe_update(self, frame, frame_count, is_moving):
        """Run depth at most every N steady frames unless the previous call exceeded budget."""
        if is_moving or (frame_count % self.every != 0):
            return False
        if self._over_budget:
            self.skipped_count += 1
            self._over_budget = False
            return False
        depth_map = self.cue.estimate(frame)
        cost = float(self.cue.last_cost_ms)
        self._over_budget = cost > self.max_cost_ms
        if depth_map is not None:
            self.last_map = depth_map
        self.call_count += 1
        self._costs.append(cost)
        if self.call_count % self.log_every == 0:
            arr = np.asarray(self._costs[-self.log_every :], dtype=np.float64)
            med = float(np.percentile(arr, 50))
            p95 = float(np.percentile(arr, 95))
            self._log(
                f"🧭 Depth cost ({self.call_count} calls, device={self.cue.device}): "
                f"median={med:.1f} ms p95={p95:.1f} ms, skipped={self.skipped_count}"
            )
        return depth_map is not None

    def draw(self, frame):
        """Draw a small colored depth picture in the bottom-right corner of `frame`."""
        if self.last_map is None or frame is None or not isinstance(frame, np.ndarray) or frame.ndim < 2:
            return
        fh, fw = frame.shape[:2]
        if fh < 60 or fw < 80:
            return
        color = colorize_depth(self.last_map)
        if color is None:
            return
        pip_w = min(160, max(48, fw // 4))
        pip_h = min(max(36, int(round(pip_w * (fh / float(fw))))), fh // 3)
        thumb = cv2.resize(color, (pip_w, pip_h), interpolation=cv2.INTER_AREA)
        margin = 10
        x2, y2 = fw - margin, fh - margin
        x1, y1 = x2 - pip_w, y2 - pip_h
        if x1 < 0 or y1 < 0:
            return
        frame[y1:y2, x1:x2] = thumb
        cv2.rectangle(frame, (x1, y1), (x2, y2), (255, 255, 255), 1)
        cv2.putText(frame, "DEPTH", (x1 + 4, y1 + 14), cv2.FONT_HERSHEY_SIMPLEX, 0.42, (255, 255, 255), 1)
