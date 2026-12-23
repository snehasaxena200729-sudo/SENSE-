"""Unit tests for Task 2 Windows compatibility helpers."""

import os
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import platform_audio  # noqa: E402
from interactive.local_llm import OllamaLLM  # noqa: E402
from ocr.config import OCRConfig  # noqa: E402
from ocr.ocr_engine import find_tesseract  # noqa: E402


class TestOCRWindowsPaths(unittest.TestCase):
    def test_windows_paths_present_and_posix_kept(self):
        cfg = OCRConfig()
        self.assertIn("/opt/homebrew/bin/tesseract", cfg.tesseract_search_paths)
        self.assertIn(r"C:\Program Files\Tesseract-OCR\tesseract.exe", cfg.tesseract_search_paths)
        self.assertIn(r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe", cfg.tesseract_search_paths)

    def test_find_tesseract_uses_tessdata_prefix_fallback(self):
        with tempfile.TemporaryDirectory() as d:
            tessdata = os.path.join(d, "tessdata")
            os.makedirs(tessdata)
            exe = os.path.join(d, "tesseract.exe")
            with open(exe, "wb") as f:
                f.write(b"fake")
            cfg = OCRConfig(tesseract_cmd="no-such-tesseract", tesseract_search_paths=())
            with mock.patch("ocr.ocr_engine.shutil.which", return_value=None), \
                 mock.patch.dict(os.environ, {"TESSDATA_PREFIX": tessdata}), \
                 mock.patch("ocr.ocr_engine.os.access", return_value=True):
                self.assertEqual(find_tesseract(cfg), exe)


class TestDetachedPopenAndResource(unittest.TestCase):
    def test_detached_popen_kwargs(self):
        self.assertEqual(platform_audio.detached_popen_kwargs("darwin"), {"start_new_session": True})
        win_kw = platform_audio.detached_popen_kwargs("win32")
        self.assertIn("creationflags", win_kw)
        self.assertNotIn("start_new_session", win_kw)

    def test_whisper_benchmark_rss_without_resource(self):
        sys.path.insert(0, os.path.join(ROOT, "tools"))
        import whisper_benchmark
        with mock.patch.object(whisper_benchmark, "resource", None):
            self.assertIsNone(whisper_benchmark.rss_mb())


class TestMissingCurlMessage(unittest.TestCase):
    def test_missing_curl_prints_clear_message(self):
        logs = []

        def missing_curl(*a, **k):
            raise FileNotFoundError("curl")

        llm = OllamaLLM(popen=missing_curl, log=logs.append)
        llm.start()
        self.assertEqual(llm.state, "off")
        self.assertTrue(any("curl program was not found" in m for m in logs))

        logs.clear()
        with self.assertRaises(FileNotFoundError):
            llm.ask("sys", "hi")
        self.assertEqual(llm.state, "off")
        self.assertTrue(any("curl program was not found" in m for m in logs))


class TestWindowsRuntimeHelpers(unittest.TestCase):
    def test_ensure_utf8_console_calls_reconfigure(self):
        calls = []

        class FakeStream:
            def reconfigure(self, **kw):
                calls.append(kw)

        platform_audio.ensure_utf8_console(stdout=FakeStream(), stderr=FakeStream())
        self.assertEqual(len(calls), 2)
        self.assertEqual(calls[0], {"encoding": "utf-8", "errors": "replace"})

    def test_open_video_capture_prefers_dshow_for_int_on_windows_and_falls_back(self):
        calls = []

        class FakeCap:
            def __init__(self, ok):
                self._ok = ok
                self.released = False

            def isOpened(self):
                return self._ok

            def release(self):
                self.released = True

        class FakeCV2:
            CAP_DSHOW = 700
            CAP_MSMF = 1400

            def VideoCapture(self, src, api=None):
                calls.append((src, api))
                return FakeCap(api != 700)

        # Fallback: first tries CAP_DSHOW (returns closed -> released), then default
        cap = platform_audio.open_video_capture(0, cv2_module=FakeCV2(), platform="win32", env={})
        self.assertTrue(cap.isOpened())
        self.assertEqual(calls, [(0, 700), (0, None)])

        # Strings (URLs / files) and non-Windows never get CAP_DSHOW
        calls.clear()
        platform_audio.open_video_capture("http://192.168.1.20:8080/video", cv2_module=FakeCV2(), platform="win32")
        platform_audio.open_video_capture(0, cv2_module=FakeCV2(), platform="darwin")
        self.assertEqual(calls, [("http://192.168.1.20:8080/video", None), (0, None)])

    def test_sounddevice_microphone_fallback_and_list(self):
        import speech_recognition as sr

        events = []

        class FakeRawStream:
            def __init__(self, **kw):
                events.append(("init", kw))

            def start(self):
                events.append(("start",))

            def read(self, frames):
                return b"\x01\x00" * frames, False

            def stop(self):
                events.append(("stop",))

            def close(self):
                events.append(("close",))

        class FakeSD:
            def query_devices(self, dev=None, kind=None):
                if kind == "input":
                    return {"name": "Laptop Mic", "default_samplerate": 48000.0, "max_input_channels": 2}
                return [
                    {"name": "Speakers", "max_input_channels": 0},
                    {"name": "Laptop Mic", "max_input_channels": 2},
                ]

            RawInputStream = FakeRawStream

        class NoPyAudioSR:
            AudioSource = sr.AudioSource

            class Microphone:
                @staticmethod
                def list_microphone_names():
                    raise AttributeError("no PyAudio")

                def __init__(self, *a, **kw):
                    raise AttributeError("no PyAudio")

        self.assertEqual(platform_audio.list_microphones(sr_module=NoPyAudioSR, sd_module=FakeSD()), ["Laptop Mic"])
        mic = platform_audio.open_microphone(sr_module=NoPyAudioSR, sd_module=FakeSD(), env={"SENSE_MIC_INDEX": "3"})
        self.assertIsInstance(mic, sr.AudioSource)
        self.assertEqual(mic.SAMPLE_RATE, 48000)
        with mic as src:
            self.assertEqual(src.stream.read(4), b"\x01\x00" * 4)
        self.assertIsNone(mic.stream)
        self.assertEqual(events[0][1]["device"], 3)
        self.assertEqual([e[0] for e in events], ["init", "start", "stop", "close"])

    def test_windows_vs_macos_guidance_strings(self):
        self.assertIn("Terminal", platform_audio.mic_guide_message("darwin"))
        self.assertIn("Windows Settings", platform_audio.mic_guide_message("win32"))
        self.assertIn("brew install tesseract", platform_audio.ocr_unavailable_reply("darwin"))
        self.assertNotIn("brew", platform_audio.ocr_unavailable_reply("win32"))
        self.assertNotIn("brew", platform_audio.ocr_missing_log("win32"))


if __name__ == "__main__":
    unittest.main()

