"""Table corners (phone_corners.py), with drawn tables whose place is known exactly.

    python -m unittest discover -s android/tests -p test_corners.py
"""
import unittest

import numpy as np

import stand_in  # noqa: F401  finds the app's Python
import phone_corners

W, H, FOCAL = 720, 960, 700.0


def tilted(down):
    """The rotation matrix of a phone held upright and tilted towards the floor by so many degrees."""
    a = np.radians(down)
    look, up = np.array([0, np.cos(a), -np.sin(a)]), np.array([0, np.sin(a), np.cos(a)])
    return np.stack([[1.0, 0, 0], up, -look], axis=1)


def seen(point, pose):
    x, y, z = pose.T @ (np.asarray(point, float) - [0, 0, phone_corners.CAMERA_M])
    return W / 2 + FOCAL * x / -z, H / 2 - FOCAL * y / -z


def room(pose, corner=None, turned=40, seed=0):
    """(picture, box): a floor, a wall and a 1.2 x 0.7 m table whose nearest corner is at (right, ahead)."""
    import cv2
    noise = np.random.default_rng(seed)
    picture = np.full((H, W, 3), (150, 160, 165), np.uint8)
    picture[int(seen((0, 6, 0), pose)[1]):] = (95, 110, 125)
    box = None
    if corner is not None:
        a = np.radians(turned)
        e1, e2 = np.array([np.cos(a), np.sin(a)]), np.array([-np.sin(a), np.cos(a)])
        flat = [np.array(corner) + d for d in (0 * e1, 1.2 * e1, 1.2 * e1 + 0.7 * e2, 0.7 * e2)]
        top = np.array([seen((*p, 0.75), pose) for p in flat])
        for p in flat:
            cv2.line(picture, *(tuple(int(v) for v in seen((*p, z), pose)) for z in (0.0, 0.72)), (40, 50, 60), 12)
        cv2.fillPoly(picture, [np.int32(top + [0, 14])], (40, 60, 90))
        cv2.fillPoly(picture, [np.int32(top)], (90, 140, 190))
        feet = np.array([seen((*p, 0.0), pose) for p in flat])
        both = np.clip(np.vstack([top, feet]), 0, [W - 1, H - 1])
        box = (*both.min(0), *both.max(0))
    grain = noise.normal(0, 4, picture.shape)
    return np.clip(cv2.GaussianBlur(picture, (3, 3), 0) + grain, 0, 255).astype(np.uint8), box


class Corners(unittest.TestCase):
    def walk(self, corners, places, pose, pause=0.17, name="dining table"):
        said = []
        for i, corner in enumerate(places):
            picture, box = room(pose, corner, seed=i)
            if box:
                corners.saw(name, 0.8, box, i * pause)
            words = corners.look(picture, FOCAL, pose.ravel(), i * pause)
            if words:
                said.append((corner, words))
        return said

    def test_finds_the_corner_and_how_far_it_is(self):
        found = []
        for down in (10, 20, 30):
            pose = tilted(down)
            for ahead in (1.1, 1.5, 2.0):
                for right in (-0.3, 0.0, 0.3):
                    picture, box = room(pose, (right, ahead))
                    if seen((right, ahead, 0.75), pose)[1] > H - 25:
                        continue                                            # below the picture
                    corner = phone_corners.find(picture, box)
                    found.append(corner is not None)
                    if corner is None:                                      # the next picture is a new chance
                        continue
                    np.testing.assert_allclose(phone_corners.place(corner, (W, H), FOCAL, pose), (ahead, right), atol=0.12)
        self.assertGreaterEqual(np.mean(found), 0.9)

    def test_warns_once_on_the_way_and_once_close_by(self):
        said = self.walk(phone_corners.Corners(), [(0.25, d) for d in np.arange(3.0, 0.75, -0.08)], tilted(25))
        self.assertEqual(len(said), 2, said)
        (_, ahead), words = said[0]
        self.assertRegex(words, "^Careful, a table corner on your right, about [45] feet away$")
        self.assertGreater(ahead, 1.25)                                      # two steps before it, not one
        self.assertEqual(said[1][1], "Careful, a table corner on your right, very close")

    def test_says_left(self):
        said = self.walk(phone_corners.Corners(), [(-0.3, 1.4)] * 6, tilted(20))
        self.assertEqual([w for _, w in said], ["Careful, a table corner on your left, about 5 feet away"])

    def test_quiet_when_it_is_no_danger(self):
        for places in ([(0.2, 3.0)] * 8,                                     # far away
                       [None] * 8,                                           # no table
                       [(0.2, 1.4), None, None, None] * 4):                  # one picture now and then
            self.assertEqual(self.walk(phone_corners.Corners(), places, tilted(20), pause=0.3), [])
        self.assertEqual(self.walk(phone_corners.Corners(), [(1.1, 1.4)] * 8, tilted(20)), [])       # beside the way
        self.assertEqual(self.walk(phone_corners.Corners(), [(0.2, 1.4)] * 8, tilted(20), name="chair"), [])

    def test_not_again_and_again_when_standing_there(self):
        self.assertEqual(len(self.walk(phone_corners.Corners(), [(0.2, 1.4)] * 40, tilted(20))), 1)

    def test_table_without_a_visible_corner(self):
        """A round table: its side in the way counts."""
        corners, plain, said = phone_corners.Corners(), np.full((H, W, 3), 120, np.uint8), []
        for i in range(6):
            corners.saw("dining table", 0.8, (560, 500, 719, 958), i * 0.2)
            said.append(corners.look(plain, FOCAL, None, i * 0.2))
        self.assertEqual([w for w in said if w], ["Careful, a table edge on your right, very close"])

    def test_said_by_sense_itself(self):
        import tempfile
        pose, where = tilted(20), {"ahead": 3.0}

        def tables(kind, _picture):
            box = room(pose, (0.25, where["ahead"]))[1]
            return [("dining table", 0.8, *box)] if kind == "objects" else []
        phone = stand_in.Phone(tables)
        phone.pose = lambda: pose.ravel()
        with tempfile.TemporaryDirectory() as folder, stand_in.Session(phone, folder, lens=FOCAL / W) as s:
            s.until(lambda: s.picture(room(pose, (0.25, 3.0))[0]), 1)
            before = len(phone.buzzes)

            def walk():
                where["ahead"] = max(1.3, where["ahead"] - 0.05)
                s.picture(room(pose, (0.25, where["ahead"]))[0])
                return any(t.startswith("Careful, a table corner on your right") for t in phone.texts())
            self.assertTrue(s.until(walk, 15), phone.texts())
            self.assertGreater(len(phone.buzzes), before)

    def test_in_hindi(self):
        import multilingual_tts
        from phone_sense import _hindi_table_words
        _hindi_table_words()
        words = multilingual_tts.translate("Careful, a table corner on your left, about 5 feet away.", "hindi")
        self.assertIn("मेज़ का कोना", words)
        self.assertIn("मेज़ का कोना", multilingual_tts.translate("Careful, a table corner on your left, very close.", "hindi"))


if __name__ == "__main__":
    unittest.main()
