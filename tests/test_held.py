"""held.py with the boxes the standard model gave on Sneha's screenshots (20 Dec, 1280x800)."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import held as H  # noqa: E402

W, HGT = 1280, 800
PERSON = (352, 0, 1260, 800)
PHONE_BACK = (45, 133, 335, 682)      # "cell phone" 0.31
PENCIL = (96, 249, 558, 391)          # "toothbrush" 0.48
VICKS = (614, 401, 736, 597)          # "cell phone" 0.51


class HeldTest(unittest.TestCase):
    def test_screenshots_are_held(self):
        for box, name in ((PHONE_BACK, "cell phone"), (PENCIL, "toothbrush"), (VICKS, "cell phone")):
            self.assertTrue(H.is_held(name, box, [PERSON], W, HGT), name)

    def test_names(self):
        self.assertEqual(H.held_name("cell phone", PHONE_BACK), "cell phone")
        self.assertEqual(H.held_name("toothbrush", PENCIL), "pen")
        self.assertEqual(H.held_name("cell phone", VICKS), "bottle")
        self.assertEqual(H.held_name("cup", VICKS), "cup")

    def test_medicine_strip_is_not_a_pen(self):
        """21 Dec, 2560x1600 screenshot: Pantoprazole strip, "toothbrush" 0.23 and "book" 0.20."""
        strip, book = (519, 556, 1413, 790), (529, 473, 1410, 797)
        self.assertTrue(H.is_held("toothbrush", strip, [(55, 264, 2047, 1577)], 2560, 1600))
        self.assertEqual(H.held_name("toothbrush", strip, [book]), "medicine strip")
        self.assertEqual(H.held_name("toothbrush", strip), "pen")
        self.assertEqual(H.held_name("toothbrush", PENCIL, [(900, 100, 1200, 500)]), "pen")   # book elsewhere

    def test_phone_back_passes_the_held_bar(self):
        self.assertGreaterEqual(0.31, H.HELD_MIN_CONF)

    def test_not_held(self):
        self.assertFalse(H.is_held("cell phone", PHONE_BACK, [], W, HGT))           # nobody there
        self.assertFalse(H.is_held("chair", (700, 300, 1000, 700), [PERSON], W, HGT))  # not a hand item
        far = (900, 100, 940, 160)                                                  # small, far away
        self.assertFalse(H.is_held("cell phone", far, [PERSON], W, HGT))
        away = (20, 20, 200, 300)                                                   # nowhere near a person
        self.assertFalse(H.is_held("cell phone", away, [(800, 0, 1200, 800)], W, HGT))

    def test_landscape_phone_stays_a_phone(self):
        self.assertEqual(H.held_name("cell phone", (300, 300, 700, 500)), "cell phone")


if __name__ == "__main__":
    unittest.main()
