"""Finding and reading a QR code in camera frames (real OpenCV, made-up pictures)."""
import unittest

import cv2
import numpy as np

from upi.scanner import QRScanner, hint_for

URI = "upi://pay?pa=sharma@okaxis&pn=Sharma%20Stores&am=250&cu=INR"


def qr_image(text=URI, module=8):
    img = cv2.QRCodeEncoder.create().encode(text)          # 1 px per module, with a quiet zone
    return cv2.resize(img, None, fx=module, fy=module, interpolation=cv2.INTER_NEAREST)


def scene(code, at=(0.5, 0.5), size=(720, 1280), angle=0.0, bg=150):
    h, w = size
    rng = np.random.default_rng(1)
    frame = np.full((h, w, 3), bg, np.uint8)
    frame += rng.integers(0, 20, frame.shape, dtype=np.uint8)            # a little texture
    cv2.rectangle(frame, (50, 50), (300, 200), (40, 90, 160), -1)        # some furniture
    if angle:   # pad first, so the turned code keeps its corners
        code = cv2.copyMakeBorder(code, code.shape[0] // 4, code.shape[0] // 4, code.shape[1] // 4,
                                  code.shape[1] // 4, cv2.BORDER_CONSTANT, value=255)
        m = cv2.getRotationMatrix2D((code.shape[1] / 2, code.shape[0] / 2), angle, 1.0)
        code = cv2.warpAffine(code, m, (code.shape[1], code.shape[0]), borderValue=255)
    ch, cw = code.shape[:2]
    y, x = int(at[1] * h - ch / 2), int(at[0] * w - cw / 2)
    frame[y:y + ch, x:x + cw] = cv2.cvtColor(code, cv2.COLOR_GRAY2BGR)
    return frame


class ScannerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.s = QRScanner()

    def test_reads_a_clear_code(self):
        r = self.s.look(scene(qr_image()))
        self.assertTrue(r.found)
        self.assertEqual(r.text, URI)

    def test_reads_tilted_and_off_centre(self):
        r = self.s.look(scene(qr_image(), at=(0.3, 0.6), angle=20))
        self.assertEqual(r.text, URI)

    def test_reads_a_small_code(self):
        r = self.s.look(scene(qr_image(module=4)))
        self.assertEqual(r.text, URI)

    def test_reads_a_big_frame(self):
        r = self.s.look(scene(qr_image(module=10), size=(1080, 1920)))
        self.assertEqual(r.text, URI)

    def test_reads_a_slightly_blurred_code(self):
        frame = cv2.GaussianBlur(scene(qr_image(module=6)), (0, 0), 1.5)
        self.assertEqual(self.s.look(frame).text, URI)

    def test_reads_in_dim_light(self):
        frame = (scene(qr_image()).astype(np.float32) * 0.35).astype(np.uint8)
        self.assertEqual(self.s.look(frame).text, URI)

    def test_no_code(self):
        r = self.s.look(scene(np.full((200, 200), 255, np.uint8)))
        self.assertFalse(r.found)
        self.assertEqual(r.text, "")

    def test_empty_and_grey_frames(self):
        self.assertFalse(self.s.look(None).found)
        self.assertFalse(self.s.look(np.zeros((0, 0, 3), np.uint8)).found)
        g = cv2.cvtColor(scene(qr_image()), cv2.COLOR_BGR2GRAY)
        self.assertEqual(self.s.look(g).text, URI)


class HintTests(unittest.TestCase):
    def box(self, cx, cy, side):
        return np.array([[cx - side / 2, cy - side / 2], [cx + side / 2, cy - side / 2],
                         [cx + side / 2, cy + side / 2], [cx - side / 2, cy + side / 2]])

    def test_hints(self):
        W, H = 1280, 720
        self.assertIn("left", hint_for(self.box(100, 360, 200), W, H))
        self.assertIn("right", hint_for(self.box(1180, 360, 200), W, H))
        self.assertIn("low", hint_for(self.box(640, 700, 100), W, H))
        self.assertIn("closer", hint_for(self.box(640, 360, 40), W, H))
        self.assertIn("back", hint_for(self.box(640, 360, 1100), W, H))
        self.assertIn("still", hint_for(self.box(640, 360, 300), W, H))


if __name__ == "__main__":
    unittest.main()
