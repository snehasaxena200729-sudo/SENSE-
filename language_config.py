"""
language_config.py - Which language SENSE speaks and listens in

One setting in the existing SQLite settings table:

    voice_language = english | hindi | hinglish     (default: english)

It can be changed three ways, and all three write the same key:
  * by voice:      "hindi mode", "hinglish mode", "english mode", "हिंदी मोड"
  * on the dashboard: Settings -> Speech -> Language
  * by command line: python -m language_config set hindi

English voice: by default SENSE uses the Mac's System voice, exactly as before.
`python -m language_config english-voice Samantha` fixes it (any name from
`say -v '?'`), so changing the System voice in macOS settings does not change
SENSE; `python -m language_config english-voice` (no name) goes back to default.

SENSE reads the key each time it speaks, the same way it already reads the
dashboard's speech speed, so a dashboard change is used from the next sentence.
Nothing switches language on its own: Hindi answers only after the user (or
guardian) chooses Hindi, so replies never change language unpredictably.

Listening (Whisper)
  english          -> exactly as before: model "tiny", language auto-detected.
  hindi, hinglish  -> a multilingual model ("small" by default; set
                      whisper_model_hindi to tiny/base/small/medium/turbo) that picks
                      English or Hindi for each question.
Only one Whisper model is kept in memory: see release_other_models().
"""

import os
import sys

SETTING_KEY = "voice_language"
MODEL_KEY = "whisper_model_hindi"
ENGLISH, HINDI, HINGLISH = "english", "hindi", "hinglish"
LANGUAGES = (ENGLISH, HINDI, HINGLISH)
DEFAULT = ENGLISH

ENGLISH_MODEL = "tiny"           # unchanged from before this feature
DEFAULT_HINDI_MODEL = os.environ.get("SENSE_WHISPER_MODEL_HINDI", "small")
ALLOWED_MODELS = ("tiny", "base", "small", "medium", "turbo")
WHISPER_LANGUAGE = "hindi"       # Whisper writes Devanagari; the normaliser reads both scripts
# In Hindi/Hinglish mode Whisper picks English or Hindi per question ("auto"), so
# English commands ("English mode", "where is Sneha") keep working in Hindi mode.

_ALIASES = {"en": ENGLISH, "eng": ENGLISH, "english": ENGLISH, "angrezi": ENGLISH,
            "hi": HINDI, "hindi": HINDI, "हिंदी": HINDI, "हिन्दी": HINDI,
            "hinglish": HINGLISH, "roman": HINGLISH}


ENGLISH_VOICE_KEY = "english_voice"   # optional: fix the English voice ('Samantha'); empty = System voice


def english_voice(get_setting):
    """The fixed English voice, or None to use the Mac's System voice (the default)."""
    try:
        v = str(get_setting(ENGLISH_VOICE_KEY, "") or "").strip()
        return v or None
    except Exception:   # noqa: BLE001
        return None


def normalise_choice(value):
    """'Hindi' / 'hi' / ' english ' -> a LANGUAGES value, or None if unknown."""
    return _ALIASES.get(str(value or "").strip().lower())


def current(get_setting):
    """The chosen language. Any error or unknown value means English."""
    try:
        return normalise_choice(get_setting(SETTING_KEY, DEFAULT)) or DEFAULT
    except Exception:   # noqa: BLE001
        return DEFAULT


def choose(set_setting, value):
    lang = normalise_choice(value)
    if lang is None:
        raise ValueError(f"unknown language: {value!r} (use one of {', '.join(LANGUAGES)})")
    set_setting(SETTING_KEY, lang)
    return lang


