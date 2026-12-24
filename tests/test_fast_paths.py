"""The parts that make SENSE quick on a Windows laptop with an NVIDIA card:
hardware.py, latest_frame.py, speech_worker.py, Whisper on the card, depth in the
background. No camera, sound or graphics card is needed."""
import threading
import time
import types
import unittest
from unittest import mock

import numpy as np

import frame_pick
import hardware
import language_config as lc
import platform_audio
import speech_worker
from camera_guard import BACK, LOST, CameraGuard
from depth_cue import BackgroundCue
from latest_frame import LatestFrame, open_live


def until(check, seconds=3.0):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if check():
            return True
        time.sleep(0.002)
    return False


class Models(unittest.TestCase):
    def test_small_models_without_a_card_or_without_room(self):
        self.assertFalse(hardware.use_large_models(0, {}))
        self.assertFalse(hardware.use_large_models(hardware.MIN_FREE_MB - 1, {}))
        self.assertTrue(hardware.use_large_models(4000, {}))
        self.assertFalse(hardware.use_large_models(4000, {"SENSE_GPU_MODELS": "off"}))

    def test_large_model_missing_falls_back(self):
        def load(name):
            if name == hardware.LARGE["objects"]:
                raise OSError("no internet")
            return name
        self.assertEqual(hardware.load_detector("objects", True, load, log=lambda *_: None), "yolov8s.pt")
        self.assertEqual(hardware.load_detector("scene", True, load), "yolov8m-oiv7.pt")
        self.assertEqual(hardware.load_detector("scene", False, load), "yolov8n-oiv7.pt")

    def test_no_torch_is_no_card(self):
        broken = types.SimpleNamespace(cuda=types.SimpleNamespace(is_available=lambda: 1 / 0))
        self.assertEqual(hardware.gpu_free_mb(broken), 0)

    def test_every_frame_only_with_a_card(self):
        old, new = frame_pick.SharpPicker(enabled=False), frame_pick.SharpPicker(enabled=False, every_frame=True)
        self.assertEqual([old.should_run(None, n, False) for n in range(6)], [True, False, False] * 2)
        self.assertTrue(all(new.should_run(None, n, False) for n in range(6)))


class Camera:
    """A camera that delivers numbered pictures when told to."""

    def __init__(self):
        self.go = threading.Semaphore(0)
        self.n = 0
        self.broken = self.released = False

    def read(self):
        if self.broken:
            return False, None
        self.go.acquire(timeout=5)
        self.n += 1
        return True, np.full((2, 2), self.n)

    def release(self):
        self.released = True


class NewestPicture(unittest.TestCase):
    def test_newest_and_never_twice(self):
        cam = Camera()
        lf = LatestFrame(lambda: cam, timeout_s=0.05, retry_timeout_s=0.02)
        for _ in range(4):
            cam.go.release()
        self.assertTrue(until(lambda: lf.skipped == 3))
        ok, frame = lf.read()
        self.assertEqual((ok, int(frame[0, 0])), (True, 4))
        self.assertAlmostEqual(lf.frame_time, time.time(), delta=1.0)
        self.assertEqual(lf.read(), (False, None))        # nothing new: not the same picture again
        cam.go.release()
        self.assertTrue(lf.wait_first(2)[0])
        cam.go.release()
        lf.release()
        self.assertTrue(until(lambda: cam.released))

    def test_a_hanging_camera_does_not_hang_sense(self):
        gate = threading.Event()
        lf = LatestFrame(lambda: gate.wait(5) and None, timeout_s=0.05, retry_timeout_s=0.02)
        guard = CameraGuard(lf, lambda: None, live=True, retry_reads=3, reopen_every_s=99)
        t0 = time.monotonic()
        said = [guard.read()[2] for _ in range(3)]
        self.assertLess(time.monotonic() - t0, 1.0)
        self.assertEqual(said, [None, None, LOST])
        gate.set()

    def test_lost_and_back(self):
        bad, good = Camera(), Camera()
        bad.broken = True
        guard = CameraGuard(LatestFrame(lambda: bad), lambda: LatestFrame(lambda: good), live=True,
                            retry_reads=2, reopen_every_s=0)
        for _ in range(3):
            guard.read()
        good.go.release()
        self.assertTrue(until(lambda: guard.read()[2] == BACK))
        self.assertTrue(bad.released)
        good.go.release()
        guard.release()


class MacCamera(unittest.TestCase):
    def test_webcam_is_opened_on_the_calling_thread(self):
        opened, cam = [], Camera()
        cam.go.release()

        def open_capture(source, cv2_module):
            opened.append(threading.current_thread())
            return cam
        with mock.patch.object(platform_audio, "is_macos", lambda platform=None: True), \
                mock.patch.object(platform_audio, "is_windows", lambda platform=None: False), \
                mock.patch.object(platform_audio, "open_video_capture", open_capture):
            lf = open_live(0, None)
            self.assertEqual(opened, [threading.current_thread()])
            self.assertTrue(lf.wait_first(2)[0])
        cam.go.release()
        lf.release()


class FakeVoice:
    """The PowerShell program, played by the test."""

    def __init__(self, *a, **k):
        self.sent, self.lines = [], []
        self.more = threading.Semaphore(0)
        self.dead = False
        self.stdin = types.SimpleNamespace(write=self.sent.append, flush=lambda: None)
        self.stdout = self._out()

    def _out(self):
        while True:
            self.more.acquire()
            line = self.lines.pop(0)
            if line is None:
                return
            yield line + "\n"

    def says(self, line):
        self.lines.append(line)
        self.more.release()

    def poll(self):
        return 1 if self.dead else None

    def kill(self):
        self.dead = True
        self.says(None)


