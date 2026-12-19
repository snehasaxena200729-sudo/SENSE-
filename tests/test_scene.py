"""interactive/scene.py + vision.py: scene descriptions, relations, hazards first,
the picture model with its fallback and timeout (no camera, no Ollama needed)."""
import os
import sys
import unittest
from unittest import mock

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))

import interactive.config as C  # noqa: E402
from interactive import scene as S  # noqa: E402
from interactive import vision as V  # noqa: E402
from interactive.qa import InteractiveQA  # noqa: E402
from interactive.snapshot import SnapshotBuilder  # noqa: E402
from interactive_fakes import crop_of, make_hooks  # noqa: E402

FW, FH = 1280, 720


def snap_of(things, now=100.0, frame=None):
    """things: (cls, box, dist_m, label=None, person=None)."""
    b = SnapshotBuilder()
    for k, t in enumerate(things):
        cls, box, dist = t[:3]
        label = t[3] if len(t) > 3 and t[3] else cls.title()
        person = t[4] if len(t) > 4 else None
        phrase = f"about {max(1, round(dist * 3.28))} feet away" if dist else "distance unclear"
        b.see(k + 1, cls, label, person, box, crop_of("white"), phrase, dist, FW, FH)
    b.frame_done(now, FW, FH, None, frame)
    return b.current


class Relations(unittest.TestCase):
    def test_on_the_table(self):
        table = (300, 400, 1000, 700)
        self.assertTrue(S.is_on((400, 300, 480, 450), table))         # cup standing on the top
        self.assertFalse(S.is_on((400, 650, 480, 720), table))        # in front of it, on the floor
        self.assertFalse(S.is_on((100, 300, 180, 450), table))        # beside it
        self.assertFalse(S.is_on((310, 410, 990, 690), table))        # as big as the table

    def test_left_right_next_to(self):
        laptop = (500, 300, 700, 450)
        self.assertEqual(S.side_relation((400, 340, 470, 450), laptop), "left of")
        self.assertEqual(S.side_relation((720, 340, 790, 450), laptop), "right of")
        self.assertEqual(S.side_relation((650, 340, 720, 450), laptop), "next to")
        self.assertIsNone(S.side_relation((100, 340, 170, 450), laptop))   # far apart
        self.assertIsNone(S.side_relation((400, 600, 470, 700), laptop))   # different height


class Build(unittest.TestCase):
    def test_groups_counts_and_on(self):
        snap = snap_of([("table", (300, 400, 1000, 700), 2.5), ("cup", (400, 300, 460, 430), 2.6),
                        ("cup", (520, 300, 580, 430), 2.6), ("laptop", (650, 250, 900, 430), 2.6)])
        s = S.build(snap, 100.2)
        self.assertIn("a table in front of you, with two cups and a laptop on it", s)
        self.assertNotIn("Careful", s)

    def test_hazard_first_and_nearest(self):
        snap = snap_of([("bottle", (100, 300, 150, 420), 2.0), ("chair", (560, 300, 720, 700), 1.2),
                        ("person", (600, 100, 700, 700), 1.8)])
        s = S.build(snap, 100.2)
        self.assertTrue(s.startswith("Careful: a chair in front of you"), s)
        self.assertLess(s.index("chair"), s.index("a person"))
        self.assertIn("I can also see", s)

    def test_far_or_side_things_are_not_hazards(self):
        snap = snap_of([("chair", (560, 300, 720, 700), 3.5), ("chair", (0, 300, 120, 700), 1.0)])
        self.assertNotIn("Careful", S.build(snap, 100.2))

    def test_stairs_always_a_hazard(self):
        snap = snap_of([("cup", (400, 300, 460, 430), 1.0)])
        self.assertTrue(S.build(snap, 100.2, stairs=5.0).startswith("Careful: stairs ahead"))

    def test_relation_for_a_loose_thing(self):
        snap = snap_of([("laptop", (500, 300, 700, 450), 1.5), ("bottle", (420, 330, 480, 450), 1.5)])
        self.assertIn("a bottle left of the laptop", S.build(snap, 100.2))

    def test_names_and_personal_items(self):
        snap = snap_of([("person", (100, 100, 300, 700), 2.0, "Sneha", "Sneha"),
                        ("bottle", (900, 300, 950, 420), 1.5, "My Bottle")])
        s = S.build(snap, 100.2)
        self.assertIn("Sneha on your left", s)
        self.assertIn("your bottle", s)

    def test_concise_caps_groups_detailed_does_not(self):
        kinds = ["cup", "bottle", "book", "phone", "remote", "laptop"]
        snap = snap_of([(k, (100 + 180 * i, 100, 150 + 180 * i, 160), 3.0) for i, k in enumerate(kinds)])
        concise = S.build(snap, 100.2, detail="concise")
        detailed = S.build(snap, 100.2, detail="detailed")
        self.assertIn("and 3 more things", concise)
        self.assertNotIn("more thing", detailed)
        self.assertIn("feet away", detailed)

    def test_stale_and_empty(self):
        self.assertIn("haven't had a clear look", S.build(snap_of([]), 105.0))
        self.assertEqual(S.build(snap_of([]), 100.2), "I don't see anything I recognise right now.")

    def test_wants(self):
        self.assertEqual(S.wants("What do you see?"), "concise")
        self.assertEqual(S.wants("describe the room in detail"), "detailed")
        self.assertEqual(S.wants("tell me everything you see, what do you see"), "detailed")
        self.assertIsNone(S.wants("this room is the kitchen", "OVERVIEW"))      # mapping keeps it
        self.assertIsNone(S.wants("where is my phone"))


