"""
tools/doctor.py - is this Mac ready to run SENSE? One command before a demo.

    python tools/doctor.py              # everything, including camera and microphone
    python tools/doctor.py --quick      # no camera / microphone / voice checks

Checks, each one PASS, WARN (SENSE runs, but something is missing or weak) or
FAIL (SENSE will not run properly), with what to do about it:

  python, packages        the versions SENSE needs (requirements.txt)
  models                  YOLO, Whisper, face and room models on disk (offline use)
  camera                  opens, gives a picture, and the room is bright enough
  microphone              at least one input device
  speech                  macOS `say`, an English voice, and the Hindi voice (Lekha)
  database                sense_memory.db opens and passes SQLite's integrity check
                          (opened READ-ONLY: nothing is changed, nothing is deleted)
  home plan               mapping/home_plan.json is valid
  guardian alerts         Telegram / SMS configured (only "set" or "not set" is
                          printed, never a token or a number)
  private data            the private_data folder is owner-only
  disk                    enough free space for logs and photos

Nothing here sends data anywhere or downloads anything.
Exit code: 0 with no FAIL, 1 otherwise.
"""
import argparse
import importlib
import os
import platform
import shutil
import sqlite3
import stat
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import platform_audio  # noqa: E402

PASS, WARN, FAIL = "PASS", "WARN", "FAIL"
MARK = {PASS: "✓", WARN: "!", FAIL: "✗"}


class Result:
    def __init__(self, name, status, detail, fix=""):
        self.name, self.status, self.detail, self.fix = name, status, detail, fix


# ------------------------------------------------------------------ checks
def check_python():
    v = sys.version_info
    if v < (3, 9):
        return Result("python", FAIL, f"Python {v.major}.{v.minor}", "Install Python 3.10 or newer.")
    return Result("python", PASS, f"Python {v.major}.{v.minor}.{v.micro} on {platform.system()}")


PACKAGES = [  # (import name, pip name, required)
    ("cv2", "opencv-python", True),
    ("numpy", "numpy", True),
    ("ultralytics", "ultralytics", True),
    ("lap", "lap", False),
    ("speech_recognition", "SpeechRecognition", True),
    ("whisper", "openai-whisper", True),
    ("soundfile", "soundfile", True),
    ("pyaudio", "PyAudio", True),
]


def _can_import(importer, mod):
    try:
        importer(mod)
        return True
    except Exception:              # noqa: BLE001
        return False


def check_packages(importer=importlib.import_module, platform_name=None):
    win = platform_audio.is_windows(platform_name)
    out = []
    for mod, pip, required in PACKAGES:
        try:
            m = importer(mod)
            ver = getattr(m, "__version__", "")
            if mod == "cv2" and ver:
                major, minor = (int(x) for x in ver.split(".")[:2])
                if (major, minor) < (4, 8):
                    out.append(Result(f"package {pip}", FAIL, f"version {ver}",
                                      "pip install -U 'opencv-python>=4.8' (the face models need 4.8+)"))
                    continue
            out.append(Result(f"package {pip}", PASS, ver or "installed"))
        except Exception as e:     # noqa: BLE001  ImportError, or a broken install
            if pip == "PyAudio" and win and _can_import(importer, "sounddevice"):
                out.append(Result("package PyAudio", WARN,
                                  "not installed; using sounddevice fallback",
                                  "Optional: pip install PyAudio (see docs/WINDOWS.md)"))
                continue
            fix = f"pip install {pip}"
            if pip == "PyAudio":
                fix = ("pip install sounddevice PyAudio (see docs/WINDOWS.md)"
                       if win else "brew install portaudio && pip install PyAudio")
            out.append(Result(f"package {pip}", FAIL if required else WARN,
                              f"not importable ({type(e).__name__})", fix))
    try:
        from ocr.config import OCRConfig
        from ocr.ocr_engine import find_tesseract
        tess = find_tesseract(OCRConfig())
    except Exception:              # noqa: BLE001
        tess = shutil.which("tesseract")
    tess_fix = (r"Install Tesseract for Windows into C:\Program Files\Tesseract-OCR"
                if win else "brew install tesseract")
    out.append(Result("tesseract (text reading)", PASS if tess else WARN,
                      "installed" if tess else "not installed: 'read this' will not work",
                      "" if tess else tess_fix))
    return out


