"""Per-track class voting (class_vote.py): one odd YOLO frame never changes the class."""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from class_vote import ClassVote, _selftest  # noqa: E402


class TestClassVote(unittest.TestCase):
    def test_selftest(self):
        self.assertTrue(_selftest())

    def test_phone_remote_flicker_is_held(self):
        v, t = ClassVote(), 0.0
        out = []
        for k in range(60):
            c = "remote" if k % 4 == 2 else "cell phone"
            out.append(v.update(3, c, 0.5 if c == "remote" else 0.6, t))
            t += 0.1
        self.assertEqual(set(out), {"cell phone"})

    def test_person_is_never_voted(self):
        v = ClassVote()
        for k in range(10):
            v.update(4, "chair", 0.9, k * 0.1)
        self.assertEqual(v.update(4, "person", 0.4, 1.1), "person")

    def test_skipped_frames_do_not_vote(self):
        v = ClassVote()
        v.update(5, "cup", 0.8, 0.0)
        for k in range(20):
            self.assertEqual(v.update(5, "bowl", 0.9, 0.1 + k * 0.01, fresh=False), "cup")

    def test_new_track_takes_its_first_class(self):
        self.assertEqual(ClassVote().update(6, "bottle", 0.3, 0.0), "bottle")

    def test_old_tracks_are_forgotten(self):
        v = ClassVote()
        for tid in range(100):
            v.update(tid, "cup", 0.5, 0.0)
        v.update(1000, "cup", 0.5, 100.0)
        self.assertLess(len(v._tracks), 10)


if __name__ == "__main__":
    unittest.main()
