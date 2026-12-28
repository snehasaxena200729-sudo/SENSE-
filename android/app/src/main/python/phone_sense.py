"""Runs SENSE's own main program (sense_master.py, unchanged) inside the Android app.

sense_master.py expects a computer. This file gives it phone parts with the same shape:

    computer                      phone
    webcam (latest_frame.py)      bridge.take(), the newest picture of the phone's camera
    Ultralytics YOLO, ByteTrack   bridge.detect() (ONNX Runtime) and phone_tracker.py
    the `say` program             bridge.say(), Android's own voices
    microphone and Whisper        the app's own speech recognition (Speech.kt), through heard()
    window and keys               bridge.show() and stop()
    the `tesseract` program       bridge.readText(), the same Tesseract built for Android
    the linked phone for UPI      this phone: payment(), payment_opened()
    turning seen by the camera    bridge.turned(), the phone's gyroscope
    steps the user counts         bridge.steps(), the phone's step counter
    earphones for the pings       bridge.ping()

Only on the phone: warnings about table corners (phone_corners.py), which need to know how the phone is tilted, and
people and things in the way said at once, also while walking (phone_announce.py).
whatever stands in the way, also walls and things without a name: phone_path.py, on a thread of its own.

`bridge` is PhoneBridge.kt in the app, and a stand-in in the tests. Everything SENSE decides, says
and remembers is therefore the same code as on the computer.
"""
import json
import os
import re
import sys
import threading
import time
import traceback
import types

import numpy as np

import phone_announce
import phone_corners
import phone_talk
import phone_help
import phone_find
import phone_guardian
import phone_hindi
import phone_home
import phone_mine
import phone_path
import phone_scan

VERSION = "8.4.0"                    # the Ultralytics interface this looks like
MODELS = {"yolov8s": "objects", "yolov8n-oiv7": "scene"}
MODEL_W, MODEL_H = 480, 640          # the picture size of the object models (Finder.kt)
REPEAT_S = 20.0                      # "Careful, a laptop right in front of you" is not said again before this
MODE = re.compile(r"^(इंग्लिश|हिंदी|हिन्दी|हिंग्लिश) (?:मोर|मोर्ड|मोट)$")          # "mode" as the app's ears write it
SAME_QUESTION = (
    (re.compile(r"^\W*(?:please |sense |can you |tell me )*what (?:all )?(?:can you see|are you seeing|is there|is ahead|"
                r"is (?:ahead|in front) of (?:me|us)|is around(?: me)?)(?: now| right now| please)?\W*$", re.I), "what do you see"),
    (re.compile(r"^\W*(?:(?:mere|mujhe) )?(?:aage|saamne|samne) kya(?: kya)? hai\W*$|"
                r"^\W*(?:मेरे )?(?:आगे|सामने) क्या(?: क्या)? है\W*$", re.I), "what do you see"),
)
LAPTOP_WORDS = (("press space", "double tap"), ("Press space", "Double tap"), ("स्पेस दबाइए", "दो बार टैप कीजिए"),
                ("on this computer", "on this phone"),
                ("I've sent it to your phone. On the SENSE page, double-tap Pay to open your UPI app.",
                 "Double tap to open your UPI app, or press and hold to cancel."),
                ("I haven't sent it to your phone.", "I won't open your UPI app."),
                ("Okay, I've taken the payment off your phone.", "Okay, I've cancelled the payment."),
                ("Your UPI app is opening on your phone.", "Your UPI app is opening."))
MIC_HELP = ("I still can't use the microphone. Please allow it in the phone's Settings, Apps, SENSE, "
            "Permissions. Obstacle warnings still work.")
NO_READING = "Reading text is not working on this phone."
NO_HINDI = ("Hindi mode on. I will understand Hindi, but this phone has no Hindi voice, so I will answer in "
            "English. You can add one in Settings, Text to speech.")
RESTARTED = "Sense had a problem and is starting again. Please stop walking for a moment."

bridge = None
_corners = phone_corners.Corners()
_talk = phone_talk.Talk(lambda: bridge)
_help = phone_help.Help()
_way = None                          # WayAhead, further down
_stop = threading.Event()
_running = threading.Lock()
status = {"loops": 0, "last_loop": 0.0, "said": [], "error": None, "ready": False}


# ---------------------------------------------------------------- called by the app
def _upright(p):
    """One camera picture, RGBA bytes lying on their side, as SENSE wants it. OpenCV works on SENSE's own thread."""
    import cv2
    width, height, row_stride = p.width, p.height, p.rowStride
    pixels = np.asarray(p.pixels).view(np.uint8) if not isinstance(p.pixels, bytes) else np.frombuffer(p.pixels, np.uint8)
    rgba = pixels[: row_stride * height].reshape(height, row_stride)[:, : width * 4]
    picture = cv2.cvtColor(np.ascontiguousarray(rgba).reshape(height, width, 4), cv2.COLOR_RGBA2BGR)
    turn = {90: cv2.ROTATE_90_CLOCKWISE, 180: cv2.ROTATE_180, 270: cv2.ROTATE_90_COUNTERCLOCKWISE}.get(p.rotation)
    return picture if turn is None else cv2.rotate(picture, turn)


def _program():
    return sys.modules.get("sense_master") if status["ready"] else None


def listening(on):
    """The microphone is open: SENSE holds back everything except safety warnings."""
    p = _program()
    if p is not None:
        p.is_listening = bool(on)


_PAY = tuple((re.compile(find), put) for find, put in (
    (r"^(?:(?:hey |okay |ok )?sense |please |now )+", ""),
    (r"^(?:open|start)(?: my| the| a)? (?:upi|payments?|gpay|google pay|phonepe|phone pay|paytm|bhim)(?: app| application)?$", "pay now"),
    (r"^(?:do|make|send)(?: a| the| my)? payment (?:of |for )?(?=\S)", "pay "),
    (r"^(?:play|bay|pe|pays|paid|they|hey|day|pay to|pay for|pay off|pay me) (?=(?:rs |rupees )?\d+(?: rupees)?$)", "pay "),
    (r"^(?:play|bay|pe|pays|hey|they) (?=.+ rupees$|(?:to|too|two) (?:hundred|thousand)\b)", "pay "),
    (r"^pay (?:to|too) (?=hundred|thousand)", "pay two "),
    (r"^pay for (?=hundred|thousand)", "pay four "),
    (r"^(pay .*?)(?: (?:to (?:the |this )?(?:shop|shopkeeper|store|person|man|lady|guy)|(?:through|with|using|by|via|on|from) (?:my |the )?"
     r"(?:upi|gpay|google pay|phonepe|phone pay|paytm|bhim)(?: app)?|here|now|please))+$", r"\1")))


