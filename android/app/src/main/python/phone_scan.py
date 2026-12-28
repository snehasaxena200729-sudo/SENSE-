""""Do you see my keys?" Looks for small things that SENSE's usual object finder does not know.

A second model (small.onnx, made by tools/export_phone_models.py) knows keys, wallets, glasses, slippers and so on. It
only works while the user asks: they move slowly from side to side for some seconds, and every picture is looked at as a
whole and then its middle, twice as large. One picture alone is not believed.
"""
import threading
import time

import numpy as np

SIZE = 640
THINGS = ("keys", "wallet", "glasses", "slippers", "earphones", "remote", "bottle", "watch", "stick", "umbrella", "pen",
          "medicine", "shoes", "cup", "towel")
ALSO = {"key": "keys", "car keys": "keys", "house keys": "keys", "keychain": "keys", "purse": "wallet", "spectacles": "glasses",
        "specs": "glasses", "sunglasses": "glasses", "slipper": "slippers", "chappal": "slippers", "chappals": "slippers",
        "sandals": "slippers", "flip flops": "slippers", "headphones": "earphones", "earphone": "earphones", "headset": "earphones",
        "tv remote": "remote", "remote control": "remote", "water bottle": "bottle", "wrist watch": "watch", "wristwatch": "watch",
        "cane": "stick", "walking stick": "stick", "white cane": "stick", "medicines": "medicine", "tablets": "medicine",
        "pills": "medicine", "shoe": "shoes", "mug": "cup", "glass": "cup"}
# Above this score a picture counts. Measured on 524 photos of LVIS that training never saw: about one photo in fifteen
# without the thing (most of them crowded with other small things) scores as high, and of those with it, one in three
# (keys, slippers, earphones, pen), one in two (wallet, bottle, shoes, cup, towel) or two in three (the others) does.
# Medicine is the weakest: one in ten.
SURE = {"keys": .85, "wallet": .42, "glasses": .22, "slippers": .93, "earphones": .14, "remote": .25, "bottle": .98, "watch": .12,
        "stick": .86, "umbrella": .15, "pen": .065, "medicine": .42, "shoes": .991, "cup": .5, "towel": .968}
NEEDED = 2                                                   # pictures that must agree
SECONDS = 14.0
FULL_TURN = 330.0


def known_as(name):
    """The model's word for what the user calls it, or None."""
    name = name.strip().lower()
    word = ALSO.get(name, name)
    return word if word in THINGS else None


def parts(frame):
    """The whole picture, and its middle twice as large: [(640 x 640 picture, scale, left, top)]."""
    import cv2
    out = []
    h, w = frame.shape[:2]
    for x1, y1, x2, y2 in ((0, 0, w, h), (w // 5, h // 4, w - w // 5, h - h // 8)):
        piece = frame[y1:y2, x1:x2]
        k = SIZE / max(piece.shape[:2])
        small = cv2.resize(piece, (round(piece.shape[1] * k), round(piece.shape[0] * k)),
                           interpolation=cv2.INTER_AREA if k < 1 else cv2.INTER_LINEAR)
        full = np.full((SIZE, SIZE, 3), 114, np.uint8)
        full[:small.shape[0], :small.shape[1]] = small
        out.append((full, k, x1, y1))
    return out


def best(found, thing, k, left, top):
    """The surest box of this thing: (score, (x1, y1, x2, y2) in the frame). found: (4 + things) x places."""
    scores = found[4 + THINGS.index(thing)]
    i = int(scores.argmax())
    x, y, w, h = found[:4, i] / k
    return float(scores[i]), (left + x - w / 2, top + y - h / 2, left + x + w / 2, top + y + h / 2)


class Scan:
    """One look around for one thing. The model runs on a thread of its own."""

    def __init__(self, bridge, thing, name, now):
        self.bridge, self.thing, self.name = bridge, thing, name
        self.began, self.frame, self.new = now, None, threading.Event()
        self.hits, self.looks, self.over, self.error = [], 0, False, None
        self.low = self.high = None
        self.thread = threading.Thread(target=self._run, name="scan", daemon=True)
        self.thread.start()

    def see(self, frame, turned, when):
        if not self.over:
            self.frame = (frame, turned, when)
            self.new.set()

    def _run(self):
        import cv2
        try:
            while not self.over:
                if not self.new.wait(0.5):
                    continue
                self.new.clear()
                frame, turned, when = self.frame
                top = (0.0, None)
                for picture, k, left, up in parts(frame):
                    if self.over:
                        return
                    raw = np.array(self.bridge.small(cv2.cvtColor(picture, cv2.COLOR_BGR2RGB).tobytes()), np.float32)
                    if raw.size == 0:
                        self.error = "no model"
                        return
                    top = max(top, best(raw.reshape(4 + len(THINGS), -1), self.thing, k, left, up), key=lambda t: t[0])
                self.looks += 1
                if top[0] >= SURE[self.thing]:
                    self.hits.append((when, turned, top[0], top[1], frame.shape))
        except Exception as e:  # noqa: BLE001
            import traceback
            traceback.print_exc()
            self.error = repr(e)
        finally:
            self.bridge.smallDone()

    def poll(self, now, turned, angle_of):
        """None: still looking. Otherwise the last hit, or False: not here. angle_of(box, shape) -> degrees to the right."""
        if turned == turned:
            self.low = turned if self.low is None else min(self.low, turned)
            self.high = turned if self.high is None else max(self.high, turned)
        if len(self.hits) >= NEEDED:
            when, at, _, box, shape = self.hits[-1]
            here = (0.0 if at != at else at) + angle_of(box, shape)
            same = [h for h in self.hits if abs((0.0 if h[1] != h[1] else h[1]) + angle_of(h[3], h[4]) - here) < 12]
            if len(same) >= NEEDED:
                self.over = True
                return self.hits[-1]
        whole = self.low is not None and self.high - self.low >= FULL_TURN
        if self.error or whole or now - self.began > SECONDS and self.looks >= 4 or now - self.began > 3 * SECONDS:
            self.over = True
            return False
        return None

    def end(self):
        self.over = True
        self.new.set()