def whisper_options(lang, get_setting=None):
    """Arguments for recognizer.recognize_whisper(). English is unchanged."""
    if lang not in (HINDI, HINGLISH):
        return {"model": ENGLISH_MODEL}
    model = DEFAULT_HINDI_MODEL
    if get_setting is not None:
        try:
            model = str(get_setting(MODEL_KEY, model) or model).strip().lower()
        except Exception:   # noqa: BLE001
            pass
    if model not in ALLOWED_MODELS:
        model = DEFAULT_HINDI_MODEL if DEFAULT_HINDI_MODEL in ALLOWED_MODELS else "small"
    return {"model": model, "language": AUTO}


def release_other_models(recognizer, keep):
    """Never hold two Whisper models in memory.

    SpeechRecognition <= 3.10 caches every model it loads in
    recognizer.whisper_model (a dict). Switching tiny -> small would keep both
    (~1 GB). Drop the others before loading `keep`. Newer SpeechRecognition
    versions load the model per call and keep none, so there is nothing to do.
    Returns the names released."""
    cache = getattr(recognizer, "whisper_model", None)
    if not isinstance(cache, dict):
        return []
    gone = [name for name in list(cache) if name != keep]
    for name in gone:
        del cache[name]
    if gone:
        import gc
        gc.collect()
    return gone