def _as_payment(text):
    """"Pay 200" the way it is often heard: "play 200", "pay to hundred". The amount is said back before the app opens."""
    t = re.sub(r"\s+", " ", re.sub(r"(?<!\d)[,.]|[,.](?!\d)|[?!]", " ", text.lower())).strip()
    for find, put in _PAY:
        t = find.sub(put, t)
    from upi import amounts
    return t if t == "pay now" or t.startswith("pay ") and amounts.said_amount(t) not in (None, amounts.UNCLEAR) else text


def as_sense_knows_it(text):
    """The same question in words that SENSE's own program understands."""
    text = re.sub(r"\b(where|who|what)'s\b", r"\1 is", MODE.sub(r"\1 मोड", text), flags=re.I)
    return _as_payment(next((known for heard_as, known in SAME_QUESTION if heard_as.match(text)), text))


def heard(text):
    """What the user said. Answered by SENSE's main loop, as on the computer."""
    p = _program()
    if p is not None:
        _talk.asked()
        status["heard"] = text.strip()
        words = _help.heard(text)
        if words is phone_help.ASK:
            p.voice_queue.put(("error", phone_help.QUESTION_HI if language() == "hindi" else phone_help.QUESTION))
        else:
            p.voice_queue.put(("text", as_sense_knows_it(words)))
    return p is not None


def tell(text):
    """Something the app itself wants to say, in SENSE's voice and language."""
    p = _program()
    if p is not None:
        p.voice_queue.put(("error", text))
    return p is not None


def language():
    import language_config
    import memory_db
    return language_config.current(memory_db.get_setting)


def next_language():
    """English and Hindi take turns; Hinglish is chosen by voice."""
    return heard("english mode" if language() != "english" else "hindi mode")


def stop():
    _stop.set()


def state():
    """For the screen and the tests."""
    return json.dumps(dict(status, said=status["said"][-20:], age=time.time() - status["last_loop"]))


def run(phone, folder, focal_ratio=0.0):
    """Runs SENSE until stop(). Returns when it has saved its memory. One at a time."""
    global bridge
    with _running:
        bridge = phone
        _talk.reset()
        _stop.clear()
        prepare(folder, focal_ratio)
        while not _stop.is_set():
            status.update(ready=False, error=None)
            sys.modules.pop("sense_master", None)
            try:
                import sense_master  # noqa: F401  its main loop runs during the import
            except (Exception, SystemExit) as e:  # noqa: BLE001  warnings must come back by themselves
                status["error"] = repr(e)
                traceback.print_exc()
            status["ready"] = False
            _way.end()
            if _wait_key.at_home is not None:
                _wait_key.at_home._stop_looking()
            if not _stop.is_set():
                bridge.say(RESTARTED, "en", 1.0)
                _stop.wait(3.0)


# ---------------------------------------------------------------- phone parts
class PhoneCamera:
    """latest_frame.LatestFrame for the phone's camera: always the newest picture, never the same one twice."""

    def __init__(self):
        self.frame_time = None
        self.received = 0

    def read(self, wait_s=0.5):
        end = time.time() + wait_s
        while not _stop.is_set():
            picture = bridge.take(max(1, min(200, int((end - time.time()) * 1000))))
            if picture is not None:
                self.received += 1
                self.frame_time = time.time() - picture.age()
                upright = _upright(picture)
                _way.see(upright, self.frame_time)
                return True, upright
            if time.time() >= end:
                break
        return False, None

    def wait_first(self, seconds):
        return self.read(seconds)

    def set(self, _prop, _value):
        return False

    def release(self):
        pass


class Numbers(np.ndarray):
    """A NumPy array that also answers to the few PyTorch calls SENSE makes."""

    def cpu(self):
        return self

    def numpy(self):
        return np.asarray(self)


def _numbers(a, *shape):
    return np.asarray(a, np.float32).reshape(*shape).view(Numbers)


class Boxes:
    def __init__(self, rows, ids=None):
        rows = np.asarray(rows, np.float32).reshape(-1, 6)
        self.xyxy, self.conf, self.cls = _numbers(rows[:, :4], -1, 4), _numbers(rows[:, 4], -1), _numbers(rows[:, 5], -1)
        self.id = None if ids is None else _numbers(ids, -1)
        self._rows, self._ids = rows, ids

    def __len__(self):
        return len(self._rows)

    def __iter__(self):
        for i, row in enumerate(self._rows):
            yield Boxes(row, None if self._ids is None else self._ids[i:i + 1])


# In 645 photos of real rooms the object model saw cats and dogs in blankets, chairs and cushions, some with a score
# of 0.8. A cat is never said. The others are rare at home and must be seen very clearly.
SURE = {"cat": 9.0, "dog": 0.85, "suitcase": 0.7, "bench": 0.7, "bicycle": 0.6, "backpack": 0.6, "handbag": 0.6,
        **{name: 9.0 for name in ("bird", "horse", "sheep", "elephant", "bear", "zebra", "giraffe", "airplane",
                                  "train", "boat", "surfboard", "snowboard", "skis")}}


class PhoneYOLO:
    """The part of ultralytics.YOLO that SENSE uses."""

    def __init__(self, weights, task=None):  # noqa: ARG002
        name = os.path.splitext(os.path.basename(str(weights)))[0]
        if name not in MODELS:
            raise FileNotFoundError(f"{name} is not in the app")
        self.kind, self.ckpt_path, self.predictor = MODELS[name], str(weights), None
        self.names = dict(enumerate(str(bridge.names(self.kind)).split("\n")))
        self._callbacks, self._tracker = [], None

    def add_callback(self, event, fn):
        if event == "on_predict_postprocess_end":
            self._callbacks.append(fn)

    def _find(self, frame, conf, classes):
        import cv2
        h, w = frame.shape[:2]
        shrink = w / MODEL_W if w > MODEL_W and w * MODEL_H == h * MODEL_W else 1.0    # OpenCV does it much quicker
        small = cv2.resize(frame, (MODEL_W, MODEL_H), interpolation=cv2.INTER_LINEAR) if shrink > 1 else frame
        rgba = cv2.cvtColor(small, cv2.COLOR_BGR2RGBA).tobytes()
        rows = np.array(bridge.detect(self.kind, rgba, small.shape[1], small.shape[0], float(conf)),
                        np.float32).reshape(-1, 6)
        rows[:, :4] *= shrink
        rows = rows[[row[4] >= SURE.get(self.names[int(row[5])], 0.0) for row in rows]]
        _look_for_corners(self, frame, rows)
        return rows if classes is None else rows[np.isin(rows[:, 5], classes)]

    def _result(self, boxes):
        result = types.SimpleNamespace(boxes=boxes, names=self.names)
        return types.SimpleNamespace(results=[result])

    def predict(self, frame, conf=0.25, classes=None, **_options):
        done = self._result(Boxes(self._find(frame, conf, classes)))
        for fn in self._callbacks:
            fn(done)
        return done.results

    def track(self, frame, conf=0.10, classes=None, persist=True, **_options):  # noqa: ARG002
        from phone_tracker import Tracker
        done = self.predict(frame, conf=conf, classes=classes)
        self._tracker = self._tracker or Tracker()
        rows = np.asarray(self._tracker.update(done[0].boxes._rows), np.float32).reshape(-1, 7)
        if len(rows):       # x1 y1 x2 y2 number score class
            done[0].boxes = Boxes(rows[:, [0, 1, 2, 3, 5, 6]], rows[:, 4])
        return done


