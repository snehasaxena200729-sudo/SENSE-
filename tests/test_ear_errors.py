"""ear_errors.py: a broken microphone gets a clear message, not "trouble hearing" forever.

The real listen_in_background() is run from sense_master.py's source with fakes for
the microphone and Whisper (sense_master itself needs a camera and YOLO to import).
"""

import os
import queue
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import ear_errors  # noqa: E402
import multilingual_tts as tts  # noqa: E402
from ear_errors import EarErrors  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
with open(os.path.join(ROOT, "sense_master.py"), encoding="utf-8") as _f:
    SRC = _f.read()


def _function(name):
    """Source of one top-level function, stopping at the next top-level line."""
    lines = ("def " + name + SRC.split("\ndef " + name, 1)[1]).split("\n")
    body = [lines[0]]
    for line in lines[1:]:
        if line and not line[0].isspace():
            break
        body.append(line)
    return "\n".join(body)


class Logic(unittest.TestCase):
    def test_first_mic_failure_then_guidance(self):
        e = EarErrors()
        self.assertEqual(e.sentence("mic", OSError("no device")), ear_errors.MIC_FAIL)
        self.assertEqual(e.sentence("mic", OSError("no device")), ear_errors.MIC_GUIDE)
        self.assertEqual(e.sentence("mic", OSError("no device")), ear_errors.MIC_GUIDE)

    def test_a_good_recording_resets(self):
        e = EarErrors()
        e.sentence("mic", OSError())
        e.ok()
        self.assertEqual(e.sentence("mic", OSError()), ear_errors.MIC_FAIL)

    def test_transcription_failure_is_not_a_mic_problem(self):
        e = EarErrors()
        for _ in range(5):
            self.assertEqual(e.sentence("transcribe", RuntimeError()), ear_errors.TRANSCRIBE_FAIL)
        self.assertEqual(e.sentence("mic", OSError()), ear_errors.MIC_FAIL)

    def test_never_raises_on_odd_errors(self):
        class Bad(Exception):
            def __str__(self):
                raise ValueError("bad str")
        self.assertEqual(EarErrors().sentence("mic", Bad()), ear_errors.MIC_FAIL)

    def test_all_sentences_speak_in_hindi_and_hinglish(self):
        for s in (ear_errors.TRANSCRIBE_FAIL, ear_errors.MIC_FAIL, ear_errors.MIC_GUIDE):
            self.assertIsNotNone(tts.translate(s, tts.HINDI), s)
            self.assertIsNotNone(tts.translate(s, tts.HINGLISH), s)


class WaitTimeoutError(Exception):
    pass


class FakeSR:
    WaitTimeoutError = WaitTimeoutError

    def __init__(self, mic_error=None):
        self.mic_error = mic_error

    def Microphone(self):  # noqa: N802 - mirrors speech_recognition
        err = self.mic_error

        class Mic:
            def __enter__(self):
                if err:
                    raise err
                return self

            def __exit__(self, *a):
                return False
        return Mic()


class FakeRecognizer:
    def __init__(self, listen=None, whisper=None):
        self._listen, self._whisper = listen, whisper

    def listen(self, source, **kw):
        if self._listen:
            raise self._listen
        return b"audio"

    def recognize_whisper(self, audio, **kw):
        if self._whisper:
            raise self._whisper
        return "where is my phone"


class Nothing:
    def __getattr__(self, name):
        return lambda *a, **k: None


class FakeLanguageConfig(Nothing):
    """The real transcript checks (pure functions), nothing else."""
    TRANSCRIBE_OPTIONS = {}

    def __init__(self):
        import language_config
        self.transcript_doubt = language_config.transcript_doubt
        self.foreign_script = language_config.foreign_script