class WhisperCache:
    """Keeps ONE Whisper model loaded for Hindi questions.

    SpeechRecognition 3.11+ (3.18 on the SENSE Mac) loads the model from disk on
    every recognize_whisper() call: ~0.5 s for tiny, ~2 s for small, per question.
    For Hindi the model is loaded once here and reused; the English path keeps
    using recognize_whisper() exactly as before, and clear() drops this model
    first so two models are never in memory together. Used only on the listener
    thread (one question at a time), so it needs no lock."""

    def __init__(self, loader=None):
        self._loader = loader
        self.name = None
        self.model = None
        self.last_info = {}          # why the last question came back empty (printed by SENSE)

    def clear(self):
        if self.model is not None:
            self.name = self.model = None
            import gc
            gc.collect()

    def get(self, name):
        if self.name != name:
            self.clear()
            loader = self._loader
            if loader is None:
                import whisper
                loader = whisper.load_model
            self.model = loader(name)
            self.name = name
        return self.model

    def transcribe(self, audio_data, name, language, prompt="", english_prompt=""):
        """audio_data: a speech_recognition.AudioData. Returns the text, or "" when
        the result is a hallucination (repeated words, silence).

        language "auto": Whisper decides between English and Hindi for each question
        (Mac test, 15 Dec: forcing Hindi turned English commands like "Hindi mode"
        into Devanagari nonsense). One encoder pass is shared by the language check
        and the transcription, so auto-detection costs almost nothing extra."""
        samples = to_16k_float(audio_data.get_raw_data(), audio_data.sample_rate, audio_data.sample_width)
        return self.transcribe_samples(samples, name, language, prompt, english_prompt)

    def transcribe_samples(self, samples, name, language, prompt="", english_prompt=""):
        """Same as transcribe(), from 16 kHz float32 samples (tools/whisper_benchmark.py)."""
        import torch
        import whisper
        model = self.get(name)
        self.last_info = {"model": name}
        before = torch.get_num_threads()
        try:
            # Whisper and the camera's YOLO share one PyTorch thread pool; using all
            # cores here made the camera stutter. Half the cores while transcribing.
            torch.set_num_threads(max(1, before // 2))
            with torch.no_grad():
                mel = whisper.log_mel_spectrogram(whisper.pad_or_trim(samples), model.dims.n_mels).to(model.device)
                features = model.encoder(mel.unsqueeze(0))
                if language == AUTO:
                    _, probs = model.detect_language(features)
                    language = pick_language(probs[0])
                hint = (prompt if language == WHISPER_LANGUAGE else english_prompt) or None
                code = WHISPER_CODES.get(language, language)
                result = self._decode(whisper, model, features, code, hint)
                why = rejection(result)
                if why and hint:
                    # Field test (17 Dec): three questions in a row came back as '' in
                    # Hindi mode. A list of hint words can make Whisper end at once on
                    # real speech; ask once more without the hint words.
                    retry = self._decode(whisper, model, features, code, None)
                    if not rejection(retry):
                        result, why = retry, None
                        self.last_info["retried"] = "without hint words"
                self.last_info.update(language=code, no_speech=getattr(result, "no_speech_prob", None),
                                      avg_logprob=getattr(result, "avg_logprob", None), rejected=why)
        finally:
            torch.set_num_threads(before)
        return "" if why else result.text.strip()

    def _decode(self, whisper, model, features, code, hint):
        options = whisper.DecodingOptions(language=code, without_timestamps=True, prompt=hint,
                                          **DECODE_OPTIONS)
        return whisper.decode(model, features, options)[0]


AUTO = "auto"
WHISPER_CODES = {"hindi": "hi", "english": "en"}
# One pass at temperature 0, at most 96 tokens (a 5-second question needs far
# fewer): noise can no longer send Whisper into a long "पर पर पर ..." loop.
DECODE_OPTIONS = {"fp16": False, "temperature": 0.0, "sample_len": 96}
# Whisper's own hallucination signals (the same limits whisper.transcribe uses)
MAX_COMPRESSION_RATIO = 2.4
NO_SPEECH_PROB = 0.6


def pick_language(probs):
    """English or Hindi only: Urdu counts as Hindi (spoken alike, but Urdu script
    would not be understood); every other language is ignored."""
    hindi = probs.get("hi", 0.0) + probs.get("ur", 0.0)
    return WHISPER_LANGUAGE if hindi > probs.get("en", 0.0) else "english"


def rejection(result):
    """Why Whisper output is a hallucination, not speech ('repeated words',
    'no speech', 'empty'), or None when it is kept."""
    import math
    ratio = getattr(result, "compression_ratio", float("nan"))
    if not math.isnan(ratio) and ratio > MAX_COMPRESSION_RATIO:
        return "repeated words"        # "पर पर पर पर ..." compresses extremely well
    no_speech = getattr(result, "no_speech_prob", float("nan"))
    avg = getattr(result, "avg_logprob", float("nan"))
    if not math.isnan(no_speech) and no_speech > NO_SPEECH_PROB and (math.isnan(avg) or avg < -1.0):
        return "no speech"             # silence (the same rule whisper.transcribe uses)
    if not (getattr(result, "text", "") or "").strip():
        return "empty"
    return None


def accept(result):
    """False for Whisper output that is a hallucination, not speech."""
    return rejection(result) is None


def audio_level(samples):
    """(peak, average dBFS) of 16 kHz float samples: tells a blocked or wrong
    microphone (almost silent) from speech Whisper could not read."""
    import numpy as np
    if not len(samples):
        return 0.0, -120.0
    peak = float(np.max(np.abs(samples)))
    rms = float(np.sqrt(np.mean(np.square(samples, dtype=np.float64))))
    return peak, 20 * float(np.log10(max(rms, 1e-6)))


# For tools/whisper_benchmark.py (model.transcribe): one pass, no carried-over context.
TRANSCRIBE_OPTIONS = {"fp16": False, "temperature": 0.0, "condition_on_previous_text": False}


# A whole English transcript is not trusted below this average log-probability:
# the same limit whisper.transcribe uses to decide a pass "failed". With the old
# default (temperature fallback) Whisper then retried with random sampling, which
# is where "...this التي justification foridosub desarrollate..." came from
# (Mac, 18 Dec, when Sneha only said "ready").
MIN_AVG_LOGPROB = -1.0


def transcript_doubt(result):
    """Why a recognize_whisper(show_dict=True) result is not real speech
    ('repeated words', 'low confidence', 'no speech'), or None when it is kept."""
    if not isinstance(result, dict):
        return None
    segs = [s for s in (result.get("segments") or []) if isinstance(s, dict) and (s.get("text") or "").strip()]
    if not segs:
        return None
    if any((s.get("compression_ratio") or 0) > MAX_COMPRESSION_RATIO for s in segs):
        return "repeated words"
    weights = [max(1, len(s["text"].strip())) for s in segs]
    logprob = sum((s.get("avg_logprob") or 0.0) * w for s, w in zip(segs, weights)) / sum(weights)
    if logprob < MIN_AVG_LOGPROB:
        return f"low confidence ({logprob:.2f})"
    if all((s.get("no_speech_prob") or 0) > NO_SPEECH_PROB for s in segs) and logprob < -0.5:
        return "no speech"
    return None


def foreign_script(text):
    """True when Whisper wrote letters that are neither Roman nor Devanagari
    (Arabic, Cyrillic, Chinese, ...): SENSE never expects those, so the
    transcript is a mishearing, not a question."""
    import unicodedata
    for ch in text or "":
        if ch.isalpha() and not ch.isascii():
            name = unicodedata.name(ch, "")
            if not name.startswith(("LATIN", "DEVANAGARI")):
                return True
    return False


def to_16k_float(raw, rate, width):
    """Microphone bytes (any rate, 8/16/32-bit mono) -> 16 kHz float32 for Whisper.

    Done with numpy instead of the audioop module: audioop was removed from
    Python 3.13+, and its replacement package is the only untested link in the
    chain on the SENSE Mac (Python 3.15)."""
    import numpy as np
    dtype = {1: np.uint8, 2: np.int16, 4: np.int32}[width]
    x = np.frombuffer(raw[:len(raw) - len(raw) % width], dtype).astype(np.float32)
    if width == 1:
        x = (x - 128.0) / 128.0
    else:
        x /= float(2 ** (8 * width - 1))
    if rate != 16000 and len(x):
        n = int(round(len(x) * 16000 / rate))
        x = np.interp(np.arange(n) * (rate / 16000.0), np.arange(len(x)), x).astype(np.float32)
    return x


def switch_reply(lang):
    """What SENSE says after a mode switch (multilingual_tts speaks it in the new language)."""
    if lang == HINDI:
        return "Hindi mode on. I will answer in Hindi. The first question may take a little longer."
    if lang == HINGLISH:
        return "Hinglish mode on. I will answer in Hinglish. The first question may take a little longer."
    return "English mode on. I will answer in English."


def startup_note(lang):
    """Said at start-up when the SAVED language is not English, so a Hindi mode left
    on from an earlier run is never a surprise (Mac, 18 Dec: SENSE started in Hindi
    mode saved the day before, and English 'ready' was written as 'फर लेटी')."""
    if lang == HINDI:
        return "Voice language is Hindi. Say English mode to switch."
    if lang == HINGLISH:
        return "Voice language is Hinglish. Say English mode to switch."
    return None


def not_understood_reply(lang):
    """'Say it again', plus how to leave Hindi / Hinglish mode when it is on."""
    note = startup_note(lang)
    return "Sorry, I did not understand. Please say it again." + (f" {note}" if note else "")


def _main(argv):
    import memory_db
    if len(argv) == 2 and argv[0] == "set":
        print("voice_language =", choose(memory_db.set_setting, argv[1]))
        return 0
    if len(argv) >= 1 and argv[0] == "english-voice":
        name = " ".join(argv[1:]).strip()
        memory_db.set_setting(ENGLISH_VOICE_KEY, name)
        print("english_voice =", name or "(System voice)")
        return 0
    if argv == ["show"] or not argv:
        lang = current(memory_db.get_setting)
        print("voice_language =", lang)
        print("whisper =", whisper_options(lang, memory_db.get_setting))
        print("english_voice =", english_voice(memory_db.get_setting) or "(System voice)")
        return 0
    print("usage: python -m language_config [show | set english|hindi|hinglish | english-voice [<name>]]")
    return 2


if __name__ == "__main__":
    sys.exit(_main(sys.argv[1:]))
