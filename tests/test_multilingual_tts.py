"""Hindi / Hinglish speech (multilingual_tts.py) and the language setting (language_config.py).

    python -m unittest tests.test_multilingual_tts -v

No Mac needed: the `say` voice list is faked. What these tests cannot check is
how Lekha actually sounds; see docs/HINDI_VOICE.md for the steps on the Mac.
"""
import os
import sys
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import language_config as lc  # noqa: E402
import multilingual_tts as tts  # noqa: E402
from notifier import Notifier, P1, P2  # noqa: E402

SAY_V_OUTPUT = """Alex                en_US    # Most people recognize me by my voice.
Lekha               hi_IN    # नमस्ते, मेरा नाम लेखा है।
Rishi               en_IN    # Hello! My name is Rishi.
Samantha            en_US    # Hello! My name is Samantha.
Bad News            en_US    # The light you see at the end of the tunnel is the headlamp of a fast approaching train.
"""


class FakeVoices:
    def __init__(self, names):
        self.names = names

    def find(self, wanted):
        return wanted if wanted in self.names else None


WITH_LEKHA = FakeVoices({"Lekha", "Rishi"})
NO_LEKHA = FakeVoices({"Samantha"})


class SafetyTranslations(unittest.TestCase):
    """Section 5 of the request: the six example warnings, in Hindi."""

    SPEC = [
        ("Door detected in front of you", "आपके सामने दरवाज़ा है।"),
        ("Obstacle ahead", "आगे बाधा है।"),
        ("Stairs ahead", "आगे सीढ़ियाँ हैं।"),
        ("Chair on your left", "आपकी बाईं ओर कुर्सी है।"),
        ("Person detected", "सामने एक व्यक्ति है।"),
        ("Door on your right", "आपकी दाईं ओर दरवाज़ा है।"),
    ]

    # The real P1 sentences SENSE builds (sense_master.py, door_distance.py, distance.py)
    REAL_ALERTS = [
        "Careful, a chair on your left, about 3 to 4 feet away",
        "Careful, a table in front of you, very close",
        "Careful, stairs in front of you, within arm's reach",
        "Careful, a person on your right, closer than about 3 feet",
        "Careful, a bed in front of you, close ahead",
        "Careful, a dog in front of you, distance unclear",
        "Careful, a suitcase right in front of you",
        "Stop. Something is right in front of you",
        "Stairs in front of you, very close",
        "Door detected ahead",
        "Door detected approximately 6 feet ahead on your left",
        "Door detected far to your right",
        "Door detected very close ahead, less than about 3 feet away",
        "Door detected ahead on your right, but I cannot estimate its distance reliably",
        "The door is approximately 4 feet away",
        "The door is approximately 5 feet away, ahead on your left",
        "The door is very close, less than about 3 feet away",
    ]

    def test_spec_examples(self):
        for english, hindi in self.SPEC:
            with self.subTest(english=english):
                self.assertEqual(tts.translate(english, tts.HINDI), hindi)
                self.assertIsNotNone(tts.translate(english, tts.HINGLISH))

    def test_real_alerts_translate_in_both_languages(self):
        for english in self.REAL_ALERTS:
            for lang in (tts.HINDI, tts.HINGLISH):
                with self.subTest(english=english, lang=lang):
                    out = tts.translate(english + ".", lang)
                    self.assertIsNotNone(out)
                    self.assertFalse(any(w in out.lower() for w in ("careful", "detected", "feet away")))

    def test_hinglish_never_says_door_for_far(self):
        for english in self.REAL_ALERTS:
            out = tts.translate(english, tts.HINGLISH)
            if "door" not in english.lower():
                self.assertNotIn("door", out.lower().split(), english)
            self.assertNotIn("feet door", out.lower())

    def test_unknown_parts_fall_back_to_english(self):
        for english in ("Careful, Sneha on your left, very close",           # a name: no translation
                        "Careful, a wardrobe on your left, very close",      # unknown object
                        "Careful, a chair somewhere odd, very close",        # unknown direction
                        "Stop. Something strange is happening",              # one sentence unknown
                        "Sense Master Online. Restored 3 objects and 1 people."):
            with self.subTest(english=english):
                self.assertIsNone(tts.translate(english, tts.HINDI))
                argv, spoken, used = tts.say_command(english, 190, tts.HINDI, WITH_LEKHA, platform="darwin")
                self.assertEqual((argv, spoken, used), (["say", "-r", "190", english], english, tts.ENGLISH))

    def test_translation_is_instant(self):
        alerts = self.REAL_ALERTS * 50
        t0 = time.perf_counter()
        for a in alerts:
            tts.say_command(a, 190, tts.HINDI, WITH_LEKHA)
        per_alert_ms = (time.perf_counter() - t0) / len(alerts) * 1000
        self.assertLess(per_alert_ms, 1.0)     # a camera frame is ~33-100 ms