class QAWiring(unittest.TestCase):
    def setUp(self):
        self.p = mock.patch.object(C, "SCENE_DESCRIBE", True)
        self.p.start()

    def tearDown(self):
        mock.patch.stopall()

    def qa(self, vision=None):
        h = make_hooks()
        clock = [100.0]
        q = InteractiveQA(h, clock=lambda: clock[0], log=lambda *a: None, vision=vision)
        return q, h, clock

    def test_off_by_default_keeps_old_answer(self):
        with mock.patch.object(C, "SCENE_DESCRIBE", False):
            q, h, clock = self.qa()
            self.assertIsNone(q.handle("what do you see", 100.0))

    def test_scene_answer(self):
        q, h, clock = self.qa()
        q.see(1, "cup", "Cup", None, (400, 300, 460, 430), crop_of("white"), "about 4 feet away", 1.2, FW, FH)
        q.frame_done(100.0, FW, FH)
        r = q.handle("what do you see", 100.1)
        self.assertEqual(r.qtype, "SCENE")
        self.assertIn("a cup", h.spoken[-1])

    def test_vision_used_for_detail_and_hazard_first(self):
        vis = FakeVision(reply="A wooden table with a white cup and a laptop.")
        q, h, clock = self.qa(vis)
        frame = np.zeros((720, 1280, 3), np.uint8)
        q.see(1, "chair", "Chair", None, (560, 300, 720, 700), crop_of("white"), "about 4 feet away", 1.2, FW, FH)
        q.frame_done(100.0, FW, FH, None, frame)
        q.handle("describe the room in detail", 100.1)
        self.assertTrue(h.spoken[-1].startswith("Careful: a chair"))       # YOLO hazard at once
        vis.finish()
        q.poll(101.0)
        self.assertEqual(h.spoken[-1], "A wooden table with a white cup and a laptop.")
        self.assertIs(vis.frames[0], frame)

    def test_vision_timeout_falls_back_to_yolo(self):
        vis = FakeVision(reply="never")
        q, h, clock = self.qa(vis)
        q.see(1, "cup", "Cup", None, (400, 300, 460, 430), crop_of("white"), "about 4 feet away", 1.2, FW, FH)
        q.frame_done(100.0, FW, FH, None, np.zeros((720, 1280, 3), np.uint8))
        q.handle("describe the scene in detail", 100.1)
        q.poll(102.0)
        self.assertEqual(h.spoken[-1], "One moment, I'm looking.")
        q.poll(100.1 + C.VISION_TIMEOUT_S + 1)
        self.assertIn("white cup in front of you", h.spoken[-1])      # the detailed YOLO answer
        self.assertTrue(vis.jobs[0].cancelled)

    def test_vision_error_falls_back(self):
        vis = FakeVision(reply=None, error="curl exit 7")
        q, h, clock = self.qa(vis)
        q.see(1, "cup", "Cup", None, (400, 300, 460, 430), crop_of("white"), "about 4 feet away", 1.2, FW, FH)
        q.frame_done(100.0, FW, FH, None, np.zeros((720, 1280, 3), np.uint8))
        q.handle("describe everything", 100.1)
        vis.finish()
        q.poll(100.5)
        self.assertIn("white cup in front of you", h.spoken[-1])

    def test_concise_question_does_not_wait_for_vision(self):
        vis = FakeVision(reply="x")
        q, h, clock = self.qa(vis)
        q.see(1, "cup", "Cup", None, (400, 300, 460, 430), crop_of("white"), "about 4 feet away", 1.2, FW, FH)
        q.frame_done(100.0, FW, FH, None, np.zeros((720, 1280, 3), np.uint8))
        q.handle("what do you see", 100.1)
        self.assertEqual(vis.jobs, [])
        self.assertIn("a cup", h.spoken[-1])


