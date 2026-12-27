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
  hindi, hinglish  -> a multilingual model ("turbo" = large-v3-turbo by default;
                      set whisper_model_hindi to tiny/base/small/medium/turbo).
                      Hindi mode: Hindi unless a question is clearly English (so
                      "English mode" still works). Hinglish: whichever is likelier.
  On an Apple-silicon Mac with mlx-whisper installed, turbo and medium run on the
  Mac's GPU (MLX): turbo answers in well under a second. Without MLX, turbo would
  be several seconds on the CPU, so "small" is used instead, exactly as before.
  On a computer with an NVIDIA card, one model on the card answers in every language
  (see gpu_model()): "turbo" if there is room for it, else "small". Test with 60
  spoken English commands in loud noise (24 Dec, RTX 5050): tiny got 51 exactly
  right, small 57, turbo 60, all within 0.4 s.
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
DEFAULT_HINDI_MODEL = os.environ.get("SENSE_WHISPER_MODEL_HINDI", "turbo")
ALLOWED_MODELS = ("tiny", "base", "small", "medium", "turbo")
_MODEL_ALIASES = {"large-v3-turbo": "turbo", "large-turbo": "turbo", "large_v3_turbo": "turbo"}
# Big models run only on MLX (the Mac GPU). Without it they fall back to these.
CPU_FALLBACK = {"turbo": "small", "medium": "small"}
MLX_REPOS = {"turbo": "mlx-community/whisper-large-v3-turbo", "medium": "mlx-community/whisper-medium-mlx"}
BACKEND_ENV = "SENSE_WHISPER_BACKEND"        # "torch" turns MLX off


def mlx_usable(env=None):
    """True on an Apple-silicon Mac with mlx-whisper installed (and not turned off)."""
    import importlib.util
    import platform
    env = os.environ if env is None else env
    if str(env.get(BACKEND_ENV, "")).strip().lower() == "torch":
        return False
    if sys.platform != "darwin" or platform.machine() != "arm64":
        return False
    try:
        return importlib.util.find_spec("mlx_whisper") is not None
    except (ImportError, ValueError):
        return False


def mlx_downloaded(name):
    """True when the MLX weights for `name` are already on disk (HuggingFace cache).
    A missing download is never started in the middle of a question: turbo is ~1.6 GB."""
    try:
        from huggingface_hub import try_to_load_from_cache
        hit = try_to_load_from_cache(MLX_REPOS[name], "config.json")
        return isinstance(hit, str) and os.path.exists(hit)
    except Exception:   # noqa: BLE001
        return False


# Free memory (MB) the NVIDIA card needs before each model is put on it
GPU_NEEDS_MB = (("turbo", 2300), ("small", 1000))
_WHISPER_FILES = {"turbo": "large-v3-turbo.pt"}


def whisper_file(name):
    return os.path.join(os.path.expanduser("~"), ".cache", "whisper", _WHISPER_FILES.get(name, name + ".pt"))


def gpu_model(free_mb, have=lambda n: os.path.exists(whisper_file(n)), env=None):
    """The best Whisper model that is downloaded and fits on the NVIDIA card, or None."""
    env = os.environ if env is None else env
    if str(env.get(BACKEND_ENV, "")).strip().lower() in ("torch", "cpu"):
        return None
    for name, needs in GPU_NEEDS_MB:
        if free_mb >= needs and have(name):
            return name
    return None


def load_on_gpu(name):
    """whisper.load_model(name) in half precision, straight from the file to the card.
    load_model() first builds a full-precision copy: 5.2 GB on the card for turbo."""
    import torch
    from whisper.model import AudioEncoder, LayerNorm, ModelDimensions, TextDecoder, Whisper
    saved = torch.load(whisper_file(name), map_location="cpu", mmap=True, weights_only=True)
    dims = ModelDimensions(**saved["dims"])
    model = Whisper.__new__(Whisper)       # Whisper(dims) without filling 3 GB of memory first
    torch.nn.Module.__init__(model)
    model.dims = dims
    with torch.device("meta"):
        model.encoder = AudioEncoder(dims.n_mels, dims.n_audio_ctx, dims.n_audio_state,
                                     dims.n_audio_head, dims.n_audio_layer)
        model.decoder = TextDecoder(dims.n_vocab, dims.n_text_ctx, dims.n_text_state,
                                    dims.n_text_head, dims.n_text_layer)
    model.load_state_dict({k: v.half() for k, v in saved["model_state_dict"].items()}, assign=True)
    # two tables that are computed, not saved in the file
    model.decoder.register_buffer("mask", torch.full((dims.n_text_ctx, dims.n_text_ctx), float("-inf")).triu_(1),
                                  persistent=False)
    model.register_buffer("alignment_heads", torch.ones(1, 1, dtype=torch.bool).to_sparse(), persistent=False)
    model = model.eval().to("cuda")
    for m in model.modules():
        if isinstance(m, LayerNorm):       # whisper computes these in full precision
            m.float()
    return model


