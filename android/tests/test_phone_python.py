"""The phone app's Python on a computer:  python -m unittest discover -s android/tests

SENSE's real main program runs against a stand-in phone (stand_in.py)."""
import json
import os
import shutil
import tempfile
import time
import unittest
import urllib.request

import stand_in

import cv2
import numpy as np

import phone_tracker

W, H = 720, 960


def room(seed=3):
    """A picture with enough detail for the movement tracking."""
    small = np.random.default_rng(seed).integers(40, 215, (H // 24, W // 24, 3), np.uint8)
    return cv2.resize(small, (W, H), interpolation=cv2.INTER_CUBIC)


def lines(words):
    import itertools
    return [list(g) for _, g in itertools.groupby(words, key=lambda w: (w.block, w.par, w.line))]


class TrackerTests(unittest.TestCase):
    def test_cheapest_pairs(self):
        import itertools
        rng = np.random.default_rng(1)
        for _ in range(200):
            cost = rng.random(rng.integers(1, 6, 2))
            wide = cost if cost.shape[0] <= cost.shape[1] else cost.T
            best = min(sum(wide[i, j] for i, j in enumerate(p))
                       for p in itertools.permutations(range(wide.shape[1]), wide.shape[0]))
            self.assertAlmostEqual(sum(cost[r, c] for r, c in phone_tracker.assign(cost)), best)

    def test_number_stays_while_moving_and_hidden(self):
        t, seen = phone_tracker.Tracker(), []
        for i in range(60):
            box = [100 + 3 * i, 100, 160 + 3 * i, 260, 0.8, 0]
            seen += [row[4] for row in t.update([] if 20 <= i < 30 else [box])]
        self.assertEqual(set(seen), {1})

    def test_same_as_ultralytics(self):
        try:
            from ultralytics.engine.results import Boxes
            from ultralytics.trackers.byte_tracker import BYTETracker
            from ultralytics.utils import YAML, IterableSimpleNamespace
            from ultralytics.utils.checks import check_yaml
        except ImportError:
            self.skipTest("Ultralytics is not installed")
        for seed in range(8):
            rng = np.random.default_rng(seed)
            theirs = BYTETracker(IterableSimpleNamespace(**YAML.load(check_yaml("bytetrack.yaml"))))
            ours = phone_tracker.Tracker()
            n = int(rng.integers(1, 12))
            middle, size, speed = rng.uniform(50, 600, (n, 2)), rng.uniform(20, 200, (n, 2)), rng.normal(0, 6, (n, 2))
            for _ in range(100):
                middle = middle + speed + rng.normal(0, 1.5, (n, 2))
                score = np.clip(rng.normal(.5, .25, n), .1001, .99)
                boxes = np.c_[middle - size / 2, middle + size / 2, score, np.arange(n) % 5].astype(np.float32)
                boxes = boxes[rng.random(n) > .12]
                a = np.asarray(theirs.update(Boxes(boxes, (640, 640)).numpy())).reshape(-1, 8)[:, :7]
                b = np.asarray(ours.update(boxes)).reshape(-1, 7)
                self.assertEqual(a.shape, b.shape)
                np.testing.assert_allclose(a[np.argsort(a[:, 4])], b[np.argsort(b[:, 4])], atol=.05)


def shaken(picture):
    """The next picture of somebody who walks: everything shifts a little."""
    shaken.n = getattr(shaken, "n", 0) + 1
    return np.roll(picture, (14 * (-1) ** shaken.n, 10 * (-1) ** (shaken.n // 2)), (0, 1))


class SenseOnThePhone(unittest.TestCase):
    """One run of SENSE, in the order a user might live it."""

    def test_a_walk(self):
        size = {"h": 225.0}                    # height of the chair in the picture

        def detections(kind, _picture):
            if kind != "objects" or not size["h"]:
                return []
            h = size["h"]
            return [("chair", 0.9, W / 2 - h * .3, 495 - h / 2, W / 2 + h * .3, 495 + h / 2)]

        phone, picture = stand_in.Phone(detections), room()
        with tempfile.TemporaryDirectory() as folder, stand_in.Session(phone, folder, lens=1.1) as s:
            self.assertIn("Online", phone.texts()[0])
            s.until(lambda: s.picture(picture), 3)                       # standing still, a chair far away
            self.assertEqual([t for t in phone.texts() if "Careful" in t or "Stop" in t], [])
            answer = s.ask("what do you see", picture)
            self.assertIn("chair", answer.lower())
            self.assertIn("in front of you", answer)

            def walk():                                                  # towards it
                size["h"] = min(size["h"] * 1.012, 690)
                s.picture(picture)
                return any(t.startswith("Careful, a chair") for t in phone.texts())
            self.assertTrue(s.until(walk, 15), phone.texts())
            self.assertTrue(phone.buzzes)
            self.assertGreater(phone.shown, 3)
            self.assertIn("SENSE BRAIN ACTIVE", str(phone.drawing["marks"]))

            size["h"] = 225.0
            s.sense.next_language()
            s.until(lambda: s.picture(picture) or s.sense.language() == "hindi", 5)
            answer = s.ask("क्या दिख रहा है", picture)
            self.assertIn("कुर्सी", answer)
            self.assertEqual(phone.said[-1][1], "hi")
            s.sense.next_language()
            s.until(lambda: s.picture(picture) or s.sense.language() == "english", 5)

            before, phone.heading = phone.heading, 0.0
            s.until(lambda: s.picture(picture), 0.3)
            start = s.program.cumulative_camera_heading
            phone.heading = 90.0                                         # turned right on the spot
            s.until(lambda: s.picture(picture), 0.5)
            self.assertAlmostEqual(s.program.cumulative_camera_heading - start, 90, delta=1)
            phone.heading = before

            answer = s.ask("take me to the kitchen from the main gate", picture)
            self.assertIn("main gate", answer.lower())
            self.assertIn("alk", s.ask("ready", picture))
            s.until(lambda: s.picture(picture), 0.7)                     # still standing
            phone.walked += 30                                           # the phone counts the steps
            self.assertTrue(s.until(lambda: s.picture(picture) or "Now turn " in phone.texts()[-1], 8), phone.texts())
            s.ask("stop", picture)
            answer = s.ask("help me", picture)
            self.assertIn("no guardian contact", answer)

            address = s.sense.start_guardian(folder)
            with urllib.request.urlopen(address, timeout=10) as page:
                self.assertIn(b"<html", page.read().lower())
        self.assertTrue(all("space" not in t.lower().split() for t in phone.texts()), phone.texts())

    @unittest.skipUnless(shutil.which("tesseract"), "tesseract is not installed")
    def test_reading_and_paying(self):
        from ocr.tests.helpers import scene
        phone = stand_in.Phone()
        with tempfile.TemporaryDirectory() as folder, stand_in.Session(phone, folder) as s:
            label = scene(["MEDICINE", "500 MG TABLETS"], w=W, h=H)
            s.ask("read this", label)
            self.assertTrue(s.until(lambda: s.picture(label) or any("500 MG" in t for t in phone.texts()), 15),
                            phone.texts())

            code = cv2.imread(os.path.join(stand_in.HERE, "payment_code.png"))
            code = cv2.resize(code, None, fx=8, fy=8, interpolation=cv2.INTER_NEAREST)
            shop = room()
            shop[300:300 + code.shape[0], 200:200 + code.shape[1]] = code
            s.ask("scan the qr code", label)
            self.assertTrue(s.until(lambda: s.picture(shop) or any("Sharma Stores" in t for t in phone.texts()), 15),
                            phone.texts())
            self.assertIn("Double tap to open your UPI app", phone.texts()[-1])
            waiting = json.loads(s.sense.payment())
            self.assertIn("pa=sharma%40okaxis", waiting["uri"].replace("@", "%40"))
            s.sense.payment_opened(waiting["id"])
            self.assertEqual(s.sense.payment(), "")
            self.assertTrue(s.until(lambda: s.picture(shop) or any("is opening" in t for t in phone.texts()), 8))
            s.sense.payment_message("Sent Rs.250.00 From HDFC Bank A/C *1234 To SHARMA STORES")
            self.assertTrue(s.until(lambda: s.picture(shop) or any("250 rupees paid" in t for t in phone.texts()), 8),
                            phone.texts())

    @unittest.skipUnless(shutil.which("tesseract"), "tesseract is not installed")
    def test_words_from_tesseracts_page(self):
        """hocr_to_tsv gives the table Tesseract itself writes."""
        import subprocess

        import phone_sense
        from ocr.ocr_engine import parse_tsv
        from ocr.tests.helpers import scene
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "a.png")
            cv2.imwrite(path, scene(["MEDICINE", "500 MG TABLETS", "Keep < 25 C & dry"]))
            for mode in (3, 11):
                table, page = (subprocess.run(["tesseract", path, "-", "--psm", str(mode), kind], capture_output=True,
                                              check=True).stdout.decode() for kind in ("tsv", "hocr"))
                want = [w._replace(conf=int(w.conf)) for w in parse_tsv(table)]
                got = [w._replace(conf=int(w.conf)) for w in parse_tsv(phone_sense.hocr_to_tsv(page))]
                self.assertTrue(want)
                self.assertEqual([(w.text, w.left, w.top, w.width, w.height, w.conf) for w in got],
                                 [(w.text, w.left, w.top, w.width, w.height, w.conf) for w in want])
                self.assertEqual([[w.text for w in g] for g in lines(got)], [[w.text for w in g] for g in lines(want)])

    @unittest.skipUnless(os.environ.get("SENSE_PHONE_MODELS") and os.environ.get("SENSE_FACE_PHOTOS"),
                         "needs the face models and Ultralytics' sample photos, see .github/workflows/android.yml")
    def test_people_by_name(self):
        """'This is Asha', then someone else, then Asha again, also after a restart."""
        asha, other = (self.portrait(name) for name in ("zidane.jpg", "bus.jpg"))
        there = {"now": True}
        phone = stand_in.Phone(lambda kind, _p: [("person", 0.9, 60, 90, 660, 959)]
                               if kind == "objects" and there["now"] else [])

        def leave(s):
            there["now"] = False
            blank = room()
            s.until(lambda: s.picture(blank), 4)
            there["now"] = True

        with tempfile.TemporaryDirectory() as folder:
            os.symlink(os.environ["SENSE_PHONE_MODELS"], os.path.join(folder, "models"))
            with stand_in.Session(phone, folder) as s:
                self.assertNotIn("Face recognition is off", phone.texts()[0])
                s.ask("this is asha", asha)                    # said before SENSE has seen her
                self.assertNotIn("I don't see anyone", phone.texts()[-1])
                self.assertTrue(s.until(lambda: s.picture(asha) or "Asha is here, in front of you." in phone.texts(), 15),
                                phone.texts())
                self.assertIn("Asha", s.ask("what do you see", asha))
                leave(s)
                s.until(lambda: s.picture(other), 3)
                self.assertNotIn("Asha", s.ask("what do you see", other))
            with stand_in.Session(phone, folder) as s:
                self.assertIn("1 people", [t for t in phone.texts() if "Online" in t][-1])
                start, before = time.time(), len(phone.said)
                # she comes into view while the user walks: her name comes by itself, and nothing else before it
                self.assertTrue(s.until(lambda: s.picture(shaken(asha)) or len(phone.said) > before, 6), phone.texts())
                self.assertEqual(phone.texts()[before], "Asha is here, in front of you.")
                print("said after", round(phone.said[before][0] - start, 2), "s")
                self.assertLess(phone.said[before][0] - start, 2.5)
                s.until(lambda: s.picture(asha), 4)
                self.assertEqual(sum("Asha is here" in t for t in phone.texts()[before:]), 1)      # once is enough
                self.assertIn("Asha", s.ask("what do you see", asha))

    def test_strangers_and_things_in_the_way(self):
        there = []
        phone = stand_in.Phone(lambda kind, _p: list(there) if kind == "objects" else [])
        with tempfile.TemporaryDirectory() as folder, stand_in.Session(phone, folder, lens=1.1) as s:
            s.until(lambda: s.picture(room()), 1)
            quiet = len(phone.said)

            def next_words(seconds):
                n = len(phone.said)
                s.until(lambda: s.picture(shaken(room())) or len(phone.said) > n, seconds)
                return phone.texts()[n:]
            there.append(("chair", 0.9, 290, 380, 430, 610))
            self.assertRegex(" ".join(next_words(3)), r"^Chair in front of you, about \d+ feet away\.$")
            self.assertIn("Chair", str(phone.drawing["marks"]))
            self.assertEqual(next_words(3), [])                                    # said once
            there.append(("person", 0.9, 30, 200, 250, 900))
            self.assertRegex(" ".join(next_words(3)), r"^Person on your left")
            there[:] = [("couch", 0.9, 90, 480, 630, 780), ("person", 0.9, 30, 200, 250, 900), ("person", 0.9, 480, 210, 700, 900)]
            both = next_words(4) + next_words(4)
            self.assertRegex(both[0], "^Couch in front of you")                    # what is in the way goes first
            self.assertRegex(both[1], "^Person on your right")
            self.assertGreater(quiet, 0)
        import multilingual_tts
        self.assertEqual(multilingual_tts.translate("Asha is here, on your left.", "hindi"), "आपकी बाईं ओर Asha है।")
        self.assertIsNotNone(multilingual_tts.translate("Unknown person on your left, about 6 feet away.", "hindi"))
        self.assertEqual(multilingual_tts.translate("Chair in front of you, about 7 feet away.", "hindi"),
                         "आपके सामने कुर्सी है, लगभग 7 फ़ुट दूर।")

    @staticmethod
    def portrait(name):
        """The biggest face of one of Ultralytics' sample photos, as someone standing close by."""
        import phone_faces
        photo = cv2.imread(os.path.join(os.environ["SENSE_FACE_PHOTOS"], name))
        model = os.path.join(os.environ["SENSE_PHONE_MODELS"], "face_detection_yunet_2023mar.onnx")
        _, faces = phone_faces.FaceDetectorYN.create(model, "", None, 0.8, 0.3, 5).detect(photo)
        x, y, w, _h = max(faces, key=lambda f: f[2] * f[3])[:4]
        side = w * 2.6
        points = np.float32([[x + w / 2 - side / 2, y - w * 0.8], [x + w / 2 + side / 2, y - w * 0.8],
                             [x + w / 2 - side / 2, y - w * 0.8 + side * H / W]])
        fit = cv2.getAffineTransform(points, np.float32([[0, 0], [W, 0], [0, H]]))
        return cv2.warpAffine(photo, fit, (W, H), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)


if __name__ == "__main__":
    unittest.main()
