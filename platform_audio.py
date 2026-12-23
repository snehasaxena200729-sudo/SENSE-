"""Cross-platform speech and audio-cue helpers for SENSE (macOS + Windows).

All platform checks for speech, voice listing, and earcon playback live in this
single module so the rest of SENSE stays platform-neutral.

- macOS ("darwin"): exact existing commands (`say`, `killall say`, `afplay` on
  /System/Library/Sounds/Tink.aiff and Ping.aiff). Behaviour is unchanged.
- Windows ("win32"): offline System.Speech.Synthesis via a non-blocking hidden
  PowerShell `-EncodedCommand` process (with UTF-8 Base64-encoded text/voice so
  no shell injection or Unicode mangling is possible), tracked so
  `stop_speech()` ends only SENSE's speech process, and non-blocking `winsound`
  earcons. SENSE itself keeps one such process ready (speech_worker.py) and
  start_speech() uses it when it can.
"""

import base64
import os
import shutil
import subprocess
import sys

MAC_LISTEN_EARCON = "/System/Library/Sounds/Tink.aiff"
MAC_ALERT_EARCON = "/System/Library/Sounds/Ping.aiff"

_speech_proc = None
_worker = None                   # speech_worker.SpeechWorker, Windows only


class SpeechArgv(list):
    """The one-sentence speech command, plus what it says (for the ready voice)."""
    sentence = None              # {"text", "sapi_rate", "winrt_rate", "voice"}


def current_platform(platform=None):
    return sys.platform if platform is None else platform


def is_windows(platform=None):
    return current_platform(platform).startswith("win")


def is_macos(platform=None):
    return current_platform(platform) == "darwin"


def wpm_to_sapi_rate(rate_wpm):
    """Convert words-per-minute (130..260, default 190) to Windows SpeechSynthesizer.Rate (-10..10).

    Formula: round((rate_wpm - 190) / 15.0), clamped to [-10, 10].
    Examples: 190 WPM -> 0 (normal), 150 -> -3 (slow), 235 -> +3 (fast),
    130 -> -4, 260 -> +5.
    """
    try:
        wpm = int(float(rate_wpm))
    except (TypeError, ValueError):
        wpm = 190
    return max(-10, min(10, int(round((wpm - 190) / 15.0))))


def wpm_to_winrt_rate(rate_wpm):
    """Convert words-per-minute (default 190 -> 1.0) to WinRT SpeakingRate (0.5..4.0)."""
    try:
        wpm = float(rate_wpm)
    except (TypeError, ValueError):
        wpm = 190.0
    return round(max(0.5, min(4.0, wpm / 190.0)), 2)


def track_process(proc):
    """Remember the active speech subprocess so stop_speech() can end it on Windows."""
    global _speech_proc
    _speech_proc = proc
    return proc


def stop_speech(platform=None, run_fn=subprocess.run):
    """Stop any currently playing speech without killing unrelated processes."""
    global _speech_proc
    if is_windows(platform):
        proc, _speech_proc = _speech_proc, None
        if proc is None:
            return False
        try:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=0.5)
                except Exception:          # noqa: BLE001
                    proc.kill()
            return True
        except Exception:                  # noqa: BLE001
            return False
    try:
        run_fn(["killall", "say"], stderr=subprocess.DEVNULL)
        return True
    except OSError:
        return False


def keep_voice_ready(platform=None):
    """Windows: start the voice once, in the background, so sentences begin at once."""
    global _worker
    if is_windows(platform) and _worker is None:
        from speech_worker import SpeechWorker
        _worker = SpeechWorker(exe=_windows_powershell())
        _worker.start()
    return _worker is not None


def close_voice():
    global _worker
    worker, _worker = _worker, None
    if worker is not None:
        worker.close()


def start_speech(argv, popen_fn=subprocess.Popen):
    """Start saying a speak_command(). Uses the ready voice when there is one,
    otherwise a new process. Returns something with poll() and terminate()."""
    sentence = getattr(argv, "sentence", None)
    if _worker is not None and sentence:
        handle = _worker.say(fallback=lambda: popen_fn(argv), **sentence)
        if handle is not None:
            return handle
    return popen_fn(argv)