def runnable_model(name, mlx_ok):
    """(model name, backend) actually used for a chosen Hindi model."""
    if name in MLX_REPOS and mlx_ok:
        return name, "mlx"
    return CPU_FALLBACK.get(name, name), "torch"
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
    model = _MODEL_ALIASES.get(model, model)
    if model not in ALLOWED_MODELS:
        model = DEFAULT_HINDI_MODEL if DEFAULT_HINDI_MODEL in ALLOWED_MODELS else "small"
    # Field test 20 Dec: in Hindi mode "मेरा फ़ोन कहाँ है" was taken for English and
    # written "Mirror phone, card, hey". Hindi mode now leans to Hindi.
    return {"model": model, "language": HINDI_FIRST if lang == HINDI else AUTO}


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
        self.backend = None
        self.model = None
        self.last_info = {}          # why the last question came back empty (printed by SENSE)
        self.mlx_ok = None if loader is None else False   # tests with a fake loader use torch
        self.gpu = None if loader is None else False      # model name for the NVIDIA card, False = none
        self._noted = set()
        import threading
        self._lock = threading.RLock()     # warm() may load on another thread

    def warm(self, name):
        """Load the model ahead of the first Hindi question (SENSE does this at
        start-up when Hindi mode was saved). Never raises."""
        try:
            with self._lock:
                used, backend = self.backend_for(name)
                self.get(used, backend)
                if backend == "cuda":      # the first run on the card takes seconds, later ones 0.2 s
                    import numpy as np
                    self.model.transcribe(np.zeros(16000, np.float32), language="english",
                                          **dict(TRANSCRIBE_OPTIONS, fp16=True))
            return used, backend
        except Exception as e:  # noqa: BLE001  the question itself falls back later
            print(f"🌐 Could not preload Whisper '{name}': {e}")
            return None

    def clear(self):
        if self.model is not None:
            self.name = self.backend = self.model = None
            import gc
            gc.collect()

    def get(self, name, backend="torch"):
        if (self.name, self.backend) != (name, backend):
            self.clear()
            loader = self._loader
            if loader is None and backend == "mlx":
                import mlx.core as mx
                from mlx_whisper.load_models import load_model
                loader = lambda n: load_model(MLX_REPOS[n], mx.float16)   # noqa: E731
            elif loader is None and backend == "cuda":
                loader = load_on_gpu
            elif loader is None:
                import whisper
                # the processor: a model that fits on the card gets there through load_on_gpu
                loader = lambda n: whisper.load_model(n, device="cpu")   # noqa: E731
            self.model = loader(name)
            self.name, self.backend = name, backend
        return self.model

    def backend_for(self, name):
        """(model, backend) for this question: big models on MLX, else the CPU fallback.
        If MLX failed once (no download, ...), the CPU fallback is used from then on."""
        if self.mlx_ok is None:
            self.mlx_ok = mlx_usable()
        if not self.mlx_ok and self.gpu_name() and name not in ("tiny", "base"):     # those two only when chosen by hand
            return self.gpu, "cuda"
        ready = self.mlx_ok and (self._loader is not None or name not in MLX_REPOS or mlx_downloaded(name))
        used, backend = runnable_model(name, ready)
        if used != name and name not in self._noted:
            self._noted.add(name)
            why = ("is not downloaded yet. To download it once: python -m language_config prepare"
                   if self.mlx_ok else "needs mlx-whisper on an Apple-silicon Mac (pip install mlx-whisper) or an NVIDIA card "
                   "with enough free memory (python -m language_config prepare downloads it)")
            print(f"🌐 Whisper '{name}' {why}. Using '{used}' until then.")
        return used, backend

    def gpu_name(self):
        """The model to run on the NVIDIA card, or False. Decided once, because
        the memory it needs is no longer free after it has been loaded."""
        if self.gpu is None:
            import hardware
            self.gpu = gpu_model(hardware.gpu_free_mb()) or False
        return self.gpu

    def _gpu_failed(self, error):
        print(f"🌐 Whisper on the NVIDIA card failed ({error}); using the processor from now on.")
        self.gpu = False
        self.clear()
        try:
            import torch
            torch.cuda.empty_cache()
        except Exception:   # noqa: BLE001
            pass

    def transcribe_english(self, audio_data, prompt=""):
        """An English question on the NVIDIA card: the same result (show_dict=True) and
        options as recognize_whisper(). None = no card, use recognize_whisper()."""
        if not self.gpu_name():
            return None
        try:
            samples = to_16k_float(audio_data.get_raw_data(), audio_data.sample_rate, audio_data.sample_width)
            with self._lock:
                return self.get(self.gpu, "cuda").transcribe(
                    samples, language="english", initial_prompt=prompt or None,
                    **dict(TRANSCRIBE_OPTIONS, fp16=True))
        except Exception as e:  # noqa: BLE001  never lose the question
            self._gpu_failed(e)
            return None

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
        with self._lock:
            return self._transcribe_samples(samples, name, language, prompt, english_prompt)

    def _transcribe_samples(self, samples, name, language, prompt, english_prompt):
        asked = name
        name, backend = self.backend_for(name)
        if backend == "mlx":
            try:
                return self._transcribe_mlx(samples, name, language, prompt, english_prompt)
            except Exception as e:  # noqa: BLE001  (never lose the question: CPU model)
                print(f"🌐 Whisper '{name}' on MLX failed ({e}); using the CPU model from now on.")
                self.mlx_ok = False
                self.clear()
                name, backend = self.backend_for(name)
        if backend == "cuda":
            try:
                return self._transcribe_torch(samples, name, backend, language, prompt, english_prompt)
            except Exception as e:  # noqa: BLE001  (never lose the question)
                self._gpu_failed(e)
                name, backend = self.backend_for(asked)
        return self._transcribe_torch(samples, name, backend, language, prompt, english_prompt)

    def _transcribe_torch(self, samples, name, backend, language, prompt, english_prompt):
        import torch
        import whisper
        model = self.get(name, backend)
        fp16 = backend == "cuda"
        self.last_info = {"model": f"{name} (NVIDIA)" if fp16 else name}
        before = torch.get_num_threads()
        try:
            # Whisper and the camera's YOLO share one PyTorch thread pool; using all
            # cores here made the camera stutter. Half the cores while transcribing.
            torch.set_num_threads(max(1, before // 2))
            with torch.no_grad():
                mel = whisper.log_mel_spectrogram(whisper.pad_or_trim(samples), model.dims.n_mels).to(model.device)
                features = model.encoder((mel.half() if fp16 else mel).unsqueeze(0))
                result, why = self._decide_and_decode(
                    lambda: model.detect_language(features)[1][0],
                    lambda code, hint: self._decode(whisper, model, features, code, hint, fp16),
                    language, prompt, english_prompt)
        finally:
            torch.set_num_threads(before)
        return "" if why else result.text.strip()

    def _decide_and_decode(self, detect, decode, language, prompt, english_prompt):
        """Shared by both backends: pick the language, decode, drop hallucinations."""
        chosen_here = language in (AUTO, HINDI_FIRST)
        if chosen_here:
            language = pick_language(detect(), hindi_first=language == HINDI_FIRST)
        hint = (prompt if language == WHISPER_LANGUAGE else english_prompt) or None
        code = WHISPER_CODES.get(language, language)
        result = decode(code, hint)
        why = rejection(result)
        if why and hint:
            # Field test (17 Dec): three questions in a row came back as '' in
            # Hindi mode. A list of hint words can make Whisper end at once on
            # real speech; ask once more without the hint words.
            retry = decode(code, None)
            if not rejection(retry):
                result, why = retry, None
                self.last_info["retried"] = "without hint words"
        if chosen_here and code == "en" and not why:
            # "Aaj kaun aaya tha": Hindi that was taken for English and spelt by ear. Listen again as Hindi.
            import hindi_translate
            if hindi_translate.is_hindi(result.text):
                again = decode("hi", prompt or None)
                if not rejection(again):
                    result, code = again, "hi"
        self.last_info.update(language=code, no_speech=getattr(result, "no_speech_prob", None),
                              avg_logprob=getattr(result, "avg_logprob", None), rejected=why)
        return result, why

    def _transcribe_mlx(self, samples, name, language, prompt, english_prompt):
        """large-v3-turbo / medium on the Mac GPU (mlx-whisper): same steps as the
        CPU path, one encoder pass shared by the language check and the decoding."""
        import mlx.core as mx
        from mlx_whisper import audio as mlx_audio
        from mlx_whisper import decoding as mlx_decoding
        model = self.get(name, "mlx")
        self.last_info = {"model": f"{name} (MLX)"}
        mel = mlx_audio.log_mel_spectrogram(mlx_audio.pad_or_trim(samples), n_mels=model.dims.n_mels)
        features = model.encoder(mel[None].astype(mx.float16))

        def decode(code, hint):
            opts = mlx_decoding.DecodingOptions(language=code, without_timestamps=True, prompt=hint,
                                                **dict(DECODE_OPTIONS, fp16=True))
            return mlx_decoding.decode(model, features, opts)[0]
        result, why = self._decide_and_decode(
            lambda: mlx_decoding.detect_language(model, features)[1][0], decode,
            language, prompt, english_prompt)
        return "" if why else result.text.strip()

    def _decode(self, whisper, model, features, code, hint, fp16=False):
        options = whisper.DecodingOptions(language=code, without_timestamps=True, prompt=hint,
                                          **dict(DECODE_OPTIONS, fp16=fp16))
        return whisper.decode(model, features, options)[0]


AUTO = "auto"                  # Hinglish: English or Hindi, whichever is likelier
HINDI_FIRST = "auto-hindi"     # Hindi mode: Hindi unless the question is clearly English
ENGLISH_IN_HINDI_MODE = 0.75   # ...clearly = at least this likely, and 3x Hindi
WHISPER_CODES = {"hindi": "hi", "english": "en"}
# One pass at temperature 0, at most 96 tokens (a 5-second question needs far
# fewer): noise can no longer send Whisper into a long "पर पर पर ..." loop.
DECODE_OPTIONS = {"fp16": False, "temperature": 0.0, "sample_len": 96}
# Whisper's own hallucination signals (the same limits whisper.transcribe uses)
MAX_COMPRESSION_RATIO = 2.4
NO_SPEECH_PROB = 0.6


def pick_language(probs, hindi_first=False):
    """English or Hindi only: Urdu counts as Hindi (spoken alike, but Urdu script
    would not be understood); every other language is ignored.
    hindi_first (Hindi mode): English only when it is clearly English, so a
    Hindi question is never written out as English sounds."""
    hindi = probs.get("hi", 0.0) + probs.get("ur", 0.0)
    english = probs.get("en", 0.0)
    if hindi_first:
        return "english" if english >= ENGLISH_IN_HINDI_MODE and english >= 3 * hindi else WHISPER_LANGUAGE
    return WHISPER_LANGUAGE if hindi > english else "english"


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


def prepare(name):
    """Download and load the Hindi model once now (turbo is ~1.6 GB the first time),
    then time one question, so the first Hindi question in SENSE is not slow."""
    import time
    import numpy as np
    cache = WhisperCache()
    if name in MLX_REPOS and mlx_usable() and not mlx_downloaded(name):
        print(f"Downloading Whisper '{name}' for the Mac GPU (about 1.6 GB for turbo, once) ...")
        from huggingface_hub import snapshot_download
        snapshot_download(repo_id=MLX_REPOS[name])
    import hardware
    if name in CPU_FALLBACK and hardware.gpu_free_mb() and not os.path.exists(whisper_file(name)):
        print(f"Downloading Whisper '{name}' for the NVIDIA card (about 1.6 GB for turbo, once) ...")
        import whisper
        whisper._download(whisper._MODELS[name], os.path.dirname(whisper_file(name)), False)
    used, backend = cache.backend_for(name)
    print(f"Loading Whisper '{used}' ({ {'mlx': 'Mac GPU, MLX', 'cuda': 'NVIDIA card'}.get(backend, 'CPU')}) ...")
    t = time.time()
    try:
        cache.transcribe_samples(np.zeros(16000 * 3, np.float32), name, HINDI_FIRST)
    except Exception as e:  # noqa: BLE001
        print(f"Could not load it: {e}")
        return 1
    print(f"Ready in {time.time() - t:.1f}s (first load). Questions take about the time below:")
    t = time.time()
    cache.transcribe_samples(np.zeros(16000 * 3, np.float32), name, HINDI_FIRST)
    print(f"One 3-second question: {time.time() - t:.2f}s with '{cache.last_info.get('model')}'.")
    return 0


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
    if len(argv) == 2 and argv[0] == "hindi-model":
        name = _MODEL_ALIASES.get(argv[1].strip().lower(), argv[1].strip().lower())
        if name not in ALLOWED_MODELS:
            print(f"unknown model {argv[1]!r} (use one of {', '.join(ALLOWED_MODELS)})")
            return 2
        memory_db.set_setting(MODEL_KEY, name)
        print("whisper_model_hindi =", name)
        return prepare(name)
    if argv == ["prepare"]:
        return prepare(whisper_options(HINDI, memory_db.get_setting)["model"])
    if argv == ["show"] or not argv:
        lang = current(memory_db.get_setting)
        print("voice_language =", lang)
        print("whisper =", whisper_options(lang, memory_db.get_setting))
        print("english_voice =", english_voice(memory_db.get_setting) or "(System voice)")
        return 0
    print("usage: python -m language_config [show | set english|hindi|hinglish | english-voice [<name>]\n"
          "                                 | hindi-model tiny|base|small|medium|turbo | prepare]")
    return 2


if __name__ == "__main__":
    sys.exit(_main(sys.argv[1:]))