class FakeJob:
    def __init__(self, reply, error):
        self.reply, self.error, self.is_done, self.cancelled = reply, error, False, False

    def done(self):
        return self.is_done

    def result(self, raw=False):
        return self.reply, self.error

    def cancel(self):
        self.cancelled = True


class FakeVision:
    model = "moondream"
    ready = True

    def __init__(self, reply="", error=None):
        self.reply, self.error, self.jobs, self.frames = reply, error, [], []

    def start(self):
        pass

    def tick(self):
        pass

    def close(self):
        pass

    def describe(self, frame):
        self.frames.append(frame)
        j = FakeJob(self.reply, self.error)
        self.jobs.append(j)
        return j

    def finish(self):
        for j in self.jobs:
            j.is_done = True


class VisionText(unittest.TestCase):
    def test_clean(self):
        self.assertEqual(V.clean("The image shows a table with a red cup. The path is safe to walk. "
                                 "A chair is on the left."), "A table with a red cup. A chair is on the left.")
        self.assertEqual(V.clean(""), "")
        long = "There is " + "a very long list of things, " * 20
        self.assertLessEqual(len(V.clean(long).split()), C.VISION_MAX_WORDS)

    def test_encode_small_jpeg(self):
        import base64
        import cv2
        b = V.encode(np.zeros((720, 1280, 3), np.uint8))
        img = cv2.imdecode(np.frombuffer(base64.b64decode(b), np.uint8), 1)
        self.assertEqual(max(img.shape[:2]), C.VISION_IMAGE_PX)

    def test_request_body_and_warm_up_options_match(self):
        sent = []

        class P:
            def __init__(self, cmd, stdin=None, stdout=None, stderr=None):
                sent.append(cmd)
                self.stdin = self

            def write(self, data):
                sent.append(data)

            def close(self):
                pass

        import json
        v = V.OllamaVision(popen=P, log=lambda *a: None)
        v.describe(np.zeros((100, 100, 3), np.uint8))
        body = json.loads(sent[-1])
        self.assertEqual(body["model"], C.VISION_MODEL)
        self.assertEqual(len(body["images"]), 1)
        self.assertEqual(v.warm_body()["options"]["num_ctx"], body["options"]["num_ctx"])


class WarmUp(unittest.TestCase):
    def test_text_model_warm_up_uses_the_same_context_size(self):
        """Ollama reloads a model when num_ctx changes: a warm-up with different
        options is undone by the first question (slow first answer, timeout)."""
        from interactive.local_llm import OllamaLLM
        m = OllamaLLM(popen=None, log=lambda *a: None)
        self.assertEqual(m.warm_body()["options"]["num_ctx"], m.options()["num_ctx"])
        self.assertEqual(m.warm_body()["keep_alive"], C.LLM_KEEP_ALIVE)


if __name__ == "__main__":
    unittest.main()
