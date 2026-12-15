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
import resource
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def rss_mb():
    r = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return r / (1024 * 1024) if sys.platform == "darwin" else r / 1024     # macOS: bytes, Linux: KB


def record(seconds):
    """Same microphone settings as SENSE (the default rate, converted to 16 kHz after)."""
    import speech_recognition as sr
    rec = sr.Recognizer()
    with sr.Microphone() as source:
        print(f"Speak right after the beep: say a Hindi question (for example 'मेरा फोन कहाँ है'). "
              f"Recording {seconds:.0f} s.")
        if os.path.exists("/System/Library/Sounds/Tink.aiff"):
            import subprocess
            subprocess.Popen(["afplay", "/System/Library/Sounds/Tink.aiff"])
        audio = rec.record(source, duration=seconds)
    wav = audio.get_wav_data(convert_rate=16000, convert_width=2)
    with open("benchmark_recording.wav", "wb") as f:     # *.wav is git-ignored
        f.write(wav)
    print("Saved benchmark_recording.wav (play it with: afplay benchmark_recording.wav)")
    return wav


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


def to_array(wav_bytes):
    import io
    import wave

    import numpy as np
    with wave.open(io.BytesIO(wav_bytes)) as w:
        if w.getframerate() != 16000 or w.getnchannels() != 1:
            print("Note: use 16 kHz mono audio for a fair test.")
        frames = w.readframes(w.getnframes())
    return np.frombuffer(frames, np.int16).astype(np.float32) / 32768.0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--wav")
    ap.add_argument("--seconds", type=float, default=5.0)
    ap.add_argument("--models", nargs="+", default=["tiny", "small"])
    ap.add_argument("--language", default="hindi")
    a = ap.parse_args()

    import whisper
    import multilingual_commands

    wav = open(a.wav, "rb").read() if a.wav else record(a.seconds)
    audio = to_array(wav)
    print(f"Audio: {len(audio) / 16000:.1f} s")
    report_level(audio)
    print()
    print(f"{'model':8} {'load s':>7} {'transcribe s':>13} {'peak RSS MB':>12}  heard -> SENSE command")
    for name in a.models:
        t0 = time.time()
        model = whisper.load_model(name)
        t1 = time.time()
        text = model.transcribe(audio, language=a.language, fp16=False)["text"].strip()
        t2 = time.time()
        cmd = multilingual_commands.normalise(text)
        print(f"{name:8} {t1 - t0:7.1f} {t2 - t1:13.1f} {rss_mb():12.0f}  {text!r} -> {cmd.text!r} ({cmd.status})")
        del model
        gc.collect()
    print("\nPeak RSS only grows, so the number for each later model includes the earlier ones.")


if __name__ == "__main__":
    main()