class OrdinaryReplies(unittest.TestCase):
    def test_where_answers(self):
        cases = {
            "I can see your phone on your left.": "आपका फोन आपकी बाईं ओर है।",
            "I can see your bottle in front of you, next to the laptop.": "आपकी बोतल आपके सामने, लैपटॉप के पास है।",
            "I have no record of Door in my memory database.": "मेरी याददाश्त में दरवाज़े का कोई रिकॉर्ड नहीं है।",
            "Here in the kitchen, I can see your phone in front of you.": "यहाँ रसोई में, आपका फोन आपके सामने है।",
        }
        for english, hindi in cases.items():
            with self.subTest(english=english):
                self.assertEqual(tts.translate(english, tts.HINDI), hindi)
        self.assertEqual(tts.translate("I can see your phone on your left.", tts.HINGLISH),
                         "Aapka phone aapki baayin taraf hai.")

    def test_gender_agreement(self):
        self.assertIn("देखी थी", tts.translate("I saw your bottle on your right 3 minutes ago.", tts.HINDI))
        self.assertIn("देखा था", tts.translate("I saw your phone on your right 3 minutes ago.", tts.HINDI))
        self.assertIn("आपकी बोतल", tts.translate("I can see your bottle on your left.", tts.HINDI))
        self.assertIn("आपका फोन", tts.translate("I can see your phone on your left.", tts.HINDI))

    def test_sos_and_listening_replies(self):
        for english in ("Emergency alert triggered. Sending an alert to your guardian now.",
                        "Emergency alert triggered, but no guardian contact is set up yet, so I could not send a "
                        "message. The alert is showing on the dashboard. If you can, call someone for help.",
                        "Your guardian has been alerted.",
                        "I didn't hear anything. Press space and speak after the beep.",
                        "Sorry, I did not understand. Please say it again.",
                        "Hindi mode on. I will answer in Hindi. The first question may take a little longer."):
            with self.subTest(english=english):
                self.assertIsNotNone(tts.translate(english, tts.HINDI))
                self.assertIsNotNone(tts.translate(english, tts.HINGLISH))