def speak_command(text, rate_wpm, voice=None, platform=None):
    """Build the argv list to speak `text` at `rate_wpm` in a separate process."""
    msg = "" if text is None else str(text)
    if is_windows(platform):
        text_b64 = base64.b64encode(msg.encode("utf-8")).decode("ascii")
        sapi_rate = wpm_to_sapi_rate(rate_wpm)
        winrt_rate = wpm_to_winrt_rate(rate_wpm)
        parts = [
            "Add-Type -AssemblyName System.Speech",
            "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer",
            f"$s.Rate = {sapi_rate}",
        ]
        if voice:
            voice_b64 = base64.b64encode(str(voice).encode("utf-8")).decode("ascii")
            parts.append(
                f"$v = [System.Text.Encoding]::UTF8.GetString([Convert]::FromBase64String('{voice_b64}'))"
            )
            parts.append(
                f"$t = [System.Text.Encoding]::UTF8.GetString([Convert]::FromBase64String('{text_b64}'))"
            )
            parts.append(
                "if ($s.GetInstalledVoices() | Where-Object { $_.Enabled -and $_.VoiceInfo.Name -eq $v }) "
                "{ try { $s.SelectVoice($v) } catch {}; $s.Speak($t) } else { "
                "$spoke = $false; try { "
                "Add-Type -AssemblyName System.Runtime.WindowsRuntime; "
                "[Windows.Media.SpeechSynthesis.SpeechSynthesizer, Windows.Media.SpeechSynthesis, ContentType=WindowsRuntime] | Out-Null; "
                "$wv = [Windows.Media.SpeechSynthesis.SpeechSynthesizer]::AllVoices | Where-Object { $_.DisplayName -eq $v -or $_.DisplayName.StartsWith($v, [StringComparison]::OrdinalIgnoreCase) } | Select-Object -First 1; "
                "if ($wv) { $ws = New-Object Windows.Media.SpeechSynthesis.SpeechSynthesizer; $ws.Voice = $wv; "
                f"try {{ $ws.Options.SpeakingRate = {winrt_rate} }} catch {{}}; "
                "$m = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object { $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' })[0]; "
                "$st = $m.MakeGenericMethod([Windows.Media.SpeechSynthesis.SpeechSynthesisStream]).Invoke($null, @($ws.SynthesizeTextToStreamAsync($t))).GetAwaiter().GetResult(); "
                "$ns = [System.IO.WindowsRuntimeStreamExtensions]::AsStreamForRead($st); "
                "$sp = New-Object System.Media.SoundPlayer $ns; $sp.PlaySync(); $spoke = $true } } catch {}; "
                "if (-not $spoke) { $s.Speak($t) } }"
            )
        else:
            parts.append(
                f"$t = [System.Text.Encoding]::UTF8.GetString([Convert]::FromBase64String('{text_b64}')); "
                "$s.Speak($t)"
            )
        script = "; ".join(parts)
        encoded = base64.b64encode(script.encode("utf-16-le")).decode("ascii")
        argv = SpeechArgv([
            _windows_powershell(),
            "-NoProfile",
            "-NonInteractive",
            "-WindowStyle",
            "Hidden",
            "-EncodedCommand",
            encoded,
        ])
        argv.sentence = {"text": msg, "sapi_rate": sapi_rate, "winrt_rate": winrt_rate, "voice": voice}
        return argv
    return ["say"] + (["-v", voice] if voice else []) + ["-r", str(rate_wpm), msg]


