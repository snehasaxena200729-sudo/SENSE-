"""
tools/camera_speed.py - is the camera working, and how fast is it?

    python tools/camera_speed.py                          the built-in webcam
    python tools/camera_speed.py --source 1               another webcam
    python tools/camera_speed.py --source http://192.168.1.5:8080/video    a phone

Opens the camera exactly as SENSE does, for about 8 seconds, and prints the picture
size, pictures per second and the longest gap. Nothing is shown, saved or sent.
"""
import argparse
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import cv2  # noqa: E402

import latest_frame  # noqa: E402
import platform_audio  # noqa: E402


def measure(camera, seconds, busy_ms=0, clock=time.perf_counter):
    """(pictures, seconds, longest gap in ms) from a LatestFrame."""
    n, longest, start = 0, 0.0, clock()
    last = start
    while clock() - start < seconds:
        ok, _ = camera.read()
        if not ok:
            continue
        now = clock()
        n, longest, last = n + 1, max(longest, now - last), now
        if busy_ms:
            time.sleep(busy_ms / 1000.0)
    return n, clock() - start, longest * 1000


def main():
    platform_audio.ensure_utf8_console()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--source", default="0")
    ap.add_argument("--seconds", type=float, default=8.0)
    a = ap.parse_args()
    source = int(a.source) if a.source.isdigit() else a.source
    t = time.perf_counter()
    camera = latest_frame.open_live(source, cv2)
    ok, frame = camera.wait_first(15.0)
    if not ok:
        print(f"No picture from {a.source!r} after 15 seconds.")
        camera.release()
        return 1
    print(f"First picture after {time.perf_counter() - t:.1f} s, {frame.shape[1]} x {frame.shape[0]}, "
          f"brightness {frame.mean():.0f} of 255")
    n, s, gap = measure(camera, a.seconds)
    print(f"{n / s:.1f} new pictures a second, longest gap {gap:.0f} ms")
    if n / s < 20:
        print("That is slow. More light helps a webcam; for a phone, use 5 GHz Wi-Fi or a USB cable.")
    camera.release()
    return 0


if __name__ == "__main__":
    sys.exit(main())