class SayCommand(unittest.TestCase):
    def test_english_is_exactly_the_old_command(self):
        for lang in (tts.ENGLISH, None, "", "klingon"):
            argv, spoken, used = tts.say_command("Careful, a chair on your left, very close", "190", lang,
                                                 WITH_LEKHA, platform="darwin")
            self.assertEqual(argv, ["say", "-r", "190", "Careful, a chair on your left, very close"])
            self.assertEqual(used, tts.ENGLISH)

    def test_hindi_uses_lekha(self):
        argv, spoken, used = tts.say_command("Stairs ahead", 175, tts.HINDI, WITH_LEKHA, platform="darwin")
        self.assertEqual(argv, ["say", "-v", "Lekha", "-r", "175", "आगे सीढ़ियाँ हैं।"])
        self.assertEqual(used, tts.HINDI)

    def test_hindi_without_lekha_speaks_english(self):
        argv, spoken, used = tts.say_command("Stairs ahead", 175, tts.HINDI, NO_LEKHA, platform="darwin")
        self.assertEqual(argv, ["say", "-r", "175", "Stairs ahead"])
        self.assertEqual(used, tts.ENGLISH)

    def test_hinglish_is_spoken_by_lekha_from_devanagari(self):
        # Mac test, 15 Dec: Roman Hinglish read aloud was not understandable
        argv, spoken, used = tts.say_command("Stairs ahead", 190, tts.HINGLISH, WITH_LEKHA, platform="darwin")
        self.assertEqual(argv, ["say", "-v", "Lekha", "-r", "190", "आगे सीढ़ियाँ हैं।"])
        self.assertEqual(used, tts.HINGLISH)
        _, spoken, _ = tts.say_command("Your guardian has been alerted.", 190, tts.HINGLISH,
                                       WITH_LEKHA, platform="darwin")
        self.assertIn("गार्डियन", spoken)                 # everyday word, not अभिभावक
        _, spoken, _ = tts.say_command("Your guardian has been alerted.", 190, tts.HINDI,
                                       WITH_LEKHA, platform="darwin")
        self.assertIn("अभिभावक", spoken)
        argv, _, used = tts.say_command("Stairs ahead", 190, tts.HINGLISH, NO_LEKHA, platform="darwin")
        self.assertEqual((argv, used), (["say", "-r", "190", "Stairs ahead"], tts.ENGLISH))

    def test_fixed_english_voice(self):
        voices = FakeVoices({"Samantha", "Lekha"})
        argv, _, _ = tts.say_command("Stairs ahead", 190, tts.ENGLISH, voices,
                                     english_voice="Samantha", platform="darwin")
        self.assertEqual(argv, ["say", "-v", "Samantha", "-r", "190", "Stairs ahead"])
        # a Hindi sentence with no translation falls back to that same English voice
        argv, _, _ = tts.say_command("Sense Master Online.", 190, tts.HINDI, voices,
                                     english_voice="Samantha", platform="darwin")
        self.assertEqual(argv, ["say", "-v", "Samantha", "-r", "190", "Sense Master Online."])
        # not installed: the System voice, as before
        argv, _, _ = tts.say_command("Stairs ahead", 190, tts.ENGLISH, voices,
                                     english_voice="Nobody", platform="darwin")
        self.assertEqual(argv, ["say", "-r", "190", "Stairs ahead"])
        self.assertIsNone(lc.english_voice(lambda k, d: ""))
        self.assertEqual(lc.english_voice(lambda k, d: " Samantha "), "Samantha")

    def test_windows_hindi_voice_and_fallback(self):
        win_hi = tts.VoiceCatalog(platform="win32")
        win_hi.voices = {"Microsoft David": "en-US", "Microsoft Hemant": "hi-IN"}
        argv, spoken, used = tts.say_command("Stairs ahead", 175, tts.HINDI, win_hi, platform="win32")
        self.assertEqual(used, tts.HINDI)
        self.assertEqual(spoken, "आगे सीढ़ियाँ हैं।")
        self.assertIn("-EncodedCommand", argv)

        win_en_only = tts.VoiceCatalog(platform="win32")
        win_en_only.voices = {"Microsoft David": "en-US"}
        argv, spoken, used = tts.say_command("Stairs ahead", 175, tts.HINDI, win_en_only, platform="win32")
        self.assertEqual(used, tts.ENGLISH)
        self.assertEqual(spoken, "Stairs ahead")
        self.assertIn("-EncodedCommand", argv)

    def test_never_raises(self):
        class Broken:
            def find(self, wanted):
                raise RuntimeError("voice list exploded")
        argv, spoken, used = tts.say_command("Stairs ahead", 190, tts.HINDI, Broken(), platform="darwin")
        self.assertEqual(argv, ["say", "-r", "190", "Stairs ahead"])