def check_models(home=os.path.expanduser("~")):
    out = []
    yolo = [p for p in (os.path.join(ROOT, "yolov8s.pt"), os.path.join(os.getcwd(), "yolov8s.pt"))
            if os.path.exists(p)]
    out.append(Result("model YOLO (yolov8s.pt)", PASS if yolo else WARN,
                      "on disk" if yolo else "not found: downloaded on the first run (needs internet once)",
                      "" if yolo else "Run SENSE once with internet, from the SENSE folder."))
    scene = [p for p in (os.path.join(ROOT, "yolov8n-oiv7.pt"), os.path.join(os.getcwd(), "yolov8n-oiv7.pt"))
             if os.path.exists(p)]
    out.append(Result("model doors/stairs (yolov8n-oiv7.pt)", PASS if scene else WARN,
                      "on disk" if scene else "not found: downloaded on the first run (needs internet once)",
                      "" if scene else "Run SENSE once with internet, from the SENSE folder."))
    wdir = os.path.join(home, ".cache", "whisper")
    have = sorted(f[:-3] for f in os.listdir(wdir) if f.endswith(".pt")) if os.path.isdir(wdir) else []
    if "tiny" in have:
        out.append(Result("model Whisper (English: tiny)", PASS, "cached"))
    else:
        out.append(Result("model Whisper (English: tiny)", WARN, "not cached: downloaded on the first run",
                          "Run SENSE once with internet."))
    try:
        from language_config import DEFAULT_HINDI_MODEL
    except Exception:              # noqa: BLE001
        DEFAULT_HINDI_MODEL = "medium"
    hindi = os.environ.get("SENSE_WHISPER_MODEL_HINDI", DEFAULT_HINDI_MODEL)
    if hindi in have:
        out.append(Result(f"model Whisper (Hindi: {hindi})", PASS, "cached"))
    else:
        out.append(Result(f"model Whisper (Hindi: {hindi})", WARN,
                          "not cached: downloaded the first time you say 'Hindi mode'",
                          "Say 'Hindi mode' once while online."))
    try:
        import face_id
        from mapping import fingerprint
        files = [os.path.join(face_id.MODEL_DIR, v[0]) for v in face_id.MODELS.values()]
        files.append(os.path.join(fingerprint.MODEL_DIR, fingerprint.MODEL_FILE))
        missing = [os.path.basename(f) for f in files if not os.path.exists(f)]
        out.append(Result("models faces + rooms", WARN if missing else PASS,
                          ("missing: " + ", ".join(missing)) if missing else "on disk",
                          "Downloaded on the first run (checksum checked)." if missing else ""))
    except Exception as e:  # noqa: BLE001
        out.append(Result("models faces + rooms", WARN, f"could not check ({type(e).__name__})"))
    return out


def check_camera(index=0, opener=None):
    try:
        import cv2
    except ImportError:
        return [Result("camera", FAIL, "OpenCV is not installed", "pip install opencv-python")]
    win = platform_audio.is_windows()
    cap = opener(index) if opener is not None else platform_audio.open_video_capture(index, cv2)
    try:
        if not cap.isOpened():
            cam_fix = ("Windows Settings > Privacy & security > Camera: allow desktop apps. "
                       "Close other apps using the camera."
                       if win else "System Settings > Privacy & Security > Camera: allow Terminal "
                                   "(or your editor). Close other apps using the camera.")
            return [Result("camera", FAIL, f"camera {index} does not open", cam_fix)]
        frame = None
        for _ in range(10):                      # the first frames are often black
            ok, f = cap.read()
            if ok and f is not None:
                frame = f
        if frame is None:
            restart_msg = ("Unplug and replug the camera, or restart the computer."
                           if win else "Unplug and replug the camera, or restart the Mac.")
            return [Result("camera", FAIL, "opens but gives no picture", restart_msg)]
        h, w = frame.shape[:2]
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        bright = float(gray.mean())
        sharp = float(cv2.Laplacian(gray, cv2.CV_64F).var())
        out = [Result("camera", PASS, f"{w}x{h}")]
        if bright < 45:
            out.append(Result("camera light", WARN, f"very dark (brightness {bright:.0f}/255)",
                              "Switch the room light on: most detection misses happen in dim light."))
        elif bright > 225:
            out.append(Result("camera light", WARN, f"very bright (brightness {bright:.0f}/255)",
                              "Don't point the camera at a window or lamp."))
        else:
            out.append(Result("camera light", PASS, f"brightness {bright:.0f}/255"))
        if sharp < 15:
            out.append(Result("camera focus", WARN, f"blurry or covered (sharpness {sharp:.0f})",
                              "Clean the lens and check nothing covers it."))
        return out
    finally:
        cap.release()


