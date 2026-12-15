"""
language_config.py - Which language SENSE speaks and listens in

One setting in the existing SQLite settings table:

    voice_language = english | hindi | hinglish     (default: english)

It can be changed three ways, and all three write the same key:
  * by voice:      "hindi mode", "hinglish mode", "english mode", "हिंदी मोड"
  * on the dashboard: Settings -> Speech -> Language
  * by command line: python -m language_config set hindi

SENSE reads the key each time it speaks, the same way it already reads the
dashboard's speech speed, so a dashboard change is used from the next sentence.
Nothing switches language on its own: Hindi answers only after the user (or
guardian) chooses Hindi, so replies never change language unpredictably.

Listening (Whisper)
  english          -> exactly as before: model "tiny", language auto-detected.
  hindi, hinglish  -> a multilingual model told to expect Hindi ("small" by
                      default; set whisper_model_hindi to tiny/base/small/medium/turbo).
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

_ALIASES = {"en": ENGLISH, "eng": ENGLISH, "english": ENGLISH, "angrezi": ENGLISH,
            "hi": HINDI, "hindi": HINDI, "हिंदी": HINDI, "हिन्दी": HINDI,
            "hinglish": HINGLISH, "roman": HINGLISH}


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
    return {"model": model, "language": WHISPER_LANGUAGE}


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


def switch_reply(lang):
    """What SENSE says after a mode switch (multilingual_tts speaks it in the new language)."""
    if lang == HINDI:
        return "Hindi mode on. I will answer in Hindi. The first question may take a little longer."
    if lang == HINGLISH:
        return "Hinglish mode on. I will answer in Hinglish. The first question may take a little longer."
    return "English mode on. I will answer in English."


def _main(argv):
    import memory_db
    if len(argv) == 2 and argv[0] == "set":
        print("voice_language =", choose(memory_db.set_setting, argv[1]))
        return 0
    if argv == ["show"] or not argv:
        lang = current(memory_db.get_setting)
        print("voice_language =", lang)
        print("whisper =", whisper_options(lang, memory_db.get_setting))
        return 0
    print("usage: python -m language_config [show | set english|hindi|hinglish]")
    return 2


if __name__ == "__main__":
    sys.exit(_main(sys.argv[1:]))