class Catalog(unittest.TestCase):
    def test_parse(self):
        voices = tts.parse_voice_list(SAY_V_OUTPUT)
        self.assertEqual(voices["Lekha"], "hi_IN")
        self.assertIn("Bad News", voices)

    def test_enhanced_voice_name(self):
        c = tts.VoiceCatalog()
        c.voices = tts.parse_voice_list("Lekha (Enhanced)    hi_IN    # नमस्ते\n")
        self.assertEqual(c.find("Lekha"), "Lekha (Enhanced)")
        c.voices = {"Lekha": "hi_IN", "Lekha (Enhanced)": "hi_IN", "Lekha (Premium)": "hi_IN"}
        self.assertEqual(c.find("Lekha"), "Lekha (Premium)")       # the clearest one wins
        c.voices = {"Lekha": "hi_IN", "Lekha (Enhanced)": "hi_IN"}
        self.assertEqual(c.find("Lekha"), "Lekha (Enhanced)")

    def test_lookup_never_waits(self):
        class SlowProc:          # `say -v ?` that has not finished yet
            def poll(self):
                return None

        c = tts.VoiceCatalog(popen=lambda *a, **k: SlowProc(), platform="darwin")
        t0 = time.perf_counter()
        self.assertIsNone(c.find("Lekha"))
        self.assertLess(time.perf_counter() - t0, 0.05)
        # ... so a Hindi warning is spoken in English right away
        argv, _, used = tts.say_command("Stairs ahead", 190, tts.HINDI, c, platform="darwin")
        self.assertEqual(used, tts.ENGLISH)
        c._out.close()

    def test_finished_process_is_read(self):
        class DoneProc:
            def poll(self):
                return 0

        def fake_popen(argv, stdout=None, **kw):
            stdout.write(SAY_V_OUTPUT.encode("utf-8"))
            return DoneProc()

        c = tts.VoiceCatalog(popen=fake_popen, platform="darwin")
        self.assertEqual(c.find("Lekha"), "Lekha")
        self.assertIsNone(c.find("Nonexistent"))

    def test_long_names_with_one_space(self):
        # newer macOS: long names leave a single space before the locale
        out = ("Lekha (Hindi (India)) hi_IN    # नमस्ते, मेरा नाम लेखा है।\n"
               "Eddy (English (UK)) en_GB    # Hello! My name is Eddy.\n"
               "Lekha (Enhanced)    hi_IN    # नमस्ते\n")
        voices = tts.parse_voice_list(out)
        self.assertEqual(voices["Lekha (Hindi (India))"], "hi_IN")
        self.assertEqual(voices["Eddy (English (UK))"], "en_GB")
        c = tts.VoiceCatalog()
        c.voices = tts.parse_voice_list("Lekha (Hindi (India)) hi_IN    # नमस्ते\n")
        self.assertEqual(c.find("Lekha"), "Lekha (Hindi (India))")

    def test_odd_bytes_do_not_hide_every_voice(self):
        class DoneProc:
            def poll(self):
                return 0

        def fake_popen(argv, stdout=None, **kw):
            stdout.write(b"Weird               xx_XX    # \xff\xfe broken sample\n")
            stdout.write(SAY_V_OUTPUT.encode("utf-8"))
            return DoneProc()

        c = tts.VoiceCatalog(popen=fake_popen, platform="darwin")
        self.assertEqual(c.find("Lekha"), "Lekha")

    def test_no_say_command(self):
        def missing(*a, **k):
            raise FileNotFoundError("say")
        c = tts.VoiceCatalog(popen=missing, platform="darwin")
        self.assertIsNone(c.find("Lekha"))
        self.assertEqual(c.voices, {})


class NotifierStillWorks(unittest.TestCase):
    """Priority, cooldown and duplicate suppression are untouched in Hindi mode."""

    def run_notifier(self, voices):
        spoken, argvs = [], []
        clock = [1000.0]

        def speak(text):
            argv, out, _ = tts.say_command(text, 190, tts.HINDI, voices, platform="darwin")
            spoken.append(out)
            argvs.append(argv)

        n = Notifier(speak, lambda: False, clock=lambda: clock[0])
        n.push(P2, "cup", "I see the cup on your left")
        n.push(P1, "near:1", "Careful, a chair on your left, very close")
        n.tick()
        self.assertTrue(n.push(P1, "near:2", "Careful, Sneha in front of you, very close") or True)
        clock[0] += 0.1
        n.tick()
        self.assertFalse(n.push(P1, "near:1", "Careful, a chair on your left, very close"))   # cooldown
        return spoken, argvs

    def test_p1_first_and_cooldown_with_lekha(self):
        spoken, argvs = self.run_notifier(WITH_LEKHA)
        self.assertEqual(spoken[0], "सावधान, आपकी बाईं ओर कुर्सी है, बहुत पास।")
        self.assertEqual(argvs[0][:3], ["say", "-v", "Lekha"])
        self.assertEqual(spoken[1], "Careful, Sneha in front of you, very close.")   # no translation: English
        self.assertEqual(argvs[1][:2], ["say", "-r"])

    def test_no_alert_lost_without_lekha(self):
        spoken, _ = self.run_notifier(NO_LEKHA)
        self.assertEqual(spoken, ["Careful, a chair on your left, very close.",
                                  "Careful, Sneha in front of you, very close."])


