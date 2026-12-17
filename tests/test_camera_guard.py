"""camera_guard.py: a dropped camera does not end SENSE."""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import camera_guard  # noqa: E402
from camera_guard import CameraGuard  # noqa: E402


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