class WayAhead:
    """Looks at the way with the depth model, on a thread of its own, a few times a second."""
    W, H = 252, 336
    REST = 0.6                       # of the time a look takes: the object model and the voice need the processor too

    def __init__(self):
        self._new, self._picture = threading.Event(), None
        self.names = (0.0, [])       # what the object finder saw last: (time, [(name, score, box in parts of the picture)])
        self.reset()

    thread = None

    FREE_M = 2.2
    free = False                     # the last look saw nothing nearer than this in the way

    def reset(self):
        self.free = False
        self.eyes, self.watch = phone_path.Eyes(), phone_path.Watch()
        self.warning, self.looks, self.ms, self.seen_at, self.said_at = None, 0, 0.0, -1e9, -1e9

    def see(self, frame, when):
        self._picture = (frame, when, _pose(), bridge.steps(), bridge.turned())
        self._new.set()

    def start(self):
        self.reset()
        self.thread = threading.Thread(target=self._run, args=(self.watch,), name="way", daemon=True)
        self.thread.start()

    def end(self):
        """SENSE stops: the last look may finish first."""
        self.watch = None
        self._new.set()
        if self.thread is not None:
            self.thread.join(3)
        self.thread = None

    def _run(self, mine):
        import cv2
        try:
            while self.watch is mine and not _stop.is_set():
                if not self._new.wait(0.5):
                    continue
                self._new.clear()
                frame, when, pose, steps, turned = self._picture
                program = _program()
                if program is None:
                    continue
                began = time.time()
                small = cv2.cvtColor(cv2.resize(frame, (self.W, self.H), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2RGB)
                depth = np.array(bridge.depth(small.tobytes()), np.float32)
                if depth.size != self.W * self.H:
                    print("⚠️ No depth model: walls and things without a name are found by movement only.")
                    return
                import distance
                focal = distance.focal_px(self.W, focal_ratio=program.FOCAL_RATIO)
                way = self.eyes.look(depth.reshape(self.H, self.W), focal, pose)
                turned = 0.0 if turned != turned else turned
                self.free = way is not None and (way.metres is None or way.metres > self.FREE_M)
                mine.close_only = _leading()
                self._warn(mine.look(way, when, steps, turned, self._name(way)))
                self.seen_at, self.looks = time.time(), self.looks + 1
                self.ms = 1000 * (self.seen_at - began)
                took = self.seen_at - began
                rest = self.seen_at + (self.REST * took if took < 0.3 else min(2.0, 1.5 * took))      # a slow phone: the voice and the object model go on
                while self.watch is mine and time.time() < rest:
                    time.sleep(max(0.0, min(0.1, rest - time.time())))
                    turned = bridge.turned()
                    self._warn(mine.between(time.time(), bridge.steps(), 0.0 if turned != turned else turned))
        except Exception as e:  # noqa: BLE001  the other warnings go on
            traceback.print_exc()
            status["way_error"] = repr(e)

    def _warn(self, warning):
        if warning:
            bridge.buzz(warning[0] == 2)                         # felt at once; the words come with the next picture
            self.warning = (time.time(), *warning)

    def _name(self, way):
        """What the object finder calls the thing in the way."""
        when, things = self.names
        if way is None or way.box is None or time.time() - when > 1.0:
            return None
        x1, y1, x2, y2 = way.box
        size, best = max(1e-6, (x2 - x1) * (y2 - y1)), None
        for name, score, box in things:
            common = max(0.0, min(x2, box[2]) - max(x1, box[0])) * max(0.0, min(y2, box[3]) - max(y1, box[1]))
            whole = (box[2] - box[0]) * (box[3] - box[1])
            if score >= 0.35 and common >= 0.5 * size and whole < 8 * size and (best is None or whole < best[0]):
                best = (whole, name)
        return best and best[1]

    def works(self):
        return time.time() - self.seen_at < 1.5

    def say(self, program):
        """On SENSE's own thread, once for each picture."""
        warning, self.warning = self.warning, None
        if warning is None or time.time() - warning[0] > 1.5:
            return
        _, level, words = warning
        if _talk.busy(program) and not _talk.cannot_wait("way:", words, self.walking()):
            return                                     # it was felt, and is said after the answer
        notifier = program.notifier
        # the nearest thing in the way goes before every other warning that still waits
        notifier.pending = [p for p in notifier.pending if p[0] != program.P1 or p[3].startswith(("gas", "sos"))]
        self.said_at = time.time()
        notifier.push(program.P1, f"way:{self.looks}", words)

    def walking(self):
        """Did the user take a step just now? Also True on a phone that can't tell."""
        watch = self.watch
        return watch is None or watch.steps is None or watch.steps < 0 or time.time() - watch.walked_at < phone_path.STILL_S

    def answered(self):
        """SENSE has answered a question: a warning that had to wait is made again if it is still true."""
        if self.watch is not None:
            self.watch.again()

    def edge(self, box):
        """The nearest part of the table in this box: (metres ahead, metres to the right, is it a corner), or None."""
        return self.eyes.edge(box) if self.works() else None

    def metres(self, box):
        """How far away the thing in this box is (parts of the picture), or None."""
        return self.eyes.metres(box) if self.works() else None


def _look_for_corners(finder, frame, rows):
    """Both finders know tables. The corner is looked for after the finder that runs on every picture."""
    program = _program()
    if program is None:
        return
    now = time.time()
    if finder.kind == "objects":
        h, w = frame.shape[:2]
        _way.names = (now, [(finder.names[int(kind)], score, (x1 / w, y1 / h, x2 / w, y2 / h))
                            for x1, y1, x2, y2, score, kind in rows.tolist()])
    for *box, score, kind in rows.tolist():
        _corners.saw(finder.names[int(kind)], score, box, now)
    if finder.kind == "objects":
        import distance
        words = _corners.look(frame, distance.focal_px(frame.shape[1], focal_ratio=program.FOCAL_RATIO), _pose(), now,
                              _way.edge if _way.works() else None)
        if words and program.notifier.push(program.P1, "table corner:" + words[-10:], words):
            bridge.buzz(words.endswith("very close"))
        elif words and _talk.busy(program):
            bridge.buzz(words.endswith("very close"))
            _corners.said_at = now - phone_corners.QUIET_S + 2.0         # said after the answer


def _pose():
    pose = np.array(bridge.pose(), np.float64)
    return pose if pose.size == 9 else None


_way = WayAhead()


def _start_speech(argv, _popen=None):
    text = argv[-1]
    for old, new in LAPTOP_WORDS:
        text = text.replace(old, new)
    if text.startswith("I heard you, but I did not catch which item") and 0 < len(status.get("heard", "")) < 60:
        text = f"I heard: {status['heard']}. I don't know what to do with that. Ask: what can you do."
    hindi = "-v" in argv and argv[argv.index("-v") + 1] == HINDI
    rate = float(argv[argv.index("-r") + 1]) / 190.0 if "-r" in argv else 1.0     # 190 words a minute is normal
    status["said"] = status["said"][-99:] + [text]
    return _talk.start(text, "hi" if hindi else "en", rate)


HINDI = "Lekha"                      # the name SENSE knows its Hindi voice by


def _module(name, **parts):
    m = types.ModuleType(name)
    m.__dict__.update(parts)
    sys.modules[name] = m
    return m


def _show(_title, frame):
    """The app shows the camera itself, smoothly. From here come only the boxes and names to draw over it."""
    drawn, _drawn[:] = list(_drawn), []
    if bridge.watching():
        height, width = frame.shape[:2]
        marks = [m for picture, m in drawn if picture is frame]
        if any(len(m) == 5 for m in marks):
            _show.last = (time.time(), marks)
        elif time.time() - _show.last[0] < 0.5:                 # SENSE does not look for things in every picture
            marks = _show.last[1]
        bridge.show(json.dumps({"width": width, "height": height, "marks": marks}))


_show.last = (0.0, [])
_drawn = []                  # what SENSE drew since the last picture: (picture, [x, y, x, y, colour] or [x, y, words, colour])


def _notice_drawing(cv2):
    write, box = cv2.putText, cv2.rectangle

    def colour(bgr):
        return "#%02x%02x%02x" % tuple(int(c) for c in reversed(bgr[:3]))

    def put_text(picture, text, at, font, size, bgr, *more, **k):
        text = text.replace("°", " deg")                       # OpenCV's letters have no degree sign
        _drawn.append((picture, [int(at[0]), int(at[1]), text, colour(bgr)]))
        return write(picture, text, at, font, size, bgr, *more, **k)

    def rectangle(picture, *a, **k):
        if len(a) >= 3 and len(a[0]) == 2 and not np.isscalar(a[2]):
            _drawn.append((picture, [int(v) for v in (*a[0], *a[1])] + [colour(a[2])]))
        return box(picture, *a, **k)

    cv2.putText, cv2.rectangle = put_text, rectangle


class PatientLearning:
    """'This is Asha' said as Asha steps in front of the phone. A phone sees fewer pictures a second than a
    computer, so SENSE looks for the person for a few seconds before it says that nobody is there."""
    WAIT_S = 5.0

    def __init__(self, program):
        self.program, self.learn, self.waiting = program, program.learn_person, None
        program.learn_person = self

    def __call__(self, name):
        if self.program.face_ident is None or self._face_there():
            self.learn(name)
        else:
            self.waiting = (name, time.time() + self.WAIT_S)

    def look(self):
        if self.waiting and (time.time() > self.waiting[1] or self._face_there()):
            (name, _), self.waiting = self.waiting, None
            self.learn(name)

    def _face_there(self):
        return any(self.program.face_ident.best_face(p["crop"], (0, 0, p["crop"].shape[1], p["crop"].shape[0]))[1] is not None
                   for p in self.program.active_people_crops.values())


def _wait_key(_ms=0):
    program = sys.modules.get("sense_master")
    if not status["ready"]:
        _wait_key.learning = PatientLearning(program)
        _wait_key.at_home = AtHome(program)
        _wait_key.announcer = phone_announce.Announcer(program, _way, _wait_key.at_home, _talk)
        _way.start()
    asking = _talk.busy(program)
    if _wait_key.asking and not asking:
        _way.answered()                                # what still stands in the way is said now
    _wait_key.asking = asking
    _way.say(program)
    _wait_key.learning.look()
    _wait_key.at_home.look(time.time())
    _wait_key.announcer.look(time.time())
    if time.time() - _wait_key.phone_seen > 5:         # this phone is the one payments are handed to
        _wait_key.phone_seen = time.time()
        _phone_is_linked()
    status.update(loops=status["loops"] + 1, last_loop=time.time(), ready=True)
    return ord("q") if _stop.is_set() else 255


_wait_key.phone_seen, _wait_key.at_home, _wait_key.asking = 0.0, None, False


class AtHome:
    """Gives phone_home.py what the camera sees, and speaks its sentences when nothing more important is said."""

    def __init__(self, program):
        self.p, self.home, self.made, self.scan = program, None, 0, None
        self.mine = self._try(phone_mine.Mine, program)
        if program.home_map is not None and getattr(program.home_map, "plan", None) is not None:
            self.home = self._try(phone_home.Home, program, bridge, _way)
        if self.home is not None:
            self.home.scan = self._look_for

    @staticmethod
    def _try(make, *a):
        try:
            return make(*a)
        except Exception as e:  # noqa: BLE001  SENSE and its warnings go on without it
            traceback.print_exc()
            status["home_error"] = repr(e)
            return None

    @property
    def leading(self):
        return self.home is not None and self.home.guide is not None

    def _things(self, now):
        """[(what the finder calls it, the user's own name for it or None, degrees to the right, metres)]"""
        when, names = _way.names
        if now - when > 0.7:
            return []
        p, things = self.p, []
        seen_at, seen = p.last_guide_seen
        for name, score, box in names:
            word = name if name in phone_home.FIXED else p.ALLOWED_ITEMS.get(name)
            if score < 0.5 or word is None or word == "person":
                continue
            angle = p.spatial.pixel_to_angle((box[0] + box[2]) / 2 * p.frame_width, p.frame_width)
            own = next((n for o in (seen if now - seen_at < 0.7 else []) if o["cls"] == p.ALLOWED_ITEMS.get(name)
                        and abs(o["angle"] - angle) < 4 for n in o["names"] if n in p.known_objects), None)
            things.append((word, own, angle, _way.metres(box)))
        return things

    # ---------------------------------------------------------------- "do you see my keys?"
    def _look_for(self, name, now):
        """Starts looking. Returns what to say, or None: not something this model knows."""
        thing = phone_scan.known_as(name)
        if thing is None:
            return None
        self._stop_looking()
        if self.p.guide.active:
            self.p.guide.stop("user")
        self.scan = phone_scan.Scan(bridge, thing, name, now)
        return f"I look for your {name}. Move slowly from side to side."

    def _stop_looking(self):
        if self.scan is not None:
            self.scan.end()
            self.scan = None

    def _angle(self, box, shape):
        return self.p.spatial.pixel_to_angle((box[0] + box[2]) / 2 * self.p.frame_width / shape[1], self.p.frame_width)

    def _looked(self, now, may_speak):
        """The answer, once there is one and SENSE may speak."""
        scan = self.scan
        if _way._picture is not None:
            scan.see(_way._picture[0], bridge.turned(), now)
        if not may_speak:
            return None
        found = scan.poll(now, bridge.turned(), self._angle)
        if found is None:
            return None
        self.scan = None
        be = phone_home.be(scan.name)
        if found is False:
            if scan.error:
                return f"I can't look for your {scan.name} on this phone."
            return f"I can't see your {scan.name} here. {'They' if be == 'are' else 'It'} may be hidden or somewhere else. Feel around carefully, or ask me again from another side."
        when, turned, _, box, shape = found
        angle = self._angle(box, shape)
        if turned == turned:
            angle -= bridge.turned() - turned                      # the user went on turning
        h, w = shape[:2]
        metres = _way.metres((box[0] / w, box[1] / h, box[2] / w, box[3] / h)) if now - when < 1.5 else None
        height = " Low down." if (box[1] + box[3]) / 2 > 0.8 * h else ""
        return f"Yes, I think I see your {scan.name}, {self.p.spatial.direction_phrase(angle)}{phone_announce._away(metres)}.{height}"

    def look(self, now):
        if self.home is None:
            return
        try:
            things = self._things(now)
            self.home.seen_now = (now, things)
            self.made += self.home.look(now, things)
            p = self.p
            busy = (p.is_listening or not p.voice_queue.empty() or p.guide.active or p.enrolment is not None or p.is_speaking()
                    or p.ocr is not None and p.ocr.active or not p.notifier.safety_clear(1.0))
            quiet = _talk.busy(p)
            if self.scan is not None:
                words = self._looked(now, not busy)
                if words:
                    p.speak(words)
            elif not busy and not quiet:
                made, self.made = self.made, 0
                words = self.home.say(now, made)
                if words:
                    with _talk.saying("way" if self.leading else "news"):
                        p.speak(words)
        except Exception as e:  # noqa: BLE001  the warnings must go on
            traceback.print_exc()
            status["home_error"] = repr(e)
            self.home.guide = self.home.wanted = None
            self._stop_looking()


def _how_far(cls, angle):
    """Metres to the thing of this kind that is seen in this direction, for "find my ..."."""
    program = _program()
    when, names = _way.names
    if program is None or time.time() - when > 1.0:
        return None
    best = None
    for name, _score, box in names:
        if program.ALLOWED_ITEMS.get(name, name) == cls:
            off = abs(program.spatial.pixel_to_angle((box[0] + box[2]) / 2 * program.frame_width, program.frame_width) - angle)
            if off < 6 and (best is None or off < best[0]):
                best = (off, box)
    return _way.metres(best[1]) if best else None


def use_folder(folder):
    """Everything SENSE learns stays in the app's private folder."""
    os.makedirs(os.path.join(folder, "models"), exist_ok=True)
    os.environ["SENSE_PRIVATE_DIR"] = os.path.join(folder, "private_data")
    os.environ["SENSE_DB_PATH"] = os.path.join(folder, "sense_memory.db")
    os.environ.update(SENSE_FAST_OBJECTS="off", SENSE_LLM="off")       # both need a computer
    os.environ.setdefault("SENSE_CONF_PROFILE", "recall")     # books, tables, plants, bags and cups are found more often
    import memory_db
    memory_db.DB_PATH = os.environ["SENSE_DB_PATH"]
    _send_sos_from_a_thread()


_prepared = False


def _create_embedder(download=False):  # noqa: ARG001
    """The room pictures model; this OpenCV calls its pooled layer by the name of its result."""
    import cv2
    from mapping import fingerprint
    try:
        path = fingerprint.ensure_model()
        if path is None:
            return None
        made = fingerprint.Embedder.__new__(fingerprint.Embedder)
        made.net, made.out_name = cv2.dnn.readNetFromONNX(path), fingerprint.POOL_TENSOR
        if made.embed(np.zeros((64, 64, 3), np.uint8)).shape == (fingerprint.EMBED_DIM,):
            return made
    except cv2.error as e:
        print(f"🏠 Room image model off ({e}); using corner features and landmarks only.")
    return None


def _hindi_words():
    import multilingual_tts
    multilingual_tts.NOUNS.update({"table corner": ("मेज़ का कोना", "table ka kona", "m"), "sharp corner": ("नुकीला कोना", "nukila kona", "m"),
                                   "table edge": ("मेज़ का किनारा", "table ka kinara", "m"),
                                   "unknown person": ("अनजान व्यक्ति", "anjaan vyakti", "m")})
    for name, word in MORE_THINGS.items():                    # without a word the whole warning would be in English
        multilingual_tts.NOUNS.setdefault(name, word)
    if not _hindi_words.done:
        _hindi_words.done = True
        phone_hindi.add()
        multilingual_tts.PATTERNS.append((re.compile(                      # "Asha is here, in front of you"
            rf"^(?P<name>.+?) is here, (?P<dir>{multilingual_tts._DIR_RE})$"), _here))
        multilingual_tts.PATTERNS.append((re.compile(                      # "Chair in front of you, about 7 feet away"
            rf"^(?P<obj>[a-z ]+?) (?P<dir>{multilingual_tts._DIR_RE}), (?P<dist>about .+)$"), _thing_and_distance))


_hindi_words.done = False

# everything else SENSE's object finder knows: Hindi, Hinglish, gender
MORE_THINGS = {
    "car": ("कार", "car", "f"), "motorcycle": ("मोटरसाइकिल", "motorcycle", "f"),
    "airplane": ("हवाई जहाज़", "hawai jahaz", "m"), "bus": ("बस", "bus", "f"), "train": ("ट्रेन", "train", "f"),
    "truck": ("ट्रक", "truck", "m"), "boat": ("नाव", "naav", "f"),
    "traffic light": ("ट्रैफ़िक लाइट", "traffic light", "f"),
    "fire hydrant": ("पानी का खंभा", "paani ka khambha", "m"), "stop sign": ("स्टॉप का बोर्ड", "stop ka board", "m"),
    "parking meter": ("पार्किंग मीटर", "parking meter", "m"), "bird": ("चिड़िया", "chidiya", "f"),
    "horse": ("घोड़ा", "ghoda", "m"), "sheep": ("भेड़", "bhed", "f"), "cow": ("गाय", "gaay", "f"),
    "elephant": ("हाथी", "haathi", "m"), "bear": ("भालू", "bhaalu", "m"), "zebra": ("ज़ेब्रा", "zebra", "m"),
    "giraffe": ("जिराफ़", "giraffe", "m"), "backpack": ("बैग", "bag", "m"), "umbrella": ("छाता", "chhaata", "m"),
    "handbag": ("हैंडबैग", "handbag", "m"), "tie": ("टाई", "tie", "f"), "frisbee": ("फ़्रिसबी", "frisbee", "f"),
    "skis": ("स्की", "ski", "f"), "snowboard": ("स्नोबोर्ड", "snowboard", "m"), "sports ball": ("गेंद", "gend", "f"),
    "kite": ("पतंग", "patang", "f"), "baseball bat": ("बल्ला", "balla", "m"),
    "baseball glove": ("दस्ताना", "dastaana", "m"), "skateboard": ("स्केटबोर्ड", "skateboard", "m"),
    "surfboard": ("सर्फ़बोर्ड", "surfboard", "m"), "tennis racket": ("रैकेट", "racket", "m"),
    "wine glass": ("गिलास", "gilaas", "m"), "fork": ("काँटा", "kaanta", "m"), "knife": ("चाकू", "chaaku", "m"),
    "spoon": ("चम्मच", "chammach", "m"), "bowl": ("कटोरा", "katora", "m"), "banana": ("केला", "kela", "m"),
    "apple": ("सेब", "seb", "m"), "sandwich": ("सैंडविच", "sandwich", "m"), "orange": ("संतरा", "santra", "m"),
    "broccoli": ("ब्रोकली", "broccoli", "f"), "carrot": ("गाजर", "gaajar", "f"),
    "hot dog": ("हॉट डॉग", "hot dog", "m"), "pizza": ("पिज़्ज़ा", "pizza", "m"), "donut": ("डोनट", "donut", "m"),
    "cake": ("केक", "cake", "m"), "potted plant": ("गमला", "gamla", "m"),
    "dining table": ("खाने की मेज़", "dining table", "f"), "desk": ("मेज़", "desk", "f"),
    "toilet": ("टॉयलेट", "toilet", "m"), "keyboard": ("कीबोर्ड", "keyboard", "m"),
    "cell phone": ("फ़ोन", "phone", "m"), "microwave": ("माइक्रोवेव", "microwave", "m"),
    "oven": ("ओवन", "oven", "m"), "toaster": ("टोस्टर", "toaster", "m"), "sink": ("सिंक", "sink", "m"),
    "refrigerator": ("फ़्रिज", "fridge", "m"), "clock": ("घड़ी", "ghadi", "f"), "vase": ("फूलदान", "phooldaan", "m"),
    "scissors": ("कैंची", "kainchi", "f"), "teddy bear": ("टेडी बियर", "teddy bear", "m"),
    "hair drier": ("हेयर ड्रायर", "hair dryer", "m"), "toothbrush": ("टूथब्रश", "toothbrush", "m"),
    "window": ("खिड़की", "khidki", "f"), "cupboard": ("अलमारी", "almaari", "f"),
    "cabinet": ("अलमारी", "almaari", "f"), "gas stove": ("गैस चूल्हा", "gas chulha", "m"),
}


def _here(m, lang):
    import multilingual_tts as t
    where = t._dir(m["dir"], lang)
    return where and f"{where} {m['name'].title()} {t._is('m', lang)}"


def _thing_and_distance(m, lang):
    import multilingual_tts as t
    noun, g = t._noun(m["obj"], lang)
    where, away = t._dir(m["dir"], lang), t._distance(m["dist"], lang)
    return None if None in (noun, where, away) else f"{where} {noun} {t._is(g, lang)}, {away}"


def prepare(folder, focal_ratio=0.0):
    global _prepared
    use_folder(folder)
    sys.argv = ["sense_master.py", "--source", "0", "--household-model", "off"]
    _use_lens(focal_ratio)
    _wait_key.phone_seen = 0.0
    import multilingual_tts
    _hindi_words()
    multilingual_tts.catalog.voices = {HINDI: "hi_IN"} if bridge.hasHindiVoice() else {}
    # the models come with the app (SenseService.kt puts them there), so nothing is downloaded
    import face_id
    from mapping import fingerprint
    face_id.MODEL_DIR = os.path.join(folder, "models")
    fingerprint.ensure_model.__defaults__ = (False, face_id.MODEL_DIR)
    fingerprint.Embedder.create = staticmethod(_create_embedder)
    if _prepared:
        return
    _prepared = True

    import cv2
    cv2.setNumThreads = lambda _n: None      # changing it while another thread is in OpenCV crashes the app
    _notice_drawing(cv2)
    cv2.imshow, cv2.waitKey, cv2.destroyAllWindows = _show, _wait_key, lambda: None

    class Recognizer:                # listening is done by Android, see heard()
        pause_threshold = energy_threshold = 0

    _module("ultralytics", YOLO=PhoneYOLO, __version__=VERSION)
    _module("speech_recognition", Recognizer=Recognizer, Microphone=object, WaitTimeoutError=TimeoutError)

    import latest_frame
    latest_frame.open_live = lambda _source, _cv2: PhoneCamera()

    import guidance
    guidance.FindGuide = phone_find.PhoneFind
    if not hasattr(phone_find.PhoneFind.poll, "news"):
        poll = phone_find.PhoneFind.poll

        def poll_news(self, *a, **k):
            cue = poll(self, *a, **k)
            if cue:
                _talk.cue()                              # "a little left" is old by the time a warning is over
            return cue
        poll_news.news = True
        phone_find.PhoneFind.poll = poll_news
    phone_find.PhoneFind.turned = staticmethod(lambda: bridge.turned())
    phone_find.PhoneFind.metres = staticmethod(_how_far)

    _use_gyroscope()
    _use_step_counter()
    _watch_ahead()
    import frame_pick
    frame_pick.SharpPicker.WINDOW = 1        # objects are looked for in every picture, also while the phone moves

    from interactive import config
    config.FRESH_S = config.LIVE_MEMORY_S    # fewer pictures a second: else the answer is often "Hold the camera still"

    import spatial_audio
    spatial_audio._PyAudioOut = Earphones

    import camera_guard
    keep_trying = camera_guard.CameraGuard.__init__

    def init(self, *a, **k):
        keep_trying(self, *a, **dict(k, give_up_s=float("inf")))
    camera_guard.CameraGuard.__init__ = init

    import platform_audio
    platform_audio.start_speech = _start_speech
    platform_audio.stop_speech = lambda *a, **k: _talk.hush()
    platform_audio.missing_hindi_notice = lambda *a: NO_HINDI
    platform_audio.ocr_unavailable_reply = lambda *a: NO_READING
    platform_audio.mic_guide_message = lambda *a: MIC_HELP

    import phone_faces
    cv2.FaceDetectorYN, cv2.FaceRecognizerSF = phone_faces.FaceDetectorYN, phone_faces.FaceRecognizerSF
    face_id.ensure_models.__defaults__ = (False,)
    face_id.FaceID.create.__func__.__defaults__ = (False,)
    face_id.FaceID.unavailable_reason = staticmethod(lambda: None)

    from ocr import ocr_controller, ocr_engine, text_detector
    ocr_engine.find_tesseract = lambda _config: "tesseract" if bridge.canReadText() else None
    ocr_engine.subprocess = Reader
    # EAST crashes this OpenCV, so the classic text finder is used
    ocr_controller.ensure_east_model = text_detector.ensure_east_model = lambda *a, **k: None

    import notifier
    push = notifier.Notifier.push

    def push_and_buzz(self, priority, key, text):
        if " is here, " in text:
            return False                                 # phone_announce.py says it, and sooner
        if _leading() and (priority != notifier.P1 or not (
                _talk.cannot_wait(key, text, True) or phone_talk.is_close(text))):
            return False                                 # on the way somewhere only the way and close dangers count
        if key.startswith(("near:", "approach:", "looming", "table corner")) and time.time() - _way.said_at < 3:
            return False                                 # the way was just said, and that was the nearest thing
        if key.startswith(("approach:", "looming")) and _way.works() and _way.free:
            return False                                 # it seemed to grow because the phone moved: the distance says free
        if key.startswith("near:") and "a table " in text and (_way.works() or time.time() - _corners.said_at < 4):
            return False                                 # phone_corners.py says it, with the measured distance of its edge
        waits = priority == notifier.P1 and _asking() and not _talk.cannot_wait(key, text, _way.walking())
        if waits and _way.works() and "door" not in text.lower():                       # made again after the answer, if it is still true
            if text.startswith("Careful") and not key.startswith("table corner"):
                bridge.buzz(False)
            return False
        if key.startswith("approach:") and key != "approach:something":
            # Things on a table: a phone in the hand is never still, so they seem to come closer again and again.
            # What SENSE has no name for (a car, for example) is still said as often as before.
            if time.time() - _approached.get(key, -1e9) < REPEAT_S:
                return False
        taken = push(self, priority, key, text)
        if taken and key.startswith("approach:") and not waits:
            _approached[key] = time.time()
        if taken and priority == notifier.P1 and not key.startswith(("table corner", "way:")) and text.startswith(("Stop", "Careful")):
            bridge.buzz(text.startswith("Stop"))
        return taken
    notifier.Notifier.push = push_and_buzz
    tick = notifier.Notifier.tick

    def tick_between(self, camera_moving=False, hold=False):
        """While the user asks or SENSE answers, only what can't wait is said."""
        asking, wait = _asking(), []
        if asking:
            wait = [p for p in self.pending if p[0] == notifier.P1 and not _talk.cannot_wait(p[3], p[4], _way.walking())]
            self.pending = [p for p in self.pending if p not in wait]
        with _talk.saying("warning" if any(p[0] == notifier.P1 for p in self.pending) else "news"):
            said = tick(self, camera_moving=camera_moving, hold=hold or asking)
        self.pending = sorted(self.pending + wait)
        return said
    notifier.Notifier.tick = tick_between


def _leading():
    home = _wait_key.at_home
    return home is not None and home.leading


def _asking():
    program = _program()
    return program is not None and _talk.busy(program)


_approached = {}                     # "approach:laptop" -> when it was last said


def _watch_ahead():
    """"Stop. Something is right in front of you" compares pictures and needs 10 or more a second, evenly. SENSE's main
    loop waits for the object model and has 4 to 8, so a wall was not noticed. Here it has a thread of its own."""
    import hazards

    class PhoneLooming(hazards.LoomingDetector):
        KEEP_S = 0.6                                         # an alert the main loop picks up later than this is over
        newest = None

        def __init__(self):
            super().__init__()
            self._alert, self.looked, self._works = None, 0, True
            type(self).newest = self                         # the thread of an earlier run ends
            threading.Thread(target=self._run, name="ahead", daemon=True).start()

        def _crop(self, gray):
            return gray if gray.shape == (self.CROP_H, self.CROP_W) else super()._crop(gray)

        def _run(self):
            before = 0
            try:
                while type(self).newest is self and not _stop.is_set():
                    small = bridge.ahead(before, 200)
                    if small is None:
                        continue
                    gray = np.array(small.pixels).view(np.uint8).reshape(self.CROP_H, self.CROP_W)
                    ttc = super().update(gray, (small.at - before) / 1000.0 if before else 0.0)
                    before = small.at
                    self.looked += 1
                    if ttc is not None:
                        self._alert = (time.time(), ttc)
            except Exception as e:  # noqa: BLE001  then the main loop compares its own pictures, as on a computer
                print(f"⚠️ The look-ahead thread ended: {e!r}")
                self.prev, self._works = None, False

        def update(self, gray, dt):
            if not self._works:
                return super().update(gray, dt)
            alert, self._alert = self._alert, None
            return alert[1] if alert and time.time() - alert[0] < self.KEEP_S else None
    hazards.LoomingDetector = PhoneLooming


_view = 65.0                         # degrees across the picture


def _use_lens(focal_ratio):
    """The phone knows its own lens, so SENSE does not have to assume a 65 degree view."""
    global _view
    import memory_db
    import spatial
    if not 0.5 <= focal_ratio <= 2.0:
        return
    memory_db.init_database()
    before = memory_db.get_setting("focal_ratio", "")
    if not before or before == memory_db.get_setting("phone_focal_ratio", ""):      # never over a measured one
        for key in ("focal_ratio", "phone_focal_ratio"):
            memory_db.set_setting(key, f"{focal_ratio:.4f}")
    view = _view = float(np.degrees(2 * np.arctan(0.5 / focal_ratio)))
    spatial.CAMERA_FOV_DEG = view
    for fn in (spatial.pixel_to_angle, spatial.world_angle):
        fn.__defaults__ = (view,)
    spatial.is_in_view.__defaults__ = (view, *spatial.is_in_view.__defaults__[1:])


def _use_gyroscope():
    """Turning measured by the phone itself. The camera estimate is used when there is no gyroscope."""
    import heading_fusion

    class PhoneTurns(heading_fusion.TurnEstimator):
        def __init__(self):
            super().__init__()
            self._last = bridge.turned()

        def update(self, gray, lk_dx, lk_points):
            now, before = bridge.turned(), self._last
            self._last = now
            if now != now or before != before:                      # NaN: no gyroscope
                return super().update(gray, lk_dx, lk_points)
            self.last_source = "gyroscope"
            self._exact = now - before
            return -self._exact * gray.shape[1] / 65.0              # sense_master.py turns this back into degrees

        def add_turn(self, deg):
            exact, self._exact = getattr(self, "_exact", None), None
            return super().add_turn(deg * _view / 65.0) if exact is None else self._count(exact)

        def _count(self, deg):
            self.total_deg += deg
            return deg
    heading_fusion.TurnEstimator = PhoneTurns


def _use_step_counter():
    """Home directions: SENSE counts the steps of each stretch and says when to turn."""
    from mapping import navigate
    from mapping.floorplan import turn_words
    observe = navigate.Navigator.observe

    def observe_and_count(self, heading, now, room_seen=None):
        cue = observe(self, heading, now, room_seen)
        walked = bridge.steps()
        stretch = (id(self.route), self.i) if self.state == "guiding" and self.i > 0 else None
        if stretch != getattr(self, "_stretch", None):
            self._stretch, self._from = stretch, walked
        if cue or stretch is None or walked < 0 or self._from is None:         # -1: no step counter
            return cue
        step, planned = self.steps[self.i], self.route.legs[self.i - 1].steps
        if walked - self._from < planned:
            return None
        self._from = None                                                      # said once for each stretch
        self.last_activity = now
        if step.arrive:
            return f"You should be at {navigate.the(self.goal.name)} now. Say next when you are there."
        before = step.targets[-2] if len(step.targets) > 1 else 0.0
        return f"Now {turn_words(step.targets[-1] - before)}." if step.targets else None
    navigate.Navigator.observe = observe_and_count


class Earphones:
    """spatial_audio's sound output: the ping is finished stereo sound, Android plays it."""

    def alive(self):
        return True

    def play(self, stereo):
        import spatial_audio
        bridge.ping(np.asarray(spatial_audio.to_int16(stereo)).astype("<i2").tobytes())

    def stop(self):
        bridge.ping(b"")

    close = stop


class Reader:
    """The `tesseract` program for ocr/ocr_engine.py: reads in the background, writes the same table."""
    DEVNULL = None

    class Popen:
        def __init__(self, command, **_options):
            self._code, self._killed = None, False
            _, picture, out, *options = command
            mode = int(options[options.index("--psm") + 1])
            threading.Thread(target=self._read, args=(picture, out + ".tsv", mode), name="reading", daemon=True).start()

        def _read(self, picture, table, mode):
            try:
                text = hocr_to_tsv(str(bridge.readText(picture, mode)))
                if not self._killed:
                    with open(table, "w", encoding="utf-8") as f:
                        f.write(text)
                self._code = 0
            except Exception as e:  # noqa: BLE001
                print(f"📖 Reading failed: {e!r}")
                self._code = 1

        def poll(self):
            return self._code

        def kill(self):
            self._killed = True
            bridge.stopReading()

        def wait(self, timeout=None):
            end = time.time() + (timeout or 0)
            while self._code is None and time.time() < end:
                time.sleep(0.02)
            return self._code


def hocr_to_tsv(page):
    """Tesseract's web page of words -> its table of words (the Android build only makes the first)."""
    import re
    from html.parser import HTMLParser

    rows = ["level page_num block_num par_num line_num word_num left top width height conf text".replace(" ", "\t")]
    at = {"block": 0, "par": 0, "line": 0, "word": 0}

    class Page(HTMLParser):
        word, depth = None, 0

        def handle_starttag(self, tag, attrs):
            attrs = dict(attrs)
            kind, title = attrs.get("class", ""), attrs.get("title", "")
            if kind == "ocrx_block" or kind == "ocr_photo":
                at.update(block=at["block"] + 1, par=0, line=0, word=0)
            elif kind == "ocr_par":
                at.update(par=at["par"] + 1, line=0, word=0)
            elif kind == "ocrx_word":
                at["word"] += 1
                box = [int(v) for v in re.search(r"bbox (\d+) (\d+) (\d+) (\d+)", title).groups()]
                self.word, self.depth = [box, float(re.search(r"x_wconf (\d+)", title)[1]), ""], 0
                return
            elif kind.startswith("ocr_"):                     # ocr_line, ocr_header, ocr_caption, ocr_textfloat
                if kind not in ("ocr_page", "ocr_carea"):
                    at.update(line=at["line"] + 1, word=0)
                elif kind == "ocr_carea":
                    at.update(block=at["block"] + 1, par=0, line=0, word=0)
            if self.word is not None:
                self.depth += 1                               # <strong>, <em> inside a word

        def handle_data(self, data):
            if self.word is not None:
                self.word[2] += data

        def handle_endtag(self, _tag):
            if self.word is None:
                return
            if self.depth:
                self.depth -= 1
                return
            (x1, y1, x2, y2), conf, text = self.word
            self.word = None
            if text.strip():
                rows.append("\t".join(map(str, (5, 1, at["block"], at["par"], at["line"], at["word"],
                                                x1, y1, x2 - x1, y2 - y1, conf, " ".join(text.split())))))
    Page().feed(page)
    return "\n".join(rows) + "\n"


def _payments():
    import memory_db
    from portal.db import connect
    conn = connect(memory_db.DB_PATH)
    return conn


def _phone_is_linked():
    import memory_db
    from upi import store
    conn = memory_db._get_conn()
    if not store.has_phone(conn):
        store.new_phone_token(conn)
    store.phone_seen(conn)


def payment():
    """The payment that waits for the user's double tap, as JSON, or "" (called by the app)."""
    from upi import store
    conn = _payments()
    try:
        waiting = store.ready_handoff(conn, time.time())
        return json.dumps(waiting) if waiting else ""
    finally:
        conn.close()


def payment_opened(number):
    """The app has opened the user's own UPI app. The money moves only there, with their PIN."""
    from upi import store
    conn = _payments()
    try:
        store.mark_opened(conn, number, time.time())
    finally:
        conn.close()


def payment_message(text):
    """A bank or UPI message the user shared with the app. Only its kind, amount and name are kept."""
    from upi import confirm, store
    found = confirm.parse_message(text[:1000])
    if found is None:
        return False
    conn = _payments()
    try:
        store.add_confirmation(conn, found, time.time())
    finally:
        conn.close()
    return True


def _send_sos_from_a_thread():
    """On the computer the SOS sender is its own process; an app can't start Python again."""
    from sos import dispatch, trigger

    class Sender:
        DEVNULL = None

        @staticmethod
        def Popen(cmd, **_options):
            t = threading.Thread(target=dispatch.main, args=(cmd[cmd.index("--db"):],), name="sos", daemon=True)
            t.start()
            return t
    trigger.subprocess = Sender


# ---------------------------------------------------------------- the guardian's screen
_guardian = None


def start_guardian(folder, port=8000):
    """The same dashboard as on the computer, for this phone only. Returns its address."""
    global _guardian
    if _guardian is None:
        use_folder(folder)
        import memory_db
        if not _running.locked():
            memory_db.init_database()
            memory_db.close()
        from portal import server
        for p in (port, port + 1, port + 2, 0):
            try:
                _guardian, _ = server.make_server("127.0.0.1", p, os.environ["SENSE_DB_PATH"])
                break
            except OSError:          # another app has this number
                continue
        try:
            phone_guardian.add_to(_guardian, folder)
        except Exception:  # noqa: BLE001  the page works without this card
            traceback.print_exc()
        threading.Thread(target=_guardian.serve_forever, name="guardian", daemon=True).start()
    return f"http://localhost:{_guardian.server_address[1]}/"