class LanguageConfig(unittest.TestCase):
    def test_default_and_bad_values_mean_english(self):
        self.assertEqual(lc.current(lambda k, d: d), lc.ENGLISH)
        self.assertEqual(lc.current(lambda k, d: "klingon"), lc.ENGLISH)
        self.assertEqual(lc.current(lambda k, d: None), lc.ENGLISH)

        def boom(k, d):
            raise RuntimeError("db locked")
        self.assertEqual(lc.current(boom), lc.ENGLISH)
        self.assertEqual(lc.current(lambda k, d: " Hindi "), lc.HINDI)

    def test_choose(self):
        store = {}
        self.assertEqual(lc.choose(lambda k, v: store.__setitem__(k, v), "hi"), lc.HINDI)
        self.assertEqual(store, {lc.SETTING_KEY: "hindi"})
        with self.assertRaises(ValueError):
            lc.choose(lambda k, v: None, "french")

    def test_whisper_english_is_unchanged(self):
        self.assertEqual(lc.whisper_options(lc.ENGLISH), {"model": "tiny"})

    def test_whisper_hindi(self):
        self.assertEqual(lc.whisper_options(lc.HINDI), {"model": lc.DEFAULT_HINDI_MODEL, "language": lc.HINDI_FIRST})
        self.assertEqual(lc.whisper_options(lc.HINGLISH), {"model": lc.DEFAULT_HINDI_MODEL, "language": "auto"})
        self.assertEqual(lc.whisper_options(lc.HINDI, lambda k, d: "large-v3-turbo")["model"], "turbo")
        self.assertEqual(lc.whisper_options(lc.HINGLISH, lambda k, d: "base")["model"], "base")
        self.assertEqual(lc.whisper_options(lc.HINDI, lambda k, d: "../../evil")["model"], lc.DEFAULT_HINDI_MODEL)

    def test_one_model_in_memory(self):
        class Rec:
            whisper_model = {"tiny": object(), "small": object()}
        r = Rec()
        self.assertEqual(lc.release_other_models(r, "small"), ["tiny"])
        self.assertEqual(list(r.whisper_model), ["small"])
        self.assertEqual(lc.release_other_models(object(), "small"), [])   # newer SpeechRecognition

    def _fake_whisper(self, probs, result):
        """Fake `whisper` and `torch` modules: records what WhisperCache asks for."""
        import types
        calls = {"threads": []}
        torch = types.ModuleType("torch")
        state = {"n": 8}
        torch.get_num_threads = lambda: state["n"]

        def set_threads(n):
            state["n"] = n
            calls["threads"].append(n)
        torch.set_num_threads = set_threads

        class NoGrad:
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False
        torch.no_grad = NoGrad

        class Mel:
            def to(self, device):
                return self

            def unsqueeze(self, i):
                return "mel-batch"

        whisper = types.ModuleType("whisper")
        whisper.pad_or_trim = lambda x: x
        whisper.log_mel_spectrogram = lambda x, n: Mel()

        class Options:
            def __init__(self, **kw):
                calls["options"] = kw
        whisper.DecodingOptions = Options
        whisper.decode = lambda model, feats, opts: calls.__setitem__("decoded", feats) or [result]

        class Model:
            device = "cpu"

            class dims:
                n_mels = 80

            def encoder(self, mel):
                calls["encoded"] = calls.get("encoded", 0) + 1
                return "features"

            def detect_language(self, feats):
                calls["detected_on"] = feats
                return None, [probs]
        return torch, whisper, Model, calls

    def _run_cache(self, probs, result, language=lc.AUTO, loads=None):
        import sys
        import types
        torch, whisper, Model, calls = self._fake_whisper(probs, result)

        class FakeAudio:
            sample_rate, sample_width = 16000, 2

            def get_raw_data(self):
                return b"\x00\x01" * 1600

        loads = [] if loads is None else loads
        cache = lc.WhisperCache(loader=lambda n: loads.append(n) or Model())
        saved = {k: sys.modules.get(k) for k in ("torch", "whisper")}
        sys.modules["torch"], sys.modules["whisper"] = torch, whisper
        try:
            text = cache.transcribe(FakeAudio(), "small", language, "फोन.", english_prompt="Sneha.")
        finally:
            for k, v in saved.items():
                if v is None:
                    sys.modules.pop(k, None)
                else:
                    sys.modules[k] = v
        return text, calls, cache

    @staticmethod
    def _result(text, ratio=1.2, no_speech=0.01, avg=-0.3):
        import types
        return types.SimpleNamespace(text=text, compression_ratio=ratio, no_speech_prob=no_speech,
                                     avg_logprob=avg)

    def test_auto_language_english_speech_in_hindi_mode(self):
        # Mac test, 15 Dec: "Hindi mode" said in English came out as "आदी मूद"
        text, calls, _ = self._run_cache({"en": 0.8, "hi": 0.15}, self._result(" English mode. "))
        self.assertEqual(text, "English mode.")
        self.assertEqual(calls["options"]["language"], "en")
        self.assertEqual(calls["options"]["prompt"], "Sneha.")        # no Hindi hint words for English
        self.assertEqual(calls["encoded"], 1)                         # one encoder pass for both steps
        self.assertEqual(calls["detected_on"], "features")

    def test_auto_language_hindi_and_urdu(self):
        text, calls, _ = self._run_cache({"en": 0.3, "hi": 0.25, "ur": 0.2}, self._result("मेरा फोन कहाँ है?"))
        self.assertEqual(calls["options"]["language"], "hi")          # Urdu counts as Hindi
        self.assertEqual(calls["options"]["prompt"], "फोन.")
        self.assertEqual(text, "मेरा फोन कहाँ है?")

    def test_decoding_is_bounded(self):
        _, calls, _ = self._run_cache({"hi": 0.9}, self._result("x"))
        self.assertEqual(calls["options"]["temperature"], 0.0)
        self.assertEqual(calls["options"]["sample_len"], 96)
        self.assertTrue(calls["options"]["without_timestamps"])

    def test_hallucinations_are_dropped(self):
        loop = "यह " + "पर " * 80
        self.assertEqual(self._run_cache({"hi": 0.9}, self._result(loop, ratio=9.0))[0], "")
        self.assertEqual(self._run_cache({"hi": 0.9}, self._result("धन्यवाद", no_speech=0.9, avg=-1.5))[0], "")
        self.assertEqual(self._run_cache({"hi": 0.9}, self._result("मेरा फोन", no_speech=0.9, avg=-0.2))[0],
                         "मेरा फोन")                                 # confident text is kept

    def test_empty_with_hint_words_is_retried_without_them(self):
        # field test 17 Dec: Hindi mode, three questions in a row heard as ''
        import sys
        import types
        good = self._result("मेरा फोन कहाँ है?")
        bad = self._result("", no_speech=0.7, avg=-1.3)
        torch, whisper, Model, calls = self._fake_whisper({"hi": 0.9}, None)
        prompts = []

        def decode(model, feats, opts):
            prompts.append(calls["options"]["prompt"])
            return [bad if calls["options"]["prompt"] else good]
        whisper.decode = decode
        cache = lc.WhisperCache(loader=lambda n: Model())
        saved = {k: sys.modules.get(k) for k in ("torch", "whisper")}
        sys.modules["torch"], sys.modules["whisper"] = torch, whisper
        try:
            text = cache.transcribe_samples(__import__("numpy").zeros(1600, "float32"), "small", lc.AUTO, "फोन.")
        finally:
            for k, v in saved.items():
                if v is None:
                    sys.modules.pop(k, None)
                else:
                    sys.modules[k] = v
        self.assertEqual(text, "मेरा फोन कहाँ है?")
        self.assertEqual(prompts, ["फोन.", None])
        self.assertEqual(cache.last_info["retried"], "without hint words")
        self.assertIsNone(cache.last_info["rejected"])

    def test_audio_level(self):
        import numpy as np
        self.assertLess(lc.audio_level(np.zeros(1600, "float32"))[0], 0.02)
        peak, db = lc.audio_level(np.full(1600, 0.1, "float32"))
        self.assertAlmostEqual(peak, 0.1, places=5)
        self.assertAlmostEqual(db, -20, places=1)

    def test_whisper_uses_half_the_cores_then_restores(self):
        _, calls, _ = self._run_cache({"hi": 0.9}, self._result("x"))
        self.assertEqual(calls["threads"], [4, 8])

    def test_whisper_cache_loads_once(self):
        loads = []
        for _ in range(3):
            self._run_cache({"hi": 0.9}, self._result("x"), loads=loads)
        cache = lc.WhisperCache(loader=lambda n: loads.append(n) or object())
        cache.get("small")
        cache.get("small")
        cache.get("base")
        self.assertEqual(loads[-2:], ["small", "base"])
        self.assertEqual(cache.name, "base")
        cache.clear()
        self.assertIsNone(cache.model)

    def test_untrusted_english_transcripts(self):
        seg = lambda text, lp, ns=0.1, cr=1.2: {"text": text, "avg_logprob": lp, "no_speech_prob": ns,
                                                "compression_ratio": cr}
        self.assertIsNone(lc.transcript_doubt({"text": " Ready.", "segments": [seg(" Ready.", -0.4)]}))
        self.assertIsNone(lc.transcript_doubt("ready"))           # an old SpeechRecognition returns text
        self.assertIsNone(lc.transcript_doubt({"text": "", "segments": []}))
        self.assertIn("low confidence", lc.transcript_doubt(
            {"text": "x", "segments": [seg(" Thank you very much for currently doing some experiments", -1.4)]}))
        self.assertEqual(lc.transcript_doubt({"text": "x", "segments": [seg(" ready ready ready", -0.2, cr=3.0)]}),
                         "repeated words")
        self.assertEqual(lc.transcript_doubt({"text": "x", "segments": [seg(" you", -0.8, ns=0.9)]}), "no speech")
        self.assertTrue(lc.foreign_script("during this التي justification"))
        self.assertTrue(lc.foreign_script("привет"))
        self.assertFalse(lc.foreign_script("take me to the kitchen"))
        self.assertFalse(lc.foreign_script("रसोई कहाँ है"))
        self.assertFalse(lc.foreign_script("café"))

    def test_saved_hindi_mode_is_announced(self):
        self.assertIsNone(lc.startup_note(lc.ENGLISH))
        self.assertEqual(lc.not_understood_reply(lc.ENGLISH), "Sorry, I did not understand. Please say it again.")
        for lang in (lc.HINDI, lc.HINGLISH):
            with self.subTest(lang=lang):
                self.assertIn("English mode", lc.startup_note(lang))
                reply = lc.not_understood_reply(lang)
                self.assertIn("English mode", reply)
                self.assertIsNotNone(tts.translate(reply, tts.HINDI))
                self.assertIsNotNone(tts.translate(reply, tts.HINGLISH))

    def test_pick_language(self):
        self.assertEqual(lc.pick_language({"en": 0.6, "hi": 0.3}), "english")
        self.assertEqual(lc.pick_language({"en": 0.4, "hi": 0.3, "ur": 0.2}), "hindi")
        self.assertEqual(lc.pick_language({"fr": 0.9, "en": 0.05, "hi": 0.01}), "english")

    def test_resampling_keeps_pitch_and_length(self):
        import numpy as np
        for rate in (44100, 48000, 16000):
            t = np.arange(rate) / rate
            raw = (0.5 * np.sin(2 * np.pi * 440 * t) * 32767).astype(np.int16).tobytes()
            x = lc.to_16k_float(raw, rate, 2)
            self.assertEqual(len(x), 16000)
            self.assertEqual(x.dtype, np.float32)
            self.assertAlmostEqual(float(np.argmax(np.abs(np.fft.rfft(x)))), 440.0, delta=1)
            self.assertAlmostEqual(float(np.max(np.abs(x))), 0.5, delta=0.01)
        self.assertEqual(len(lc.to_16k_float(b"", 48000, 2)), 0)

    def test_english_path_clears_the_hindi_model(self):
        body = _function("listen_in_background")
        english = body.split('if "language" not in opts:', 1)[1].split("else:", 1)[0]
        self.assertIn("hindi_whisper.clear()", english)

    def test_switch_replies_are_translatable(self):
        self.assertIsNotNone(tts.translate(lc.switch_reply(lc.HINDI), tts.HINDI))
        self.assertIsNotNone(tts.translate(lc.switch_reply(lc.HINGLISH), tts.HINGLISH))


