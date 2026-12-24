# Running SENSE on Windows 10/11

SENSE was originally built for macOS and now also runs on Windows 10/11 via
[platform_audio.py](../platform_audio.py) (built-in Windows speech and system sounds).
macOS behaviour is unchanged.

## 1. Install into a virtual environment

Open PowerShell inside the project folder and create `.venv`:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
```

### Windows-specific dependencies

- **Microphone (`PyAudio` or `sounddevice`):** If `pip install PyAudio` fails with *"Microsoft Visual C++ 14.0 or greater is required"* (common on Python 3.14+), run `pip install sounddevice` instead. `sounddevice` ships a prebuilt Windows wheel bundling PortAudio (no compiler needed), and SENSE uses it automatically as a drop-in fallback (set `SENSE_MIC_INDEX=<n>` if you need to pick a non-default microphone).
- **`openai-whisper`, `soundfile`, & `ffmpeg`:** `pip install openai-whisper soundfile` installs local Whisper decoding; also install **`ffmpeg`** on `PATH` (`winget install Gyan.FFmpeg`, then open a new terminal).
- **Tesseract (optional, for `"read this"` OCR):** Install Tesseract for Windows (`winget install UB-Mannheim.TesseractOCR`) into `C:\Program Files\Tesseract-OCR\tesseract.exe` (or `C:\Program Files (x86)\Tesseract-OCR\tesseract.exe`, or add it to `PATH`).
- **Ollama (optional, for offline free-form Q&A):** Install Ollama for Windows (`https://ollama.com`). Windows 10/11 already includes `curl.exe`.

## 2. Check readiness with `doctor.py`

```powershell
python tools/doctor.py --quick   # packages, models, database, disk (no camera/mic)
python tools/doctor.py           # full check including camera, mic, and Windows voices
```

## 3. Run SENSE (webcam or phone camera)

```powershell
python sense_master.py                                         # webcam 0
python sense_master.py --source "http://<phone-ip>:8080/video" # phone Wi-Fi camera
python sense_master.py --source clip.mp4                       # replay a recorded clip
```

For phone streams, connect your Windows PC to the phone's hotspot at 720p, and calibrate distance with `python tools/validate_distance.py --images calib --person-height 1.70 --save`.

## 4. Known differences from macOS

- **Speech output:** Uses Windows built-in `System.Speech.Synthesis` (and Windows OneCore / `Windows.Media.SpeechSynthesis` fallback when selecting a named or Hindi voice) via a hidden PowerShell process that is started once and kept ready (`speech_worker.py`), instead of macOS `say`. If it is not ready or gets stuck, SENSE starts a separate process for that sentence.
- **Hindi / Hinglish voices & recognition:** With an NVIDIA card, one Whisper model on the card answers in every language (see section 5). Without one, Hindi uses `small` on the processor. Instead of macOS `Lekha`, SENSE uses any installed SAPI5 or OneCore Windows voice whose locale starts with `hi` (such as `hi-IN`). If none is installed, Hindi mode still understands Hindi questions and answers in English; add a Hindi voice in **Windows Settings → Time & language → Speech → Add voices**.
- **Audio cues (earcons):** Uses Windows system sound aliases via `winsound` (`PlaySound(..., SND_ASYNC)`) instead of macOS `Tink.aiff` and `Ping.aiff`.
- **Private folder permissions:** POSIX `0700` / `0600` permission modes do not apply on Windows NTFS; keep `private_data/` and `sense_memory.db` inside a private Windows user account.

## 5. With an NVIDIA graphics card

SENSE checks the card when it starts and prints what it chose:

| | No NVIDIA card | NVIDIA card |
| --- | --- | --- |
| Objects | `yolov8s`, every 3rd picture while you move | `yolo26m`, every picture |
| Doors and stairs | `yolov8n-oiv7` | `yolov8m-oiv7` |
| Speech recognition | Whisper `tiny` (Hindi `small`) | Whisper `turbo`, or `small` when less memory is free |

- **Close other programs that use the card** (Chrome, games) before starting SENSE. `turbo` needs about
  2.3 GB free after the camera models are loaded; Chrome alone can take 4 GB. The line
  `Whisper ... running as 'turbo' on the NVIDIA card` tells you it fitted.
- Download the bigger speech model once: `python -m language_config prepare` (1.6 GB).
- PyTorch must be the CUDA build. `python -c "import torch; print(torch.cuda.is_available())"` must print
  `True`; if not, install it from https://pytorch.org/get-started/locally/.
- Plug the laptop in and choose **Settings > System > Power > Best performance**.
- `python tools/camera_speed.py --source ...` shows how many pictures a second a webcam or phone delivers.
- To go back to the small models: `SENSE_GPU_MODELS=off`, and `SENSE_WHISPER_BACKEND=cpu`.

## 6. Run the tests

```powershell
python -m unittest discover -s tests -v
python tools/run_checks.py
```

On Windows, tests that specifically assert POSIX `0700`/`0600` permission bits are skipped (`unittest.skipIf`). One pre-existing test in `reminders/tests/` (`test_restart_says_recently_missed`) may error during temp SQLite cleanup on Windows due to open-handle locking.