def check_microphone(lister=None, platform_name=None):
    win = platform_audio.is_windows(platform_name)
    try:
        if lister is None:
            names = platform_audio.list_microphones()
        else:
            names = lister()
    except Exception as e:  # noqa: BLE001
        fix = ("pip install sounddevice PyAudio (see docs/WINDOWS.md)"
               if win else "brew install portaudio && pip install PyAudio")
        return [Result("microphone", FAIL, f"cannot list microphones ({type(e).__name__})", fix)]
    if not names:
        perm_fix = ("Plug in a microphone; allow desktop apps in Windows Settings > Privacy & security > Microphone."
                    if win else "Plug in a microphone; allow Terminal in System Settings > Privacy > Microphone.")
        return [Result("microphone", FAIL, "no input device", perm_fix)]
    return [Result("microphone", PASS, f"{len(names)} device(s), e.g. {names[0]}")]


def check_speech(runner=subprocess.run, which=shutil.which, platform_name=None):
    win = platform_audio.is_windows(platform_name)
    if not platform_audio.has_speech(platform=platform_name, which=which):
        if win:
            return [Result("speech", FAIL, "Windows PowerShell speech not found",
                           "Ensure Windows PowerShell (powershell.exe) is available on PATH.")]
        return [Result("speech", FAIL, "macOS `say` not found", "SENSE speaks with macOS `say`: run it on a Mac.")]
    try:
        from multilingual_tts import HINDI_VOICE
        voices = platform_audio.list_voices(platform=platform_name, run_fn=runner)
    except Exception as e:  # noqa: BLE001
        return [Result("speech", WARN, f"could not list voices ({type(e).__name__})")]
    label = "Windows speech" if win else "`say`"
    res = [Result("speech", PASS, f"{label} with {len(voices)} voices")]
    english = [v for v, loc in voices.items() if loc.lower().startswith("en")]
    en_fix = ("Windows Settings > Time & language > Speech > Add voices"
              if win else "System Settings > Accessibility > Spoken Content > System voice")
    res.append(Result("voice English", PASS if english else WARN,
                      english[0] if english else "no English voice",
                      "" if english else en_fix))
    hindi = platform_audio.find_hindi_voice(voices, preferred=HINDI_VOICE, platform=platform_name)
    if win:
        res.append(Result("voice Hindi", PASS if hindi else WARN,
                          hindi if hindi else "not installed: Hindi mode will speak English",
                          "" if hindi else "Windows Settings > Time & language > Speech > Add voices > Hindi"))
    else:
        res.append(Result(f"voice Hindi ({HINDI_VOICE})", PASS if hindi else WARN,
                          hindi if hindi else "not installed: Hindi mode will speak English",
                          "" if hindi else "System Settings > Accessibility > Spoken Content > System voice > "
                                           "Manage Voices > Hindi > Lekha"))
    return res


def db_path():
    return os.path.abspath(os.environ.get("SENSE_DB_PATH") or os.path.join(ROOT, "sense_memory.db"))


def check_database(path=None):
    path = path or db_path()
    if not os.path.exists(path):
        return [Result("database", WARN, "no sense_memory.db yet: SENSE creates it on the first run")]
    try:
        conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True)     # read-only: never changes it
        try:
            ok = conn.execute("PRAGMA quick_check").fetchone()[0]
            tables = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")]
            counts = {}
            for t in ("environmental_memory", "personal_instances", "rooms", "face_embeddings"):
                if t in tables:
                    counts[t] = conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
        finally:
            conn.close()
    except sqlite3.Error as e:
        return [Result("database", FAIL, f"cannot open ({e})",
                       "Do NOT delete it. Copy it somewhere safe and ask for help.")]
    size = os.path.getsize(path) / 1e6
    if ok != "ok":
        return [Result("database", FAIL, f"integrity check: {ok}",
                       "Do NOT delete it. Make a copy first: sqlite3 sense_memory.db '.recover' > fix.sql")]
    detail = f"{size:.1f} MB, {len(tables)} tables" + (
        ", " + ", ".join(f"{k} {v}" for k, v in counts.items()) if counts else "")
    return [Result("database", PASS, detail)]


