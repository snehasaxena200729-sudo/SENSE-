"""camera_guard.py: a dropped camera does not end SENSE."""

import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import camera_guard  # noqa: E402
from camera_guard import (  # noqa: E402
    CameraGuard,
    configure_capture,
    is_live_source,
    is_network_source,
    stream_drop_count,
)


class Cap:
    def __init__(self, script):
        self.script = list(script)      # True = a frame, False = a failed read, "x" = raises
        self.released = False

    def read(self):
        step = self.script.pop(0) if self.script else False
        if step == "x":
            raise RuntimeError("broken")
        return (True, "frame") if step else (False, None)

    def release(self):
        self.released = True


class TestCameraGuard(unittest.TestCase):
    def test_glitch_is_silent(self):
        g = CameraGuard(Cap([True, False, False, True]), lambda: Cap([]), live=True)
        states = [g.read(t)[0] for t in range(4)]
        self.assertEqual(states, ["frame", "waiting", "waiting", "frame"])

    def test_lost_said_once_reopened_and_back(self):
        opened = []

        def opener():
            c = Cap([True])
            opened.append(c)
            return c
        first = Cap([False] * 50)
        g = CameraGuard(first, opener, live=True, retry_reads=3, reopen_every_s=2.0)
        said, t, state = [], 0.0, None
        for _ in range(40):
            state, frame, note = g.read(t)
            if note:
                said.append(note)
            if state == "recovered":
                break
            t += 0.1
        self.assertEqual(state, "recovered")
        self.assertEqual(said, [camera_guard.LOST, camera_guard.BACK])
        self.assertTrue(first.released)
        self.assertEqual(len(opened), 1)
        self.assertIn("Voice commands still work", camera_guard.LOST)
        self.assertEqual(g.read(t + 0.1)[0], "waiting")       # the new Cap has one frame only

    def test_gives_up_with_a_sentence(self):
        g = CameraGuard(Cap([]), lambda: Cap([]), live=True, retry_reads=2, give_up_s=10)
        t, last = 0.0, None
        while t < 20:
            last = g.read(t)
            if last[0] == "end":
                break
            t += 0.5
        self.assertEqual(last[0], "end")
        self.assertEqual(last[2], camera_guard.GIVE_UP)
        self.assertGreaterEqual(t, 10)

    def test_video_file_ends_at_once(self):
        g = CameraGuard(Cap([True, False]), lambda: Cap([]), live=False)
        self.assertEqual(g.read(0)[0], "frame")
        self.assertEqual(g.read(0.1), ("end", None, None))

    def test_broken_capture_and_broken_opener(self):
        def bad_opener():
            raise OSError("no camera")
        g = CameraGuard(Cap(["x"] * 30), bad_opener, live=True, retry_reads=2, reopen_every_s=0.5)
        for k in range(30):
            state, _, _ = g.read(k * 0.3)
            self.assertEqual(state, "waiting")


class StreamCap:
    """Fake capture tracking set(), grab(), and read() over a buffered frame queue."""
    def __init__(self, frames, set_result=True):
        self.frames = list(frames)
        self.set_result = set_result
        self.set_calls = []
        self.grab_calls = 0
        self.read_calls = 0
        self.released = False

    def set(self, prop, value):
        self.set_calls.append((prop, value))
        return self.set_result

    def grab(self):
        self.grab_calls += 1
        if not self.frames:
            return False
        self.frames.pop(0)
        return True

    def read(self):
        self.read_calls += 1
        if not self.frames:
            return False, None
        val = self.frames.pop(0)
        if val is None:
            return False, None
        return True, val

    def release(self):
        self.released = True


