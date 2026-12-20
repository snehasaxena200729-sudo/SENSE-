"""Hindi mode, field test 20 Dec: 'मेरा फ़ोन कहाँ है' was written 'Mirror phone, card,
hey', and 'English mood' did not switch back. Bigger model (large-v3-turbo on the
Mac GPU via MLX, CPU fallback 'small'), Hindi-first language choice, misheard
mode words."""
import sys
import types
import unittest

import numpy as np

import language_config as lc
import multilingual_commands as mc


class LanguageChoice(unittest.TestCase):
    def test_hindi_mode_leans_to_hindi(self):
        # the field-test case: Whisper thought English a little likelier
        self.assertEqual(lc.pick_language({"en": 0.55, "hi": 0.4}, hindi_first=True), "hindi")
        self.assertEqual(lc.pick_language({"en": 0.7, "hi": 0.2}, hindi_first=True), "hindi")
        # "English mode" said clearly in English still works in Hindi mode
        self.assertEqual(lc.pick_language({"en": 0.9, "hi": 0.05}, hindi_first=True), "english")
        self.assertEqual(lc.pick_language({"en": 0.8, "hi": 0.15}, hindi_first=True), "english")

    def test_hinglish_and_old_behaviour_unchanged(self):
        self.assertEqual(lc.pick_language({"en": 0.55, "hi": 0.4}), "english")
        self.assertEqual(lc.whisper_options(lc.HINGLISH)["language"], lc.AUTO)
        self.assertEqual(lc.whisper_options(lc.ENGLISH), {"model": "tiny"})

    def test_hindi_mode_options(self):
        self.assertEqual(lc.whisper_options(lc.HINDI, lambda k, d: d),
                         {"model": "turbo", "language": lc.HINDI_FIRST})
        self.assertEqual(lc.whisper_options(lc.HINDI, lambda k, d: "base")["model"], "base")   # her saved choice


class ModelChoice(unittest.TestCase):
    def test_big_models_only_on_mlx(self):
        self.assertEqual(lc.runnable_model("turbo", True), ("turbo", "mlx"))
        self.assertEqual(lc.runnable_model("turbo", False), ("small", "torch"))
        self.assertEqual(lc.runnable_model("medium", False), ("small", "torch"))
        self.assertEqual(lc.runnable_model("base", True), ("base", "torch"))      # unchanged

    def test_not_downloaded_uses_the_cpu_model_meanwhile(self):
        from unittest import mock
        cache = lc.WhisperCache()
        cache.mlx_ok = True
        with mock.patch.object(lc, "mlx_downloaded", return_value=False):
            self.assertEqual(cache.backend_for("turbo"), ("small", "torch"))
        with mock.patch.object(lc, "mlx_downloaded", return_value=True):
            self.assertEqual(cache.backend_for("turbo"), ("turbo", "mlx"))

    def test_mlx_off_switch_and_platform(self):
        self.assertFalse(lc.mlx_usable({lc.BACKEND_ENV: "torch"}))
        if sys.platform != "darwin":
            self.assertFalse(lc.mlx_usable({}))


def fake_mlx(probs, text, calls, fail=False):
    """Fake mlx / mlx_whisper modules shaped like mlx-whisper 0.4."""
    mx = types.ModuleType("mlx.core")
    mx.float16 = "f16"
    mlx = types.ModuleType("mlx")
    mlx.core = mx

    class Mel:
        def __getitem__(self, k):
            return self

        def astype(self, t):
            calls["dtype"] = t
            return self

    audio = types.ModuleType("mlx_whisper.audio")
    audio.pad_or_trim = lambda x: x
    audio.log_mel_spectrogram = lambda x, n_mels: Mel()
    decoding = types.ModuleType("mlx_whisper.decoding")

    class Options:
        def __init__(self, **kw):
            calls.setdefault("options", []).append(kw)
    decoding.DecodingOptions = Options
    decoding.detect_language = lambda model, feats: (None, [probs])

    def decode(model, feats, opts):
        if fail:
            raise RuntimeError("no weights")
        return [types.SimpleNamespace(text=text, compression_ratio=1.1, no_speech_prob=0.01, avg_logprob=-0.2)]
    decoding.decode = decode

    class Model:
        dims = types.SimpleNamespace(n_mels=128)

        def encoder(self, mel):
            calls["encoded"] = calls.get("encoded", 0) + 1
            return "features"
    pkg = types.ModuleType("mlx_whisper")
    pkg.audio, pkg.decoding = audio, decoding
    return {"mlx": mlx, "mlx.core": mx, "mlx_whisper": pkg, "mlx_whisper.audio": audio,
            "mlx_whisper.decoding": decoding}, Model