class RealListener(unittest.TestCase):
    """listen_in_background() from sense_master.py, run with fakes."""

    def run_listener(self, sr, recognizer, ears):
        q = queue.Queue()
        ns = {
            "sr": sr, "recognizer": recognizer, "ear_errors": ears, "voice_queue": q,
            "time": __import__("time"), "os": os, "print": lambda *a, **k: None,
            "subprocess": Nothing(), "platform_audio": Nothing(), "EARCON": "/no/such/earcon", "speech_rate": 180,
            "LISTEN_START_TIMEOUT_S": 1, "LISTEN_MAX_PHRASE_S": 1, "whisper_prompt": "",
            "language_config": FakeLanguageConfig(), "hindi_whisper": Nothing(),
            "WHISPER_JUNK": set(), "multilingual_commands": type("M", (), {"is_junk": staticmethod(lambda t: False)}),
            "is_listening": False, "answers": __import__("answers"), "hindi_translate": Nothing(),
        }
        exec(_function("listen_in_background"), ns)  # noqa: S102 - our own source
        ns["listen_in_background"]()
        self.assertFalse(ns["is_listening"])
        return q.get_nowait()

    def test_mic_cannot_open_twice_gives_guidance(self):
        ears = EarErrors()
        sr = FakeSR(mic_error=OSError("No Default Input Device Available"))
        self.assertEqual(self.run_listener(sr, FakeRecognizer(), ears), ("error", ear_errors.MIC_FAIL))
        self.assertEqual(self.run_listener(sr, FakeRecognizer(), ears), ("error", ear_errors.MIC_GUIDE))
        # mic plugged back in: the question goes through and the count resets
        self.assertEqual(self.run_listener(FakeSR(), FakeRecognizer(), ears), ("text", "where is my phone"))
        self.assertEqual(ears.mic_failures, 0)

    def test_made_up_sentence_is_not_answered(self):
        """Mac, 18 Dec: "ready" came back as a long, low-confidence made-up sentence."""
        class Unsure(FakeRecognizer):
            def __init__(self, text, logprob):
                super().__init__()
                self.text, self.logprob = text, logprob

            def recognize_whisper(self, audio, **kw):
                assert kw.get("show_dict") is True and kw.get("language") == "english"
                return {"text": self.text, "segments": [{"text": self.text, "avg_logprob": self.logprob,
                                                         "no_speech_prob": 0.2, "compression_ratio": 1.3}]}
        self.assertEqual(self.run_listener(FakeSR(), Unsure(" Ready.", -0.3), EarErrors()), ("text", "Ready."))
        self.assertEqual(self.run_listener(FakeSR(), Unsure(" Thank you very much for currently doing", -1.5),
                                           EarErrors()), ("unclear", "Thank you very much for currently doing"))
        self.assertEqual(self.run_listener(FakeSR(), Unsure(" during this التي justification", -0.5),
                                           EarErrors()), ("unclear", "during this التي justification"))
        # an emergency is always passed on, however unsure Whisper is
        self.assertEqual(self.run_listener(FakeSR(), Unsure(" Help me!", -1.5), EarErrors()), ("text", "Help me!"))

    def test_recording_error_counts_as_mic(self):
        ears = EarErrors()
        msg = self.run_listener(FakeSR(), FakeRecognizer(listen=OSError("Input overflowed")), ears)
        self.assertEqual(msg, ("error", ear_errors.MIC_FAIL))

    def test_whisper_error_is_not_blamed_on_the_mic(self):
        ears = EarErrors()
        for _ in range(3):
            msg = self.run_listener(FakeSR(), FakeRecognizer(whisper=RuntimeError("model")), ears)
            self.assertEqual(msg, ("error", ear_errors.TRANSCRIBE_FAIL))
        self.assertEqual(ears.mic_failures, 0)

    def test_silence_still_says_press_space(self):
        msg = self.run_listener(FakeSR(), FakeRecognizer(listen=WaitTimeoutError()), EarErrors())
        self.assertEqual(msg[0], "error")
        self.assertIn("didn't hear anything", msg[1])


if __name__ == "__main__":
    unittest.main()
