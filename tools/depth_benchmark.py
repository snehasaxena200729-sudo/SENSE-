"""Time DepthCue on an image, video file, camera index, or fake estimator.

Usage:
    python tools/depth_benchmark.py --source photo.jpg --frames 20
    python tools/depth_benchmark.py --source 0 --frames 30
    python tools/depth_benchmark.py --fake --frames 30
"""

import argparse
import os
import sys
import time

import cv2
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import platform_audio  # noqa: E402
from depth_cue import DEFAULT_WIDTH, DepthCue  # noqa: E402


def summarize_timings(timings_ms):
    """Return median and 95th-percentile timings (ms) from a list of durations."""
    if not timings_ms:
        return {"count": 0, "median_ms": 0.0, "p95_ms": 0.0}
    arr = np.asarray(timings_ms, dtype=np.float64)
    return {
        "count": int(arr.size),
        "median_ms": float(np.percentile(arr, 50)),
        "p95_ms": float(np.percentile(arr, 95)),
    }


def _fake_estimator(pil_img):
    w, h = pil_img.size
    return {"predicted_depth": np.linspace(1.0, 5.0, w * h, dtype=np.float32).reshape(h, w)}


def _read_frames(source, count):
    if source is None:
        return [np.zeros((480, 640, 3), dtype=np.uint8) for _ in range(count)]
    if isinstance(source, str) and os.path.isfile(source):
        img = cv2.imread(source)
        if img is not None:
            return [img for _ in range(count)]
    src = int(source) if isinstance(source, str) and source.isdigit() else source
    cap = platform_audio.open_video_capture(src, cv2)
    frames = []
    try:
        if not cap.isOpened():
            raise SystemExit(f"Could not open source: {source}")
        while len(frames) < count:
            ok, frame = cap.read()
            if not ok or frame is None:
                if isinstance(src, str) and frames:
                    cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                    continue
                break
            frames.append(frame)
    finally:
        cap.release()
    return frames


def run_benchmark(frames, cue):
    """Run one warmup call (if multiple frames) then record per-frame timings."""
    timings = []
    if len(frames) > 1:
        cue.estimate(frames[0])
    for frame in frames:
        t0 = time.perf_counter()
        out = cue.estimate(frame)
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        if out is None:
            break
        timings.append(elapsed_ms)
    stats = summarize_timings(timings)
    stats["device"] = cue.device
    return stats


def main(argv=None):
    ap = argparse.ArgumentParser(description="Benchmark DepthCue (Depth Anything V2 Small)")
    ap.add_argument("--source", default=None, help="Image path, video clip, or webcam index (e.g. 0)")
    ap.add_argument("--frames", type=int, default=20, help="Number of timed frames")
    ap.add_argument("--width", type=int, default=DEFAULT_WIDTH, help="Resize width for inference")
    ap.add_argument("--fake", action="store_true", help="Use an offline fake estimator (no model download)")
    args = ap.parse_args(argv)

    if args.frames < 1:
        ap.error("--frames must be >= 1")
    frames = _read_frames(args.source, args.frames)
    if not frames:
        print("No frames available to benchmark.")
        return 1
    cue = DepthCue(
        max_width=args.width,
        estimator=_fake_estimator if args.fake else None,
    )
    stats = run_benchmark(frames, cue)
    if stats["count"] == 0:
        print(f"Depth benchmark failed on device={stats['device']}.")
        return 1
    print(
        f"DepthCue device={stats['device']} width={args.width} frames={stats['count']} "
        f"median={stats['median_ms']:.1f} ms p95={stats['p95_ms']:.1f} ms"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
