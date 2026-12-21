"""upi/scanner.py - find and read a QR code in a camera frame (OpenCV only).

look(frame) returns a Sighting:
    text      what the code holds ("upi://pay?..."), or "" if it couldn't be read
    found     True when a QR code is in the picture (read or not)
    hint      when found but not read: how to move ("move the code a little to
              your left", "bring it closer"), from where it sits and how big it is

It runs only while SENSE is scanning (after "scan the QR code") and at most a
few times a second, so the camera loop keeps its speed.
"""

from dataclasses import dataclass

import cv2
import numpy as np

MAX_SIDE = 1280          # bigger frames are shrunk first (decoding time grows with pixels)
TOO_SMALL = 0.06         # QR side under 6% of the frame width: "bring it closer"
TOO_BIG = 0.75           # over 75%: "move it back a little"
OFF_CENTRE = 0.30        # centre more than 30% of the frame from the middle: say which way


@dataclass
class Sighting:
    text: str = ""
    found: bool = False
    hint: str = ""
    points: object = None


def _detector():
    if hasattr(cv2, "QRCodeDetectorAruco"):     # OpenCV 4.8+: finds small and tilted codes better
        try:
            return cv2.QRCodeDetectorAruco()
        except Exception:  # noqa: BLE001
            pass
    return cv2.QRCodeDetector()


class QRScanner:
    def __init__(self):
        self.det = _detector()
        self.plain = self.det if isinstance(self.det, cv2.QRCodeDetector) else cv2.QRCodeDetector()

    def _decode(self, gray, thorough=False):
        """(text, corner points). The fast detector first (about 10 ms on an empty 720p frame);
        the classic one (about 160 ms there) only on a small crop, or when a code was found."""
        found = None
        dets = (self.det, self.plain) if thorough or self.det is self.plain else (self.det,)
        for det in dets:
            try:
                text, pts, _ = det.detectAndDecode(gray)
            except cv2.error:
                continue
            if text:
                return text, pts
            if found is None and pts is not None and len(pts):
                found = pts
        return "", found

    def look(self, frame):
        if frame is None or getattr(frame, "size", 0) == 0:
            return Sighting()
        gray = frame if frame.ndim == 2 else cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        h, w = gray.shape[:2]
        scale = min(1.0, MAX_SIDE / float(max(h, w)))
        small = cv2.resize(gray, (int(w * scale), int(h * scale)), interpolation=cv2.INTER_AREA) \
            if scale < 1.0 else gray
        text, pts = self._decode(small)
        if text:
            return Sighting(text=text, found=True, points=pts)
        if pts is None:
            return Sighting()
        pts = np.asarray(pts, dtype=np.float32).reshape(-1, 2) / scale
        # Found but not read: try once more on the code alone, enlarged and sharpened.
        x0, y0 = np.clip(pts.min(axis=0) - 20, 0, None).astype(int)
        x1, y1 = pts.max(axis=0).astype(int) + 20
        crop = gray[y0:min(y1, h), x0:min(x1, w)]
        if crop.size and min(crop.shape[:2]) >= 20:
            big = cv2.resize(crop, None, fx=2.0, fy=2.0, interpolation=cv2.INTER_CUBIC)
            big = cv2.GaussianBlur(big, (0, 0), 1.0)
            big = cv2.addWeighted(big, 1.6, cv2.GaussianBlur(big, (0, 0), 3.0), -0.6, 0)
            text2, _ = self._decode(big, thorough=True)
            if not text2:
                text2, _ = self._decode(crop, thorough=True)
            if text2:
                return Sighting(text=text2, found=True, points=pts)
        return Sighting(found=True, hint=hint_for(pts, w, h), points=pts)


def hint_for(pts, w, h):
    """One short instruction from where the code is and how big it looks."""
    pts = np.asarray(pts, dtype=np.float32).reshape(-1, 2)
    side = float(max(np.ptp(pts[:, 0]), np.ptp(pts[:, 1])))
    cx, cy = pts.mean(axis=0)
    dx, dy = (cx - w / 2) / w, (cy - h / 2) / h
    # The camera sees what the user faces: a code on the right of the picture is on their right.
    if abs(dx) > OFF_CENTRE or abs(dy) > OFF_CENTRE:
        if abs(dx) >= abs(dy):
            return "The code is on your " + ("right" if dx > 0 else "left") + \
                ". Turn a little to the " + ("right" if dx > 0 else "left") + "."
        return "The code is " + ("low" if dy > 0 else "high") + ". Tilt the camera a little " + \
            ("down" if dy > 0 else "up") + "."
    if side < TOO_SMALL * w:
        return "I can see a QR code but it's too far. Bring it closer, slowly."
    if side > TOO_BIG * w:
        return "The code is too close. Move it back a little."
    return "I can see a QR code. Hold it still for a moment."
