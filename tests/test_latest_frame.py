"""latest_frame.py: a phone camera never makes SENSE fall behind."""

import os
import sys
import threading
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import camera_guard  # noqa: E402
import latest_frame  # noqa: E402
from camera_guard import CameraGuard  # noqa: E402
from latest_frame import LatestFrameStream, StreamReport, window_size  # noqa: E402


class Phone:
    """A capture that queues pictures 0, 1, 2... like the network buffer does."""
    def __init__(self, count, every_s=0.0, then_hang=None):
        self.count, self.every_s, self.then_hang = count, every_s, then_hang
        self.sent = 0
        self.released_by = None

    def read(self):
        if self.sent >= self.count:
            if self.then_hang is not None:
                self.then_hang.wait(5)
            return False, None
        time.sleep(self.every_s)
        self.sent += 1
        return True, self.sent - 1

    def release(self):
        self.released_by = threading.current_thread().name


class TestLatestFrame(unittest.TestCase):
    def setUp(self):
        self.hangs = []

    def stream(self, *phones, **kw):
        left = list(phones)
        s = LatestFrameStream(lambda: left.pop(0) if left else Phone(0), **kw)
        self.addCleanup(self.close, s)
        return s

    def hang(self):
        e = threading.Event()
        self.hangs.append(e)
        return e

    def close(self, stream):
        for e in self.hangs:                           # let the reading thread finish
            e.set()
        stream.release()

    def test_picture_time_for_the_obstacle_check(self):
        s = self.stream(Phone(1, then_hang=self.hang()))
        self.assertIsNone(s.frame_time)
        self.assertEqual(s.wait_first(2.0), (True, 0))
        self.assertAlmostEqual(s.frame_time, time.time(), delta=1.0)

    def test_a_phone_address_gets_the_reconnecting_reader(self):
        with mock.patch.object(latest_frame, "open_stream", lambda url: Phone(1, then_hang=self.hang())):
            s = latest_frame.open_live("http://192.168.1.20:8080/video", None)
            self.addCleanup(self.close, s)
            self.assertIsInstance(s, LatestFrameStream)
            self.assertEqual(s.wait_first(2.0), (True, 0))

    def test_slow_reader_gets_the_newest_picture_once(self):
        s = self.stream(Phone(50, then_hang=self.hang()), wait_s=0.05)
        time.sleep(0.2)                                # SENSE is busy with the last picture
        self.assertEqual(s.read(), (True, 49))
        self.assertEqual(s.read(), (False, None))      # never the same picture twice

    def test_waits_for_the_next_picture(self):
        s = self.stream(Phone(3, every_s=0.1, then_hang=self.hang()), wait_s=2.0)
        self.assertEqual([s.read()[1] for _ in range(3)], [0, 1, 2])

    def test_old_picture_is_not_handed_out(self):
        s = self.stream(Phone(1, then_hang=self.hang()), wait_s=0.05, max_age_s=0.1)
        time.sleep(0.3)
        self.assertEqual(s.read(), (False, None))

    def test_reconnects_and_releases_in_its_own_thread(self):
        first = Phone(1)
        s = self.stream(first, Phone(2, every_s=0.05, then_hang=self.hang()),
                        wait_s=2.0, reopen_every_s=0.05)
        self.assertEqual([s.read()[1] for _ in range(3)], [0, 0, 1])
        self.assertEqual(first.released_by, "phone-camera")

    def test_guard_stays_responsive_while_the_phone_is_silent(self):
        hang = self.hang()
        s = self.stream(Phone(1, then_hang=hang), Phone(1, then_hang=self.hang()),
                        wait_s=0.05, reopen_every_s=0.05)
        g = CameraGuard(s, lambda: self.fail("reopened"), live=True, retry_reads=3,
                        self_reconnecting=True)
        time.sleep(0.05)
        self.assertEqual(g.read()[0], "frame")
        notes, slowest = [], 0.0
        for _ in range(8):
            t = time.monotonic()
            state, _, note = g.read()
            slowest = max(slowest, time.monotonic() - t)
            self.assertEqual(state, "waiting")
            notes.append(note)
        self.assertEqual([n for n in notes if n], [camera_guard.LOST])
        self.assertLess(slowest, 0.5)                  # voice commands are answered in between
        hang.set()                                     # the phone comes back
        for _ in range(40):
            state, _, note = g.read()
            if state == "recovered":
                break
        self.assertEqual((state, note), ("recovered", camera_guard.BACK))

    def test_failing_opener_keeps_trying(self):
        calls = []

        def opener():
            calls.append(1)
            if len(calls) < 3:
                raise OSError("no route to phone")
            return Phone(1, then_hang=hang)
        hang = self.hang()
        s = LatestFrameStream(opener, reopen_every_s=0.02)
        self.addCleanup(self.close, s)
        self.assertEqual(s.read(wait_s=2.0), (True, 0))

    def test_window_shows_the_whole_picture(self):
        self.assertEqual(window_size(1280, 720), (1280, 720))
        self.assertEqual(window_size(640, 480), (640, 480))        # never enlarged
        self.assertEqual(window_size(1920, 1080), (1280, 720))
        self.assertEqual(window_size(720, 1280), (405, 720))       # phone held upright

    def test_report_counts_arrived_and_used(self):
        r = StreamReport(every_s=10.0)
        lines = [r.tick(k * 0.2, 5 + k * 6, 1280, 720) for k in range(101)]
        lines = [x for x in lines if x]
        self.assertEqual(len(lines), 2)
        self.assertIn("1280x720: 30 a second arrive, SENSE uses 5 a second", lines[0])


if __name__ == "__main__":
    unittest.main()
