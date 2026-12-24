"""
tools/whisper_benchmark.py - Is Whisper "small" fast enough for Hindi on THIS Mac?

Hindi mode uses a bigger Whisper model than English ("small" instead of "tiny"),
because "tiny" is weak at Hindi. A bigger model is slower and uses more memory.
Run this on the SENSE computer before relying on Hindi mode:

    python tools/whisper_benchmark.py                 # records 5 s from the mic, tests tiny + small
    python tools/whisper_benchmark.py --wav my.wav    # or use a recording (16 kHz mono is best)
    python tools/whisper_benchmark.py --models tiny base small

For each model it prints: load time, transcription time (Hindi), memory after
loading, and the text it heard. Models are loaded one at a time and released
before the next, the same way SENSE does it. Everything runs offline once the
model files are in ~/.cache/whisper (the first run of a model downloads it).

Suggested rule: if "small" transcribes a 5-second question in more than about
3 seconds, set a smaller model for Hindi:
    python -c "import memory_db; memory_db.set_setting('whisper_model_hindi', 'base')"
"""

import argparse
import gc
import os
import sys
import time

try:
    import resource
except ImportError:
    resource = None

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def rss_mb():
    if resource is None:
        return None
    r = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return r / (1024 * 1024) if sys.platform == "darwin" else r / 1024     # macOS: bytes, Linux: KB


def record(seconds):
    """Same microphone settings as SENSE. Returns 16 kHz float32 samples."""
    import wave

    import speech_recognition as sr

    import language_config
    rec = sr.Recognizer()
    with sr.Microphone() as source:
        print(f"Speak right after the beep: say a Hindi question (for example 'मेरा फोन कहाँ है'). "
              f"Recording {seconds:.0f} s.")
        if os.path.exists("/System/Library/Sounds/Tink.aiff"):
            import subprocess
            subprocess.Popen(["afplay", "/System/Library/Sounds/Tink.aiff"])
        audio = rec.record(source, duration=seconds)
    print(f"Microphone: {audio.sample_rate} Hz, {8 * audio.sample_width}-bit")
    samples = language_config.to_16k_float(audio.get_raw_data(), audio.sample_rate, audio.sample_width)
    import numpy as np
    with wave.open("benchmark_recording.wav", "wb") as w:     # *.wav is git-ignored
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(16000)
        w.writeframes((np.clip(samples, -1, 1) * 32767).astype(np.int16).tobytes())
    print("Saved benchmark_recording.wav (play it with: afplay benchmark_recording.wav)")
    return samples


def spoken_by_lekha(text):
    """A test question spoken by the Mac itself: checks Whisper without the microphone."""
    import subprocess
    subprocess.run(["say", "-v", "Lekha", "-o", "lekha_test.wav", "--data-format=LEI16@16000", text], check=True)
    print(f"Made lekha_test.wav: Lekha saying {text!r}")
    return read_wav("lekha_test.wav")


def read_wav(path):
    import wave

    import language_config
    with wave.open(path) as w:
        if w.getnchannels() != 1:
            print("Note: use mono audio.")
        return language_config.to_16k_float(w.readframes(w.getnframes()), w.getframerate(), w.getsampwidth())


def report_level(audio):
    import numpy as np
    if not len(audio):
        print("No audio recorded.")
        return
    peak = float(np.max(np.abs(audio)))
    rms = float(np.sqrt(np.mean(audio ** 2)))
    db = 20 * np.log10(max(rms, 1e-9))
    print(f"Sound level: peak {peak:.2f}, average {db:.0f} dBFS")
    if peak < 0.02:
        print("!! Almost silent. The microphone is probably blocked: System Settings -> Privacy & Security -> "
              "Microphone -> turn on Terminal (or your editor), then quit and reopen it.")
    elif db < -45:
        print("!! Very quiet. Speak louder or closer to the Mac.")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--wav")
    ap.add_argument("--say", nargs="?", const="मेरा फोन कहाँ है?",
                    help="test without the mic: Lekha speaks the question into a file")
    ap.add_argument("--seconds", type=float, default=5.0)
    ap.add_argument("--models", nargs="+", default=["tiny", "small"])
    ap.add_argument("--language", default="auto", help="auto (as SENSE: English or Hindi), hindi or english")
    a = ap.parse_args()

    import language_config
    import multilingual_commands

    if a.say:
        audio = spoken_by_lekha(a.say)
    elif a.wav:
        audio = read_wav(a.wav)
    else:
        audio = record(a.seconds)
    print(f"Audio: {len(audio) / 16000:.1f} s")
    report_level(audio)
    print()
    print(f"{'model':8} {'load s':>7} {'transcribe s':>13} {'peak RSS MB':>12}  heard -> SENSE command")
    for name in a.models:
        cache = language_config.WhisperCache()      # the exact code SENSE uses in Hindi mode
        t0 = time.time()
        cache.get(name)
        t1 = time.time()
        text = cache.transcribe_samples(audio, name, a.language) or "(dropped as a hallucination)"
        t2 = time.time()
        cache.clear()
        cmd = multilingual_commands.normalise(text)
        rss = rss_mb()
        rss_str = f"{rss:12.0f}" if rss is not None else "         n/a"
        print(f"{name:8} {t1 - t0:7.1f} {t2 - t1:13.1f} {rss_str}  {text!r} -> {cmd.text!r} ({cmd.status})")
        gc.collect()
    print("\nPeak RSS only grows, so the number for each later model includes the earlier ones.")


if __name__ == "__main__":
    main()
