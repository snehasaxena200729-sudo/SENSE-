"""The phone app's Python on a computer:  python -m unittest discover -s android/tests

SENSE's real main program runs against a stand-in phone (stand_in.py)."""
import json
import os
import shutil
import tempfile
import threading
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
            for _ in range(4):                                           # the phone counts the steps
                phone.walked += 1
                s.until(lambda: s.picture(picture), 0.4)
            self.assertTrue(s.until(lambda: s.picture(picture) or phone.texts()[-1].startswith("Turn "), 8), phone.texts())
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

    def test_pay_200(self):
        """A shop's code without an amount: the 200 goes to the UPI app."""
        import phone_sense
        for said in ("pay 200", "Pay 200.", "play 200", "pay to hundred", "pay two hundred", "Sense, pay 200", "pay 200 to the shop", "hey 200",
                     "pay 200 through google pay", "make a payment of 200 rupees", "play two hundred rupees", "pay to 200", "Pay, 200"):
            from upi import amounts
            self.assertEqual(amounts.said_amount(phone_sense.as_sense_knows_it(said)), "200.00", said)
        self.assertEqual(phone_sense.as_sense_knows_it("open google pay"), "pay now")
        for other in ("play some music", "what do you see", "hey", "pay attention", "they are 2 people", "how much is this note",
                      "remind me to pay 200 rupees tomorrow", "मुझे 200 रुपये देने हैं"):
            self.assertEqual(phone_sense.as_sense_knows_it(other), other)
        still, shop, phone = room(), room(), stand_in.Phone()
        code = cv2.imread(os.path.join(stand_in.HERE, "shop_code.png"))
        shop[300:300 + code.shape[0], 180:180 + code.shape[1]] = code
        with tempfile.TemporaryDirectory() as folder, stand_in.Session(phone, folder) as s:
            self.assertIn("200 rupees. Hold the QR code", s.ask("pay 200", still))
            self.assertTrue(s.until(lambda: s.picture(shop) or any("Asha General Store" in t for t in phone.texts()), 15), phone.texts())
            self.assertIn("I've filled in 200 rupees for you", phone.texts()[-1])
            self.assertIn("Double tap to open your UPI app", phone.texts()[-1])
            self.assertIn("am=200", json.loads(s.sense.payment())["uri"])

    def test_things_kept(self):
        """Remember, where is, take me to, do you see - from the user and from the guardian's page."""
        phone = stand_in.Phone()
        phone.heading = 0.0
        with tempfile.TemporaryDirectory() as folder, stand_in.Session(phone, folder) as s:
            still = room()
            said = s.ask("remember i am keeping the keys on the tv cabinet i am keeping the bottle on the couch", still)
            self.assertIn("I will remember that your keys are on the TV cabinet and your bottle is on the couch", said)
            self.assertIn("your keys are on the TV cabinet", s.ask("where is my keys", still))
            self.assertIn("your bottle is on the couch", s.ask("where is the bottle", still))
            self.assertIn("TV cabinet", s.ask("take me to the tv cabinet", still))
            s.ask("stop", still)

            def answer(seconds):
                n = len(phone.said)
                s.until(lambda: s.picture(shaken(still)) or len(phone.said) > n, seconds)
                return " ".join(phone.texts()[n:])
            self.assertIn("I look for your keys", s.ask("do you see the keys", still))
            self.assertIn("I can't see your keys here", answer(45))
            phone.smalls = lambda _p: {"keys": (0.95, 400, 300, 440, 340)}
            self.assertIn("I look for your keys", s.ask("do you see my keys", still))
            self.assertRegex(answer(15), "Yes, I think I see your keys, .*right")
            self.assertTrue(phone.small_done)

            address = s.sense.start_guardian(folder)
            opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor())

            def call(path, body=None, csrf=""):
                r = urllib.request.Request(address + path, None if body is None else json.dumps(body).encode(),
                                           {"Content-Type": "application/json", "X-CSRF-Token": csrf})
                with opener.open(r, timeout=10) as page:
                    return page.read().decode()
            with self.assertRaises(urllib.error.HTTPError):               # not signed in
                call("api/kept")
            csrf = json.loads(call("api/setup", {"username": "guardian", "password": "a long password 42"}))["csrf"]
            self.assertEqual({k["name"] for k in json.loads(call("api/kept"))["kept"]}, {"keys", "bottle"})
            rows = json.loads(call("api/kept", {"name": "The glasses", "where": "Kitchen platform"}, csrf))["kept"]
            self.assertEqual((rows[0]["name"], rows[0]["where"]), ("glasses", "on the kitchen platform"))
            self.assertIn("your glasses are on the kitchen platform", s.ask("where are my glasses", still))
            call(f"api/kept/{rows[0]['id']}/delete", {}, csrf)
            self.assertNotIn("kitchen platform", s.ask("where are my glasses", still))
            self.assertIn("things_seen.js", call("static/js/views/things.js"))
            self.assertIn("Every thing Sense remembers", call("static/js/views/things_seen.js"))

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
                # the app's ears write "bunch" for Vansh: asked first, and another face is never added to Asha
                self.assertIn("Did you say Vansh?", s.ask("this is bunch", other))
                self.assertIn("Vansh, please look at the camera", s.ask("yes", other))
                self.assertTrue(s.until(lambda: s.picture(other) or any("recognise Vansh" in t for t in phone.texts()), 15),
                                phone.texts())
                s.ask("this is asha", other)
                self.assertTrue(s.until(lambda: s.picture(other) or any("does not look like the Asha" in t
                                                                        for t in phone.texts()), 15), phone.texts())
                s.ask("forget vansh", other)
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

    def test_walls_and_boxes_from_the_depth_picture(self):
        """Things SENSE has no name for, and the nearest one first. test_path.py checks the measuring itself."""
        import test_path
        chair = []
        phone = stand_in.Phone(lambda kind, _p: list(chair) if kind == "objects" else [])
        upright = test_path.tilt(0, 0)
        phone.pose = lambda: list(upright.ravel())
        self.at, self.boxes = 0.0, []
        phone.depths = lambda _picture: test_path.depth(self.boxes, self.at, upright) / 0.5 / 0.9
        with tempfile.TemporaryDirectory() as folder, stand_in.Session(phone, folder, lens=1.0) as s:
            def go(boxes, start, seconds, speed=0.8):
                n, begin, self.boxes = len(phone.said), time.time(), boxes
                while time.time() - begin < seconds:
                    self.at = start + speed * (time.time() - begin)
                    phone.walked += max(0, int(self.at / 0.65) - getattr(self, "step", 0))
                    self.step = int(self.at / 0.65)
                    s.picture(shaken(room()))
                    time.sleep(0.05)
                return phone.texts()[n:]
            self.assertEqual([t for t in go([], 0, 3) if t.startswith(("Careful", "Stop"))], [])
            wall = go([(-9, 9, 4, 5, 0, 3)], 0, 4.4)
            self.assertRegex(" ".join(wall), r"Careful, wall \d feet ahead.*Stop\. Wall right in front of you")
            self.assertIn(True, phone.buzzes)
            go([], 0, 3)
            box = go([(-0.15, 0.15, 4, 4.3, 0, 0.25)], 0, 4.4)
            self.assertRegex(" ".join(box), r"Careful, something low on the floor \d+ feet ahead.*Stop\.")
            go([], 0, 3)
            chair.append(("chair", 0.9, 290, 380, 430, 610))           # farther away, behind the box
            both = go([(-0.15, 0.15, 2, 2.3, 0, 0.25), (-0.5, 0.5, 3.2, 3.8, 0, 0.9)], 0, 3, speed=0)
            self.assertRegex(both[0], "something low", both)
            self.assertNotIn("Chair", " ".join(both))
            self.assertIsNone(s.sense.status.get("way_error"))

    def test_leading_and_finding(self):
        """The whole app: test_home.py checks the ways themselves, with many simulated walks."""
        couch = []
        phone = stand_in.Phone(lambda kind, _p: list(couch) if kind == "objects" else [])
        phone.heading = 0.0
        with tempfile.TemporaryDirectory() as folder, stand_in.Session(phone, folder) as s:
            still = room()

            def go(seconds, turn=0.0, steps=0.0, until=None):
                n, begin, first, walked = len(phone.said), time.time(), phone.heading, phone.walked
                while time.time() - begin < seconds:
                    gone = time.time() - begin
                    phone.heading, phone.walked = first + turn * gone, walked + int(steps * gone)
                    s.picture(shaken(still))
                    if until and any(until in t for t in phone.texts()[n:]):
                        break
                    time.sleep(0.05)
                return " ".join(phone.texts()[n:])
            self.assertIn("Find my bottle", s.ask("what can you do", still))
            self.assertIn("I don't know where your comb is", s.ask("find my comb", still))
            self.assertIn("I will remember that your keys are on the table", s.ask("my keys are on the table", still))
            self.assertIn("your keys are on the table", s.ask("where are my keys", still))
            self.assertIn("I don't know yet where we are", s.ask("take me to the couch", still))
            lead = s.ask("I am at the main gate", still)
            self.assertRegex(lead, "at the main gate. I take you to the .*sofa.*, about [0-9]+ steps")
            self.assertIn("Turn halfway to your right", go(9, until="Turn "))
            self.assertIn("Walk straight about", go(4, turn=15, until="Walk straight"))
            self.assertIn("I stopped the way to", s.ask("stop", still))
            self.assertRegex(s.ask("take me to the kitchen", still), "I take you to the kitchen, about [0-9]+ steps")
            s.ask("stop", still)

            self.assertIn("Looking for", s.ask("find the bottle", still))       # one turn without seeing it, and that's it
            self.assertIn("I looked all around and can't see", go(12, turn=60, until="looked all around"))
            self.assertNotIn("bottle", go(4, turn=60))
            s.ask("find the chair", still)
            couch.append(("chair", 0.9, 200, 420, 520, 900))
            go(3)
            couch.clear()                                                         # close, then below the picture
            self.assertRegex(go(6, until="Reach out"), "Reach out slowly")
            self.assertNotIn("Found", go(3))
            self.assertIsNone(s.sense.status.get("home_error"))
        import multilingual_tts
        for words in ("Careful, something low on the floor 7 feet ahead, a little to the left.", "Stop. Wall right in front of you.",
                      "Stop. Something low at your feet.", "Careful, table corner 4 feet ahead.", "Turn halfway to your right.",
                      "I take you to the kitchen, about 12 steps. Walk straight about 4 steps, to the door of the kitchen.",
                      "You have arrived at the kitchen.", "Now I know where we are. You are in the hall, near the sofa."):
            for language in ("hindi", "hinglish"):
                self.assertIsNotNone(multilingual_tts.translate(words, language), words)

    def test_a_wall_ahead_while_the_object_model_is_slow(self):
        """1 metre a second towards a wall. The object model takes 0.25 s a picture, as on a hot phone."""
        def slow(_kind, _picture):
            time.sleep(0.25)
            return []

        import hazards
        noise = np.random.default_rng(5)
        wall = sum(cv2.resize(noise.normal(0, a, (n, n)).astype(np.float32), (900, 900), interpolation=cv2.INTER_CUBIC)
                   for n, a in ((12, 60), (40, 40), (120, 25)))
        wall = np.clip(wall + 127, 0, 255).astype(np.uint8)

        def seen(metres):
            k = 0.75 / metres
            return cv2.warpAffine(wall, np.float32([[k, 0, 80 - 450 * k], [0, k, 60 - 450 * k]]), (160, 120),
                                  borderMode=cv2.BORDER_REFLECT)
        phone, stop = stand_in.Phone(slow), "Stop. Something is right in front of you"
        with tempfile.TemporaryDirectory() as folder, stand_in.Session(phone, folder) as s:
            def go(metres, seconds, speed):
                start = time.time()
                while time.time() - start < seconds:
                    gone = time.time() - start
                    phone.look_ahead(seen(metres - speed * gone), int(time.time() * 1000))
                    s.picture(self.still)
                    if any(t.startswith(stop) for t in phone.texts()):
                        return metres - speed * gone
                    time.sleep(0.05)
                return None
            self.still = room()
            self.assertIsNone(go(3.0, 3, 0.0))                             # standing: no warning
            left = go(3.0, 2.7, 1.0)
            self.assertIsNotNone(left, phone.texts())
            print("warned", round(left, 2), "m before the wall")
            self.assertGreater(left, 0.5)
            self.assertGreater(s.program.looming.looked, 30)
            self.assertIsInstance(s.program.looming, hazards.LoomingDetector)

    def test_many_questions(self):
        """400 made-up questions in a row, in English and Hindi, while pictures keep coming."""
        import phone_cases
        phone, answer = stand_in.Phone(), []
        with tempfile.TemporaryDirectory() as folder, stand_in.Session(phone, folder) as s:
            asking = threading.Thread(target=lambda: answer.append(phone_cases.questions(400)))
            asking.start()
            s.until(lambda: s.picture(room()) or not asking.is_alive(), 600)
            asking.join()
        print(answer[0])
        self.assertRegex(answer[0], r"^questions: 400 cases, \d+ sentences, 0 wrong")

    def test_thousands_of_situations(self):
        import phone_cases
        report = phone_cases.report(2000)
        print(report)
        self.assertRegex(report, r"^2000 cases, \d+ wrong: fine")

    def test_the_same_laptop_is_not_said_again_and_again(self):
        import phone_sense
        phone = stand_in.Phone()
        with tempfile.TemporaryDirectory() as folder, stand_in.Session(phone, folder) as s:
            p = s.program
            phone_sense._approached.clear()
            self.assertTrue(p.notifier.push(p.P1, "approach:laptop", "Careful, a laptop right in front of you"))
            p.notifier.last_spoken_key_at.clear()                          # its own 6 seconds are over
            self.assertFalse(p.notifier.push(p.P1, "approach:laptop", "Careful, a laptop right in front of you"))
            self.assertTrue(p.notifier.push(p.P1, "approach:something", "Careful, something right in front of you"))
            p.notifier.last_spoken_key_at.clear()
            self.assertTrue(p.notifier.push(p.P1, "approach:something", "Careful, something right in front of you"))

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