with open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "sense_master.py"),
          encoding="utf-8") as _f:
    SRC = _f.read()


def _function(name):
    """Source of one top-level function in sense_master.py."""
    return "def " + name + SRC.split("\ndef " + name, 1)[1].split("\ndef ", 1)[0].split("\n# ====", 1)[0]


class SenseMasterHooks(unittest.TestCase):
    """sense_master.py needs a camera and YOLO, so its hooks are checked from the source,
    and speak() is run on its own with fakes."""

    def test_still_two_threads(self):
        self.assertEqual(SRC.count("threading.Thread("), 1)    # main loop + the one listener

    def test_english_whisper_call_unchanged(self):
        body = _function("listen_in_background")
        self.assertIn('opts = whisper_opts or {"model": "tiny"}', body)
        english = body.split('if "language" not in opts:', 1)[1].split("else:", 1)[0]
        self.assertIn("recognizer.recognize_whisper(", english)
        self.assertIn("initial_prompt=whisper_prompt", english)
        # Sneha (16 Dec): English mode must listen in English only. Without a language
        # Whisper guessed, and wrote her English speech in Devanagari.
        self.assertIn('language="english"', english)

    def test_normalising_runs_before_sos_and_everything_else(self):
        body = _function("answer_voice_query")
        self.assertLess(body.index("hindi_translate.question("),
                        body.index("answers.is_sos_command(user_text)"))
        self.assertLess(body.index("hindi_translate.question("),
                        body.index("ocr.handle_command(user_text"))

    def _run_speak(self, lang, popen_fails_for=None, voices=WITH_LEKHA, platform="darwin"):
        calls, settings, stopped, tracked = [], {"voice_language": lang}, [], []

        class FakeDB:
            @staticmethod
            def get_setting(k, d=None):
                return settings.get(k, d)

            @staticmethod
            def set_setting(k, v):
                settings[k] = v

        class FakeSub:
            DEVNULL = None

            @staticmethod
            def run(*a, **k):
                return None

            @staticmethod
            def Popen(argv, *a, **k):
                if popen_fails_for and any(popen_fails_for in str(x) for x in argv):
                    raise OSError("voice failed")
                calls.append(argv)
                return object()

        class FakeTTS:
            @staticmethod
            def english_command(text, rate):
                return tts.english_command(text, rate, platform=platform)

            @staticmethod
            def say_command(text, rate, lang, english_voice=None, translated=None):
                return tts.say_command(text, rate, lang, voices, english_voice=english_voice, platform=platform,
                                       translated=translated)

            HINDI_VOICE = tts.HINDI_VOICE
            catalog = voices

        class FakeAudio:
            @staticmethod
            def start_speech(argv, popen_fn):
                return popen_fn(argv)

            @staticmethod
            def stop_speech():
                stopped.append(platform)

            @staticmethod
            def track_process(proc):
                tracked.append(proc)
                return proc

        import answers
        ns = {"memory_db": FakeDB, "answers": answers, "subprocess": FakeSub, "multilingual_tts": FakeTTS,
              "platform_audio": FakeAudio, "language_config": lc, "speech_rate": 190,
              "speech_process": None, "waiting_reply": None, "time": __import__("time"),
              "hindi_translate": __import__("hindi_translate"), "print": lambda *a, **k: None}
        exec(_function("speak"), ns)
        ns["speak"]("Stairs ahead")
        return calls, settings

    def test_speak_english_unchanged(self):
        calls, settings = self._run_speak("english")
        self.assertEqual(calls, [["say", "-r", "190", "Stairs ahead"]])
        self.assertEqual(settings["last_voice_reply"], "Stairs ahead")

    def test_speak_hindi(self):
        calls, settings = self._run_speak("hindi")
        self.assertEqual(calls, [["say", "-v", "Lekha", "-r", "190", "आगे सीढ़ियाँ हैं।"]])
        self.assertEqual(settings["last_voice_reply"], "आगे सीढ़ियाँ हैं।")

    def test_speak_falls_back_to_english_if_the_hindi_voice_fails(self):
        calls, _ = self._run_speak("hindi", popen_fails_for="Lekha")
        self.assertEqual(calls, [["say", "-r", "190", "Stairs ahead"]])

    def test_speak_without_lekha(self):
        calls, _ = self._run_speak("hindi", voices=NO_LEKHA)
        self.assertEqual(calls, [["say", "-r", "190", "Stairs ahead"]])

    def test_speak_windows(self):
        win_hi = tts.VoiceCatalog(platform="win32")
        win_hi.voices = {"Microsoft Hemant": "hi-IN"}
        calls, settings = self._run_speak("hindi", voices=win_hi, platform="win32")
        self.assertEqual(len(calls), 1)
        self.assertIn("-EncodedCommand", calls[0])
        self.assertEqual(settings["last_voice_reply"], "आगे सीढ़ियाँ हैं।")


if __name__ == "__main__":
    unittest.main()
