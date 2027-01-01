"""A phone made of nothing: lets phone_sense.py run SENSE on a computer, without Android.

detections() is given each picture and returns [(name, score, x1, y1, x2, y2)] for it.
"""
import json
import itertools
import os
import shutil
import subprocess
import sys
import threading
import time
import types

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path[:0] = [os.path.join(ROOT, "android", "app", "src", "main", "python"), ROOT]

COCO = ("person bicycle car motorcycle airplane bus train truck boat|traffic light|fire hydrant|stop sign|parking meter|"
        "bench bird cat dog horse sheep cow elephant bear zebra giraffe backpack umbrella handbag tie suitcase frisbee "
        "skis snowboard|sports ball|kite|baseball bat|baseball glove|skateboard surfboard|tennis racket|bottle|wine glass|"
        "cup fork knife spoon bowl banana apple sandwich orange broccoli carrot|hot dog|pizza donut cake chair couch|"
        "potted plant|bed|dining table|toilet tv laptop mouse remote keyboard|cell phone|microwave oven toaster sink "
        "refrigerator book clock vase scissors|teddy bear|hair drier|toothbrush")
SPLIT = {"traffic light", "fire hydrant", "stop sign", "parking meter", "sports ball", "baseball bat", "baseball glove",
         "tennis racket", "wine glass", "hot dog", "potted plant", "dining table", "cell phone", "teddy bear", "hair drier"}
NAMES = {"objects": [n for part in COCO.split("|") for n in ([part] if part in SPLIT else part.split())],
         "scene": ["Door", "Stairs", "Door handle", "Tree"]}


class Phone:
    def __init__(self, detections=lambda kind, picture: [], hindi=True):
        self.detections, self.hindi, self.depths = detections, hindi, None
        self.smalls = lambda picture: {}                          # {thing: (score, x1, y1, x2, y2)} in 640 x 640
        self.heading, self.walked, self.pings = float("nan"), 0, 0
        self.picture, self.new_picture = None, threading.Condition()
        self.near, self.new_small = None, threading.Condition()
        self.pace, self.ends, self.adding = 0.03, {}, False       # ten times faster than speech
        self.said, self.buzzes, self.shown, self._n, self._until = [], [], 0, itertools.count(1), 0.0

    def names(self, kind):
        return "\n".join(NAMES[kind])

    def detect(self, kind, rgba, width, height, score):
        import numpy as np
        picture = np.frombuffer(rgba, np.uint8).reshape(height, width, 4)[:, :, 2::-1]
        k = width / 720                                       # the tests give boxes for a picture 720 wide
        return [v for n, s, *box in self.detections(kind, picture) if s >= score
                for v in (*(b * k for b in box), s, NAMES[kind].index(n))]

    def depth(self, rgb):
        """depths(picture 252 x 336, red green blue) gives metres, or None: this phone has no depth model."""
        import numpy as np
        if self.depths is None:
            return []
        return np.asarray(self.depths(np.frombuffer(rgb, np.uint8).reshape(336, 252, 3)), np.float32).ravel()

    def small(self, rgb):
        import numpy as np
        from phone_scan import THINGS
        out = np.zeros((4 + len(THINGS), 100), np.float32)
        for i, (thing, (score, a, b, c, d)) in enumerate(self.smalls(np.frombuffer(rgb, np.uint8).reshape(640, 640, 3)).items()):
            out[:4, i] = (a + c) / 2, (b + d) / 2, c - a, d - b
            out[4 + THINGS.index(thing), i] = score
        return out.ravel()

    def smallDone(self):
        self.small_done = True

    def ahead(self, after, wait_ms):
        with self.new_small:
            self.new_small.wait_for(lambda: self.near is not None and self.near.at > after, wait_ms / 1000)
            return self.near if self.near is not None and self.near.at > after else None

    def look_ahead(self, gray, at):
        """The small grey middle of a camera picture, taken [at] milliseconds."""
        with self.new_small:
            self.near = types.SimpleNamespace(pixels=gray.astype("int8", casting="unsafe"), at=at)      # Java's bytes
            self.new_small.notify()

    def say(self, text, language, _rate):
        now, number = time.time(), next(self._n)
        if self.said and self.adding:                            # a sentence after the others, as Android's voice does it
            self.said[-1] = (*self.said[-1][:2], self.said[-1][2] + " " + text)
        else:
            self.said.append((now, language, text))
        self.adding = True
        self._until = max(now, self._until) + self.pace * len(text.split())
        self.ends[number] = self._until
        return number

    def talking(self, number):
        return time.time() < self.ends.get(number, 0.0)

    def hush(self):
        self._until, self.adding = 0.0, False
        self.ends.clear()

    def hasHindiVoice(self):
        return self.hindi

    def take(self, wait_ms):
        with self.new_picture:
            self.new_picture.wait_for(lambda: self.picture is not None, wait_ms / 1000)
            picture, self.picture = self.picture, None
            return picture

    def turned(self):
        return self.heading

    def north(self):
        return float("nan")

    def pose(self):
        return []

    def steps(self):
        return self.walked

    def ping(self, sound):
        self.pings += bool(sound)

    def canReadText(self):
        return bool(shutil.which("tesseract"))

    def readText(self, picture, mode):
        return subprocess.run(["tesseract", picture, "-", "-l", "eng", "--psm", str(mode), "hocr"],
                              capture_output=True, check=True, env=dict(os.environ, OMP_THREAD_LIMIT="1")).stdout.decode()

    def stopReading(self):
        pass

    def buzz(self, strong):
        self.buzzes.append(strong)

    def watching(self):
        return True

    def show(self, drawing):
        self.drawing = json.loads(drawing)
        self.shown += 1

    def texts(self):
        return [t for _, _, t in self.said]