class ReadyVoice(unittest.TestCase):
    def setUp(self):
        self.voices, self.now = [], 0.0

        def popen(*a, **k):
            self.voices.append(FakeVoice())
            return self.voices[-1]
        self.w = speech_worker.SpeechWorker(popen=popen, clock=lambda: self.now)
        self.w.start()
        self.addCleanup(self.w.close)

    def ready(self):
        self.voices[-1].says("R")
        self.assertTrue(until(self.w.ready))

    def test_not_ready_means_the_old_way(self):
        self.assertIsNone(self.w.say("Stop"))

    def test_begin_end_and_new_sentence(self):
        self.ready()
        a = self.w.say("one")
        self.assertIsNone(a.poll())
        self.voices[0].says(f"B {a.sid}")
        self.assertTrue(until(lambda: a.began is not None))
        self.now = 60                                       # a long sentence is not a broken voice
        self.assertIsNone(a.poll())
        b = self.w.say("two", voice="Microsoft Hemant")
        self.voices[0].says(f"D {a.sid}")                   # late news about the old sentence
        self.voices[0].says(f"B {b.sid}")
        self.assertTrue(until(lambda: b.began is not None))
        self.assertFalse(b.finished)
        self.voices[0].says(f"D {b.sid}")
        self.assertTrue(until(lambda: b.poll() == 0))

    def test_stop(self):
        self.ready()
        a = self.w.say("one")
        a.terminate()
        self.assertEqual(a.poll(), 0)
        self.assertEqual(self.voices[0].sent[-1], "C\n")

    def test_a_stuck_voice_still_says_the_warning(self):
        self.ready()
        old_way = types.SimpleNamespace(poll=lambda: None)
        a = self.w.say("Stop", fallback=lambda: old_way)
        self.now = speech_worker.START_LIMIT_S + 0.1
        self.assertIsNone(a.poll())
        self.assertIs(a.proc, old_way)
        self.assertEqual(len(self.voices), 2)               # and a new voice was started

    def test_a_dead_voice_uses_the_old_way(self):
        self.ready()
        self.voices[0].dead = True
        self.assertIsNone(self.w.say("Stop"))
        self.assertEqual(len(self.voices), 2)

    def test_start_speech_uses_it(self):
        self.ready()
        argv = platform_audio.speak_command("Stairs ahead", 235, platform="win32")
        platform_audio._worker, saved = self.w, platform_audio._worker
        try:
            handle = platform_audio.start_speech(argv, lambda a: self.fail("started a new program"))
            self.assertIsInstance(handle, speech_worker.Sentence)
            self.assertEqual(self.voices[0].sent[-1].split()[2:5], ["3", "1.24", "-"])
            mac = platform_audio.speak_command("Stairs ahead", 190, platform="darwin")
            self.assertEqual(platform_audio.start_speech(mac, lambda a: a), ["say", "-r", "190", "Stairs ahead"])
        finally:
            platform_audio._worker = saved


class WhisperOnTheCard(unittest.TestCase):
    def test_choice(self):
        both, small = (lambda n: True), (lambda n: n == "small")
        self.assertEqual(lc.gpu_model(4000, both, {}), "turbo")
        self.assertEqual(lc.gpu_model(1500, both, {}), "small")
        self.assertEqual(lc.gpu_model(4000, small, {}), "small")     # turbo never downloads during a question
        self.assertIsNone(lc.gpu_model(500, both, {}))
        self.assertIsNone(lc.gpu_model(4000, both, {lc.BACKEND_ENV: "torch"}))

    def test_one_model_for_every_language_and_failure(self):
        loads = []

        class Model:
            def transcribe(self, samples, **kw):
                self.kw = kw
                return {"text": "where is my phone"}
        cache = lc.WhisperCache(loader=lambda n: loads.append(n) or Model())
        audio = types.SimpleNamespace(get_raw_data=lambda: b"\0\0" * 1600, sample_rate=16000, sample_width=2)
        self.assertIsNone(cache.transcribe_english(audio))            # no card
        cache.gpu = "turbo"
        self.assertEqual(cache.backend_for("turbo"), ("turbo", "cuda"))
        self.assertEqual(cache.backend_for("base"), ("base", "torch"))   # chosen by hand
        self.assertEqual(cache.transcribe_english(audio, "Sneha.")["text"], "where is my phone")
        self.assertEqual((cache.model.kw["language"], cache.model.kw["fp16"]), ("english", True))
        cache.transcribe_english(audio)
        self.assertEqual(loads, ["turbo"])
        cache.model.transcribe = lambda *a, **k: 1 / 0
        self.assertIsNone(cache.transcribe_english(audio))            # the old way answers
        self.assertEqual(cache.backend_for("turbo"), ("small", "torch"))


class DepthInTheBackground(unittest.TestCase):
    def test_never_waits(self):
        gate = threading.Event()

        def slow(frame):
            gate.wait(5)
            return frame * 2
        cue = BackgroundCue(types.SimpleNamespace(estimate=slow, last_cost_ms=70.0, device="cpu"))
        t0 = time.monotonic()
        self.assertIsNone(cue.estimate(np.ones((2, 2))))
        self.assertLess(time.monotonic() - t0, 0.5)
        gate.set()
        self.assertTrue(until(lambda: cue.estimate(np.ones((2, 2))) is not None))


if __name__ == "__main__":
    unittest.main()