class MlxPath(unittest.TestCase):
    def run_mlx(self, probs, text, language=lc.HINDI_FIRST, fail=False):
        calls, loads = {}, []
        mods, Model = fake_mlx(probs, text, calls, fail)
        cache = lc.WhisperCache(loader=lambda n: loads.append(n) or Model())
        cache.mlx_ok = True
        saved = {k: sys.modules.get(k) for k in mods}
        sys.modules.update(mods)
        try:
            out = cache.transcribe_samples(np.zeros(1600, np.float32), "turbo", language, "फोन.", "Sneha.")
        finally:
            for k, v in saved.items():
                if v is None:
                    sys.modules.pop(k, None)
                else:
                    sys.modules[k] = v
        return out, calls, loads, cache

    def test_hindi_question_on_turbo(self):
        out, calls, loads, cache = self.run_mlx({"en": 0.55, "hi": 0.4}, "मेरा फ़ोन कहाँ है?")
        self.assertEqual(out, "मेरा फ़ोन कहाँ है?")
        self.assertEqual(loads, ["turbo"])
        self.assertEqual(calls["encoded"], 1)                      # one encoder pass
        opts = calls["options"][0]
        self.assertEqual((opts["language"], opts["prompt"], opts["fp16"], opts["temperature"]),
                         ("hi", "फोन.", True, 0.0))
        self.assertEqual(cache.last_info["model"], "turbo (MLX)")

    def test_clear_english_command_in_hindi_mode(self):
        out, calls, _, _ = self.run_mlx({"en": 0.92, "hi": 0.03}, " English mode. ")
        self.assertEqual(out, "English mode.")
        self.assertEqual(calls["options"][0]["language"], "en")

    def test_mlx_failure_switches_to_the_cpu_model(self):
        calls = {}
        mods, Model = fake_mlx({"hi": 0.9}, "x", calls, fail=True)
        mods["torch"] = None                 # stop at the CPU path: it is tested elsewhere
        cache = lc.WhisperCache(loader=lambda n: Model())
        cache.mlx_ok = True
        saved = {k: sys.modules.get(k) for k in mods}
        sys.modules.update(mods)
        try:
            with self.assertRaises(ImportError):
                cache.transcribe_samples(np.zeros(1600, np.float32), "turbo", lc.HINDI_FIRST)
        finally:
            for k, v in saved.items():
                if v is None:
                    sys.modules.pop(k, None)
                else:
                    sys.modules[k] = v
        self.assertFalse(cache.mlx_ok)
        self.assertEqual(cache.backend_for("turbo"), ("small", "torch"))

    def test_warm_loads_once(self):
        loads = []
        cache = lc.WhisperCache(loader=lambda n: loads.append(n) or object())
        cache.mlx_ok = True
        self.assertEqual(cache.warm("turbo"), ("turbo", "mlx"))
        cache.warm("turbo")
        self.assertEqual(loads, ["turbo"])
        broken = lc.WhisperCache(loader=lambda n: 1 / 0)
        self.assertIsNone(broken.warm("small"))                  # never raises


class MisheardModeWords(unittest.TestCase):
    def test_switches(self):
        for text, lang in [("English mood.", "english"), ("english mood", "english"),
                           ("Turn on English mode.", "english"), ("इंग्लिश मूड", "english"),
                           ("inglish mode", "english"), ("Hindi mood", "hindi"), ("hindi mode", "hindi")]:
            self.assertEqual(mc.detect_mode_switch(text), lang, text)

    def test_not_switches(self):
        for text in ("I am in a good mood", "where is my english book", "mode", "what mood are you in",
                     "Mirror phone, card, hey."):
            self.assertIsNone(mc.detect_mode_switch(text), text)


if __name__ == "__main__":
    unittest.main()
