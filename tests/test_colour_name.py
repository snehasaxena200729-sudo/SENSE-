"""colour_name.py: field test 18 Dec ('Orange Chair' for a brown chair, 'Red Bottle'
for an amber jar with a blue cap, yellow pills and a green label)."""
import unittest

import numpy as np

import colour_name as C
from identity import EntityResolver


def solid(bgr, h=100, w=80):
    return np.full((h, w, 3), bgr, np.uint8)


def stripes(*colours, h=100, w=90):
    img = np.zeros((h, w, 3), np.uint8)
    for i, c in enumerate(colours):
        img[:, i * w // len(colours):(i + 1) * w // len(colours)] = c
    return img


SKIN = (150, 170, 215)          # light skin tone, BGR
BROWN_WOOD = (25, 55, 95)
AMBER = (20, 70, 120)


class ColourTests(unittest.TestCase):
    def test_clear_colours(self):
        for name, bgr in {"red": (30, 30, 210), "orange": (20, 120, 230), "yellow": (30, 210, 220),
                          "green": (40, 180, 40), "blue": (200, 60, 20), "purple": (160, 40, 140),
                          "white": (235, 235, 235), "black": (25, 25, 25), "gray": (110, 110, 110)}.items():
            self.assertEqual(C.dominant_colour(solid(bgr)), name, name)

    def test_dark_wood_and_amber_glass_are_brown(self):
        self.assertEqual(C.dominant_colour(solid(BROWN_WOOD)), "brown")
        self.assertEqual(C.dominant_colour(solid(AMBER)), "brown")

    def test_mixed_jar_gets_no_colour_word(self):
        jar = stripes((200, 60, 20), (30, 210, 220), (40, 180, 40), AMBER)
        self.assertEqual(C.dominant_colour(jar), "")

    def test_hand_around_a_thing_does_not_colour_it(self):
        img = solid(SKIN, 120, 120)
        img[30:90, 45:75] = (200, 60, 20)          # a blue thing in the hand
        self.assertEqual(C.dominant_colour(img), "blue")
        self.assertNotIn(C.dominant_colour(solid(SKIN)), ("red", "orange"))

    def test_only_the_middle_of_the_box_counts(self):
        img = solid((30, 30, 210), 100, 100)         # red border (table, wall)
        img[25:75, 25:75] = (200, 60, 20)            # blue object in the middle
        self.assertEqual(C.dominant_colour(img), "blue")

    def test_furniture_gets_no_colour_word(self):
        self.assertEqual(C.dominant_colour(solid(BROWN_WOOD), "chair"), "")
        self.assertEqual(C.dominant_colour(solid(BROWN_WOOD), "cup"), "brown")

    def test_empty(self):
        self.assertEqual(C.dominant_colour(None), "")
        self.assertEqual(C.dominant_colour(np.zeros((0, 0, 3), np.uint8)), "")


class NamingTests(unittest.TestCase):
    SIG = np.ones((16, 20), np.float32)

    def feed(self, r, colours, tid=1, cat="chair", t0=0.0):
        eid = None
        for i, c in enumerate(colours):
            eid = r.resolve(tid, cat, self.SIG, c, (100, 100), t0 + i * 0.1)
        return eid

    def test_no_clear_colour_names_the_category(self):
        r = EntityResolver()
        eid = self.feed(r, [""] * 10, cat="pill bottle")
        self.assertEqual(r.name_of(eid), "pill bottle")
        self.assertEqual(r.display_label(eid, "pill bottle"), "Pill Bottle")

    def test_old_wrong_name_is_replaced_once(self):
        r = EntityResolver({"chair-1": {"category": "chair", "color": "orange", "name": "orange chair",
                                         "sig": self.SIG.copy(), "last_x": 100, "last_y": 100,
                                         "last_seen": 0}})
        eid = self.feed(r, [""] * 29)
        self.assertEqual(r.name_of(eid), "orange chair")       # not before a full window
        self.feed(r, [""], t0=10)
        self.assertEqual(r.name_of(eid), "chair")
        self.assertEqual(r.pop_renamed(), [("orange chair", "chair")])
        self.feed(r, [""] * 40, t0=20)
        self.assertEqual(r.pop_renamed(), [])

    def test_mixed_readings_do_not_rename(self):
        r = EntityResolver()
        eid = self.feed(r, ["white"] * 10, cat="cup")
        self.feed(r, ["white", ""] * 20, cat="cup", t0=5)
        self.assertEqual(r.name_of(eid), "white cup")
        self.assertEqual(r.pop_renamed(), [])


if __name__ == "__main__":
    unittest.main()