def play_earcon(kind, rate_wpm=190, platform=None, popen_fn=subprocess.Popen):
    """Play a short non-blocking earcon ('listen' or 'alert')."""
    if kind not in ("listen", "alert"):
        raise ValueError(f"unknown earcon kind: {kind!r}")
    if is_windows(platform):
        try:
            import winsound
            alias = "SystemAsterisk" if kind == "listen" else "SystemExclamation"
            winsound.PlaySound(alias, winsound.SND_ALIAS | winsound.SND_ASYNC | winsound.SND_NODEFAULT)
            return True
        except Exception:                  # noqa: BLE001
            return False
    sound = MAC_LISTEN_EARCON if kind == "listen" else MAC_ALERT_EARCON
    if os.path.exists(sound):
        try:
            popen_fn(["afplay", sound], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return True
        except OSError:
            return False
    if kind == "listen":
        try:
            popen_fn(speak_command("Yes?", rate_wpm, platform=platform))
            return True
        except OSError:
            return False
    return False


def voice_list_command(platform=None):
    """Command to list installed TTS voices (used by VoiceCatalog and list_voices)."""
    if is_windows(platform):
        script = (
            "Add-Type -AssemblyName System.Speech; "
            "(New-Object System.Speech.Synthesis.SpeechSynthesizer).GetInstalledVoices() "
            "| Where-Object { $_.Enabled } "
            "| ForEach-Object { \"$($_.VoiceInfo.Name)`t$($_.VoiceInfo.Culture.Name)\" }; "
            "try { "
            "[Windows.Media.SpeechSynthesis.SpeechSynthesizer, Windows.Media.SpeechSynthesis, ContentType=WindowsRuntime] | Out-Null; "
            "[Windows.Media.SpeechSynthesis.SpeechSynthesizer]::AllVoices "
            "| ForEach-Object { \"$($_.DisplayName)`t$($_.Language)\" } "
            "} catch {}"
        )
        encoded = base64.b64encode(script.encode("utf-16-le")).decode("ascii")
        return [_windows_powershell(), "-NoProfile", "-NonInteractive", "-EncodedCommand", encoded]
    return ["say", "-v", "?"]


def parse_voices(output, platform=None):
    """Parse voice-listing command output into {voice_name: locale}."""
    if is_windows(platform):
        voices = {}
        seen_low = set()
        for line in (output or "").splitlines():
            if "\t" not in line:
                continue
            name, locale = line.split("\t", 1)
            name, locale = name.strip(), locale.strip()
            if name and locale and name.lower() not in seen_low:
                voices[name] = locale
                seen_low.add(name.lower())
        return voices
    import re
    voice_line = re.compile(r"^(?P<name>\S.*?)\s+(?P<locale>[a-z]{2,3}[_-][A-Za-z0-9]+)(?:\s+#|\s*$)")
    voices = {}
    for line in (output or "").splitlines():
        m = voice_line.match(line)
        if m:
            voices[m.group("name").strip()] = m.group("locale")
    return voices


def list_voices(platform=None, run_fn=subprocess.run):
    """Return {name: locale} of installed TTS voices, or {} if unavailable."""
    try:
        res = run_fn(voice_list_command(platform), capture_output=True, timeout=10)
        raw = res.stdout or b""
        text = raw.decode("utf-8", errors="replace") if isinstance(raw, (bytes, bytearray)) else str(raw)
        return parse_voices(text, platform)
    except Exception:                      # noqa: BLE001
        return {}


def has_speech(platform=None, which=None):
    """True when the platform's offline speech command is available."""
    which = shutil.which if which is None else which
    if is_windows(platform):
        return which("powershell") is not None or which("pwsh") is not None
    if is_macos(platform):
        return which("say") is not None
    return False


def detached_popen_kwargs(platform=None):
    """Keyword arguments for subprocess.Popen to detach a child process cleanly."""
    if is_windows(platform):
        flags = getattr(subprocess, "DETACHED_PROCESS", 0x00000008) | getattr(
            subprocess, "CREATE_NEW_PROCESS_GROUP", 0x00000200
        )
        return {"creationflags": flags}
    return {"start_new_session": True}


def find_hindi_voice(voices, preferred="Lekha", platform=None):
    """Pick a Hindi voice from {name: locale}.

    On macOS keeps exact Lekha preference; on Windows matches any installed
    Hindi locale (e.g. hi-IN) if the preferred name is not present.
    """
    if not voices:
        return None
    if preferred:
        p_low = preferred.lower()
        for suffix in (" (premium)", " (enhanced)", ""):
            for name in voices:
                if name.lower() == p_low + suffix:
                    return name
        for name in sorted(voices, key=len):
            if name.lower().startswith(p_low + " ("):
                return name
    if is_windows(platform):
        for name in sorted(voices):
            if str(voices[name]).lower().startswith("hi"):
                return name
    return None


def missing_hindi_notice(platform=None):
    """Spoken notice when Hindi mode is enabled without an installed Hindi voice."""
    if is_windows(platform):
        return ("Hindi mode on. I will understand Hindi, but no Hindi voice is installed, "
                "so I will answer in English. You can add a Hindi voice in Windows Settings, "
                "Time and language, Speech.")
    return ("Hindi mode on. I will understand Hindi, but the Hindi voice Lekha is not installed, "
            "so I will answer in English. You can add Lekha in System Settings, Accessibility, Spoken Content.")


_PS_EXE = None


def _windows_powershell():
    global _PS_EXE
    if _PS_EXE is None:
        _PS_EXE = "powershell" if shutil.which("powershell") or not shutil.which("pwsh") else "pwsh"
    return _PS_EXE


def ensure_utf8_console(stdout=None, stderr=None):
    """Switch console streams to UTF-8 (replacing unencodable glyphs instead of crashing)."""
    for stream in (sys.stdout if stdout is None else stdout,
                   sys.stderr if stderr is None else stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if callable(reconfigure):
            try:
                reconfigure(encoding="utf-8", errors="replace")
            except Exception:              # noqa: BLE001
                pass


def mic_guide_message(platform=None):
    """Spoken guidance after repeated microphone failures."""
    if is_windows(platform):
        return ("I still can't use the microphone. Check that it is connected, and that "
                "desktop apps are allowed to use it in Windows Settings, Privacy and Security, "
                "Microphone. Obstacle warnings still work.")
    return ("I still can't use the microphone. Check that it is connected, and that "
            "Terminal is allowed to use it in System Settings, Privacy and Security, "
            "Microphone. Obstacle warnings still work.")


def mic_silence_console_note(platform=None):
    """Console hint when the microphone recorded near-silence."""
    if is_windows(platform):
        return ("   ⚠️ The microphone recorded almost silence. Check Windows Settings -> System -> Sound "
                "(the right input device and volume) and Privacy & security -> Microphone.")
    return ("   ⚠️ The microphone recorded almost silence. Check System Settings -> Sound -> Input "
            "(the right microphone, input volume up) and Privacy & Security -> Microphone.")


def ocr_unavailable_reply(platform=None):
    """Spoken guidance when OCR is requested without Tesseract installed."""
    if is_windows(platform):
        return ("Text reading is not set up. Install Tesseract OCR for Windows, "
                "then restart SENSE.")
    return ("Text reading is not set up. Install Tesseract with: brew install tesseract, "
            "then restart SENSE.")


def ocr_missing_log(platform=None):
    """Startup log line when Tesseract is not found."""
    if is_windows(platform):
        return "📖 Text reading off: Tesseract not found. Install Tesseract OCR for Windows (see docs/WINDOWS.md)"
    return "📖 Text reading off: Tesseract not found. Install it with: brew install tesseract"


def open_video_capture(source, cv2_module=None, platform=None, backend=None, env=None):
    """Open an OpenCV VideoCapture, preferring CAP_DSHOW for local cameras on Windows.

    Network streams (strings) and video files stay on OpenCV's default/FFMPEG backend.
    Optional ``SENSE_CAMERA_BACKEND`` values: ``dshow`` (default on Windows ints),
    ``msmf``, or ``default``.
    """
    if cv2_module is None:
        import cv2 as cv2_module
    if isinstance(source, int) and is_windows(platform):
        env_map = os.environ if env is None else env
        choice = (env_map.get("SENSE_CAMERA_BACKEND") if backend is None else backend) or "dshow"
        choice = choice.strip().lower()
        api_flag = None
        if choice == "dshow":
            api_flag = getattr(cv2_module, "CAP_DSHOW", None)
        elif choice == "msmf":
            api_flag = getattr(cv2_module, "CAP_MSMF", None)
        if api_flag is not None:
            cap = cv2_module.VideoCapture(source, api_flag)
            if cap is not None and cap.isOpened():
                return cap
            if cap is not None:
                try:
                    cap.release()
                except Exception:          # noqa: BLE001
                    pass
    return cv2_module.VideoCapture(source)


def mic_index_from_env(env=None):
    """Read optional integer ``SENSE_MIC_INDEX`` from the environment."""
    raw = str((os.environ if env is None else env).get("SENSE_MIC_INDEX", "")).strip()
    if not raw:
        return None
    try:
        return int(raw)
    except ValueError:
        return None


class _SoundDeviceStream:
    """Minimal .read(frames) wrapper over sounddevice.RawInputStream."""

    def __init__(self, raw_stream):
        self._raw = raw_stream

    def read(self, frames):
        data, _overflowed = self._raw.read(frames)
        return bytes(data)


def _build_sd_mic(sr_module, sd_module, device_index=None, sample_rate=None, chunk_size=1024):
    """Create a SpeechRecognition-compatible AudioSource backed by sounddevice."""
    base_cls = getattr(sr_module, "AudioSource", object) if sr_module is not None else object

    class _SoundDeviceMicrophone(base_cls):
        def __init__(self):
            info = sd_module.query_devices(device_index, "input")
            rate = sample_rate or (info.get("default_samplerate") if isinstance(info, dict) else None) or 16000
            self.device_index = device_index
            self.SAMPLE_RATE = int(rate)
            self.SAMPLE_WIDTH = 2
            self.CHUNK = chunk_size
            self.stream = None
            self._raw = None

        def __enter__(self):
            if self.stream is not None:
                raise AssertionError("This audio source is already inside a context manager")
            raw = sd_module.RawInputStream(
                samplerate=self.SAMPLE_RATE,
                blocksize=self.CHUNK,
                device=self.device_index,
                channels=1,
                dtype="int16",
            )
            raw.start()
            self._raw = raw
            self.stream = _SoundDeviceStream(raw)
            return self

        def __exit__(self, exc_type, exc_value, traceback):
            try:
                if self._raw is not None:
                    try:
                        self._raw.stop()
                    finally:
                        self._raw.close()
            finally:
                self._raw = None
                self.stream = None
            return False

    return _SoundDeviceMicrophone()


def list_microphones(sr_module=None, sd_module=None):
    """List available microphone names via PyAudio or sounddevice fallback."""
    if sr_module is None:
        import speech_recognition as sr_module
    mic_cls = getattr(sr_module, "Microphone", None)
    if mic_cls is not None and hasattr(mic_cls, "list_microphone_names"):
        try:
            return list(mic_cls.list_microphone_names())
        except (AttributeError, ImportError):
            pass
    if sd_module is None:
        import sounddevice as sd_module
    devices = sd_module.query_devices()
    return [d.get("name") for d in devices if (d.get("max_input_channels") or 0) > 0]


def open_microphone(sr_module=None, sd_module=None, device_index=None,
                    sample_rate=None, chunk_size=1024, env=None):
    """Return a context-manager audio source using PyAudio, falling back to sounddevice."""
    if sr_module is None:
        import speech_recognition as sr_module
    idx = mic_index_from_env(env) if device_index is None else device_index
    mic_cls = getattr(sr_module, "Microphone", None)
    if mic_cls is not None:
        try:
            if idx is None and sample_rate is None and chunk_size == 1024:
                return mic_cls()
            return mic_cls(device_index=idx, sample_rate=sample_rate, chunk_size=chunk_size)
        except (AttributeError, ImportError):
            pass
    if sd_module is None:
        try:
            import sounddevice as sd_module
        except ImportError as exc:
            raise AttributeError("Could not find PyAudio or sounddevice; install one for microphone input") from exc
    return _build_sd_mic(sr_module, sd_module, device_index=idx,
                         sample_rate=sample_rate, chunk_size=chunk_size)