def check_plan():
    try:
        from mapping.floorplan import FloorPlan
        p = FloorPlan.load()
        return [Result("home plan", PASS, f"{len(p.rooms)} rooms, {len(p.places)} places")]
    except FileNotFoundError:
        return [Result("home plan", WARN, "no home_plan.json: 'take me to the kitchen' is off")]
    except Exception as e:  # noqa: BLE001
        return [Result("home plan", FAIL, f"{type(e).__name__}: {e}",
                       "Fix mapping/home_plan.json; check with: python -m mapping.floorplan check")]


def check_guardian(env=None, base=None):
    try:
        from sos import config
        cfg = config.load(base, env)
        tg, sms = config.telegram_ready(cfg), config.sms_ready(cfg)
    except Exception as e:  # noqa: BLE001
        return [Result("guardian alerts", WARN, f"could not read settings ({type(e).__name__})")]
    if tg or sms:
        ways = ", ".join(w for w, on in (("Telegram", tg), ("SMS", sms)) if on)
        return [Result("guardian alerts", PASS, f"set: {ways}")]
    no_guard = ("not set: SOS works locally, but no guardian is messaged"
                if platform_audio.is_windows() else "not set: SOS works on the Mac, but no guardian is messaged")
    return [Result("guardian alerts", WARN, no_guard,
                   "Dashboard > Settings, or set SENSE_TELEGRAM_BOT_TOKEN and SENSE_TELEGRAM_CHAT_ID.")]


def check_private_dir(platform_name=None):
    from guardian import paths
    d = paths.private_dir()
    if not os.path.isdir(d):
        return [Result("private data", PASS, "no private_data folder yet")]
    if platform_audio.is_windows(platform_name):
        return [Result("private data", PASS,
                       "present (Windows NTFS: POSIX 0700 permissions do not apply; use a private user account)")]
    mode = stat.S_IMODE(os.stat(d).st_mode)
    if mode & 0o077:
        return [Result("private data", WARN, f"folder is readable by others (mode {mode:o})",
                       f"chmod 700 '{d}'")]
    return [Result("private data", PASS, "owner-only")]


def check_disk(path=ROOT):
    free = shutil.disk_usage(path).free / 1e9
    if free < 0.5:
        return [Result("disk", FAIL, f"{free:.1f} GB free", "Free some space: SENSE saves photos and logs.")]
    if free < 2:
        return [Result("disk", WARN, f"{free:.1f} GB free", "Free some space before a long session.")]
    return [Result("disk", PASS, f"{free:.0f} GB free")]


# ------------------------------------------------------------------ main
def run(quick=False, camera=0):
    results = [check_python()]
    results += check_packages()
    results += check_models()
    if not quick:
        results += check_camera(camera)
        results += check_microphone()
        results += check_speech()
    results += check_database()
    results += check_plan()
    results += check_guardian()
    results += check_private_dir()
    results += check_disk()
    return results


def show(results):
    width = max(len(r.name) for r in results)
    lines = []
    for r in results:
        lines.append(f" {MARK[r.status]} {r.status}  {r.name.ljust(width)}  {r.detail}")
        if r.fix and r.status != PASS:
            lines.append(f"{'':{width + 10}}→ {r.fix}")
    fails = sum(r.status == FAIL for r in results)
    warns = sum(r.status == WARN for r in results)
    lines.append("")
    lines.append("READY" if not fails else "NOT READY" + f": {fails} problem(s) to fix")
    lines[-1] += f" ({warns} warning(s))" if warns else ""
    return "\n".join(lines)


def main(argv=None):
    platform_audio.ensure_utf8_console()
    ap = argparse.ArgumentParser(description="Is this computer ready to run SENSE?")
    ap.add_argument("--quick", action="store_true", help="skip camera, microphone and voices")
    ap.add_argument("--camera", type=int, default=0)
    a = ap.parse_args(argv)
    results = run(a.quick, a.camera)
    print(show(results))
    return 1 if any(r.status == FAIL for r in results) else 0


if __name__ == "__main__":
    sys.exit(main())