class TestSourceHelpersAndNetworkStream(unittest.TestCase):
    def test_is_live_source(self):
        self.assertTrue(is_live_source(0))
        self.assertTrue(is_live_source(1))
        self.assertFalse(is_live_source(True))
        for url in [
            "http://192.168.1.20:8080/video",
            "https://192.168.1.20:8443/video",
            "rtsp://192.168.1.20:554/stream",
            "rtmp://192.168.1.20/live/cam",
        ]:
            self.assertTrue(is_live_source(url), url)
            self.assertTrue(is_network_source(url), url)
        for mixed in [
            "HTTP://192.168.1.20:8080/video",
            "HtTpS://cam.local/stream",
            "RtSp://192.168.1.20/live",
            "rTmP://192.168.1.20/live",
        ]:
            self.assertTrue(is_live_source(mixed), mixed)
            self.assertTrue(is_network_source(mixed), mixed)
        for non_live in ["clip.mp4", "test_clips/desk.mp4", "C:\\videos\\walk.mp4", "", "   "]:
            self.assertFalse(is_live_source(non_live), non_live)
            self.assertFalse(is_network_source(non_live), non_live)
        self.assertFalse(is_network_source(0))

    def test_network_stream_drops_and_recovers_as_live(self):
        url = "http://192.168.1.20:8080/video"
        reopened = []

        def opener():
            c = StreamCap(["stale1", "stale2", "fresh"], set_result=True)
            reopened.append(c)
            return c

        first = StreamCap([None] * 10)
        g = CameraGuard(first, opener, live=is_live_source(url),
                        retry_reads=2, reopen_every_s=1.0,
                        stream_drop=2, network=is_network_source(url))
        states = []
        for k in range(15):
            state, frame, note = g.read(k * 0.2)
            states.append((state, frame, note))
            if state == "recovered":
                break
        self.assertEqual(states[-1], ("recovered", "fresh", camera_guard.BACK))
        self.assertEqual(len(reopened), 1)
        self.assertTrue(reopened[0].set_calls)
        self.assertEqual(reopened[0].set_calls[0][1], 1)
        self.assertEqual(reopened[0].grab_calls, 2)

    def test_stale_frames_dropped_for_network_only(self):
        cap = StreamCap(["s1", "s2", "f1", "s3", "s4", "f2"])
        configure_capture(cap, network=True, buffer_prop=38)
        self.assertEqual(cap.set_calls, [(38, 1)])
        g = CameraGuard(cap, lambda: cap, live=True, stream_drop=2, network=True)
        self.assertEqual(g.read(0.0), ("frame", "f1", None))
        self.assertEqual(g.read(0.1), ("frame", "f2", None))
        self.assertEqual(cap.grab_calls, 4)
        self.assertEqual(cap.read_calls, 2)

    def test_video_file_and_webcam_never_drop_or_set_buffersize(self):
        # Video file: exact frame-by-frame replay, no grab() or set() calls
        file_cap = StreamCap(["frame0", "frame1", "frame2"])
        self.assertFalse(configure_capture(file_cap, network=is_network_source("clip.mp4"), buffer_prop=38))
        g_file = CameraGuard(file_cap, lambda: file_cap, live=is_live_source("clip.mp4"),
                             stream_drop=2, network=is_network_source("clip.mp4"))
        got = [g_file.read(k * 0.033) for k in range(3)]
        self.assertEqual(got, [("frame", "frame0", None), ("frame", "frame1", None), ("frame", "frame2", None)])
        self.assertEqual(g_file.read(0.1), ("end", None, None))
        self.assertEqual(file_cap.set_calls, [])
        self.assertEqual(file_cap.grab_calls, 0)
        self.assertEqual(file_cap.read_calls, 4)

        # Webcam index: live=True, network=False -> no grab() or set() calls
        cam_cap = StreamCap(["w0", "w1"])
        configure_capture(cam_cap, network=is_network_source(0), buffer_prop=38)
        g_cam = CameraGuard(cam_cap, lambda: cam_cap, live=is_live_source(0),
                            stream_drop=2, network=is_network_source(0))
        self.assertEqual(g_cam.read(0.0), ("frame", "w0", None))
        self.assertEqual(g_cam.read(0.1), ("frame", "w1", None))
        self.assertEqual(cam_cap.set_calls, [])
        self.assertEqual(cam_cap.grab_calls, 0)

    def test_stream_drop_env_var(self):
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("SENSE_STREAM_DROP", None)
            self.assertEqual(stream_drop_count(), 2)
        with mock.patch.dict(os.environ, {"SENSE_STREAM_DROP": "0"}):
            self.assertEqual(stream_drop_count(), 0)
        with mock.patch.dict(os.environ, {"SENSE_STREAM_DROP": "3"}):
            self.assertEqual(stream_drop_count(), 3)
        with mock.patch.dict(os.environ, {"SENSE_STREAM_DROP": "99"}):
            self.assertEqual(stream_drop_count(), 3)
        with mock.patch.dict(os.environ, {"SENSE_STREAM_DROP": "-2"}):
            self.assertEqual(stream_drop_count(), 0)
        with mock.patch.dict(os.environ, {"SENSE_STREAM_DROP": "abc"}):
            self.assertEqual(stream_drop_count(), 2)


if __name__ == "__main__":
    unittest.main()


class RemindersRingWhileCameraIsLost(unittest.TestCase):
    """sense_master.py: the camera-lost path ticks reminders before it `continue`s."""

    def test_waiting_path_ticks_reminders(self):
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        src = open(os.path.join(root, "sense_master.py"), encoding="utf-8").read()
        waiting = src.split('if cam_state == "waiting":', 1)[1].split("continue", 1)[0]
        self.assertIn("routine.tick(", waiting)
        self.assertIn("notifier.safety_clear()", waiting)
        self.assertIn("speak(reminder_now)", waiting)