class Session:
    """with Session(phone, folder) as s: s.picture(image); s.ask("what do you see")"""

    def __init__(self, phone, folder, lens=0.0):
        import phone_sense
        self.sense, self.phone = phone_sense, phone
        if phone_sense._guardian is not None:                 # the page of the session before, whose folder is gone
            phone_sense._guardian.shutdown()
            phone_sense._guardian.server_close()
            phone_sense._guardian = None
        phone_sense.status.update(ready=False, loops=0, said=[], error=None)
        self.thread = threading.Thread(target=phone_sense.run, args=(phone, folder, lens), daemon=True)

    def __enter__(self):
        import numpy as np
        self.thread.start()
        blank = np.full((960, 720, 3), 127, np.uint8)
        self.until(lambda: self.picture(blank) or self.sense.status["ready"], 60)
        return self

    @property
    def program(self):
        return sys.modules["sense_master"]

    def picture(self, bgr):
        """As the camera gives it: lying on its side, RGBA, with some spare bytes per line."""
        import cv2
        import numpy as np
        side = cv2.cvtColor(cv2.rotate(bgr, cv2.ROTATE_90_COUNTERCLOCKWISE), cv2.COLOR_BGR2RGBA)
        h, w = side.shape[:2]
        rows = np.zeros((h, w * 4 + 64), np.uint8)
        rows[:, :w * 4] = side.reshape(h, -1)
        with self.phone.new_picture:
            self.phone.picture = types.SimpleNamespace(pixels=rows.tobytes(), width=w, height=h, rowStride=w * 4 + 64,
                                                       rotation=90, age=lambda: 0.0)
            self.phone.new_picture.notify()

    def until(self, done, seconds):
        end = time.time() + seconds
        while time.time() < end:
            if done():
                return True
            if self.sense.status["error"]:
                raise AssertionError(self.sense.status["error"])
            time.sleep(0.04)
        return False

    def ask(self, question, picture=None, seconds=8):
        """What SENSE says after the question."""
        self.sense.listening(True)                             # the double tap
        time.sleep(0.3)
        before = len(self.phone.said)
        self.sense.listening(False)
        self.sense.heard(question)
        self.until(lambda: (picture is not None and self.picture(picture)) or len(self.phone.said) > before, seconds)
        time.sleep(0.05)                                       # an answer comes sentence by sentence
        return self.phone.said[before][2] if len(self.phone.said) > before else ""

    def __exit__(self, *_):
        self.sense.stop()
        self.thread.join(20)
        assert not self.thread.is_alive(), "SENSE did not stop"
