# Windows Compatibility Audit (`sense_master.py` and imported modules)

Read-only audit of `sense_master.py` and the modules it imports, identifying remaining macOS/POSIX assumptions on Windows 10/11 after Tasks 1–3. No code was edited in this task.

> **Uncertainty note:** Items that depend on real Windows hardware/drivers (USB webcam `MSMF` vs `DSHOW` open delay, `PyAudio` device enumeration/sample rates, and Windows `powershell.exe` startup latency) are marked **unsure** where not tested on live audio/camera devices.

---

## 1. Console Encoding of Emoji in `print()` on Windows

### 1.1 Emoji `print()` crashes with `UnicodeEncodeError` under `cp1252` / legacy Windows consoles
- **Severity:** High
- **Location:** `sense_master.py:91, 94, 127, 167, 171, 173, 209, 213, 219, 319, 342, ...` and most imported modules (`memory_db.py:128`, `camera_guard.py:104`, `face_id.py:84`, `guardian/unknown_tracker.py:158`, `ocr/ocr_controller.py:115`, `mapping/manager.py:192`, `personal/manager.py:115`, `whereabouts/tracker.py:135`, `reminders/manager.py:354`, `portal/server.py:355`)
- **Evidence:**
  ```python
  print(f"🚪 Door/stairs detection on: {sorted(set(scene_hazards.class_ids.values()))}")  # sense_master.py:91
  print(f"\n🔊 SENSE: '{spoken}'")                                                       # sense_master.py:319
  ```
  Verified directly in `.venv` on Windows with `PYTHONIOENCODING=cp1252`:
  `UnicodeEncodeError: 'charmap' codec can't encode character '\U0001f50a' in position 0: character maps to <undefined>`.
- **Impact:** While modern Windows Terminal / PowerShell 7 often defaults to UTF-8, running under `cmd.exe`, legacy code pages (`cp1252`/`cp437`), or redirected stdout (`python sense_master.py > log.txt`) without `PYTHONUTF8=1` crashes `sense_master.py` on its first emoji `print()`.
- **Suggested fix:** Reconfigure `sys.stdout` and `sys.stderr` with `reconfigure(encoding="utf-8", errors="replace")` (when supported) at startup via a helper in `platform_audio.py`.

---

## 2. Camera Backend & Delays on Windows (`cv2.VideoCapture`)

### 2.1 Default Windows OpenCV camera backend (`CAP_MSMF`) can stall for seconds on local webcams
- **Severity:** High (**unsure** of exact open latency on target user's webcam hardware)
- **Location:** `sense_master.py:105, 122`, `tools/doctor.py:138`
- **Evidence:**
  ```python
  camera = cv2.VideoCapture(video_source)                              # sense_master.py:105
  camera_guard = CameraGuard(
      camera,
      lambda: cv2.VideoCapture(video_source),                          # sense_master.py:122
      ...
  )
  ```
- **Impact:** On Windows, `cv2.VideoCapture(0)` with no backend flag selects `CAP_MSMF` (Microsoft Media Foundation) first. Depending on the webcam driver, `CAP_MSMF` can take 5–30 seconds to initialize or stall on reopen (`CameraGuard` retries every 2 s), whereas `CAP_DSHOW` typically opens local USB/laptop cameras much faster. (Network URLs `http://` / `rtsp://` require the default `CAP_FFMPEG` backend and must *not* use `CAP_DSHOW`.)
- **Suggested fix:** For integer webcam indices on Windows (`not is_network_source(video_source)`), allow choosing `cv2.CAP_DSHOW` (or trying `CAP_DSHOW` / configuring via `SENSE_CAMERA_BACKEND` inside a helper in `platform_audio.py` or `camera_guard.py`), while leaving network URLs and video files on default/`CAP_FFMPEG`.

---

## 3. Microphone & `PyAudio` Device Selection on Windows

### 3.1 `sr.Microphone()` uses PortAudio default device/rate with no index override; mic error copy is macOS-specific
- **Severity:** High (**unsure** on live mic hardware; `PyAudio` was not built in this environment)
- **Location:** `sense_master.py:1540, 1602-1603`, `ear_errors.py:23-25`, `multilingual_tts.py:218-220`
- **Evidence:**
  ```python
  with sr.Microphone() as source:                                      # sense_master.py:1540
  ...
  print("   ⚠️ The microphone recorded almost silence. Check System Settings -> Sound -> Input "
        "(the right microphone, input volume up) and Privacy & Security -> Microphone.")  # sense_master.py:1602-1603

  MIC_GUIDE = ("I still can't use the microphone. Check that it is connected, and that "
               "Terminal is allowed to use it in System Settings, Privacy and Security, "
               "Microphone. Obstacle warnings still work.")             # ear_errors.py:23-25
  ```
- **Impact:**
  1. On Windows, PortAudio lists multiple APIs (MME, DirectSound, WASAPI, WDM-KS) and virtual/Bluetooth hands-free devices; `sr.Microphone()` without `device_index` can pick a disabled/wrong default or fail sample-rate negotiation on some headsets.
  2. When the mic fails or is silent, `sense_master.py:1602`, `ear_errors.py:23-25`, and `multilingual_tts.py:218-220` still direct Windows users to macOS `"System Settings -> Privacy & Security -> Microphone"` / `"Terminal"`.
- **Suggested fix:** Support an optional `SENSE_MIC_INDEX` environment variable in `sr.Microphone(device_index=...)`, and provide Windows-appropriate microphone settings text via `platform_audio.py`.

---

## 4. Paths with `"/"`, Case Sensitivity, `os.fork`, and Signals

### 4.1 Residual `EARCON` macOS path constant in `sense_master.py`
- **Severity:** Low
- **Location:** `sense_master.py:1511`
- **Evidence:**
  ```python
  EARCON = "/System/Library/Sounds/Tink.aiff"   # short macOS sound: "speak now"
  ```
- **Impact:** Unused at runtime since Task 1 moved earcon playback into `platform_audio.play_earcon("listen")`, so it causes no crash—only leftover macOS-specific dead configuration (kept because `tests/test_ear_errors.py:117` passes `"EARCON"` in its `ns` dict).
- **Suggested fix:** Remove `EARCON` from `sense_master.py` once `tests/test_ear_errors.py` no longer references it.

### 4.2 Other `"/"` paths, `os.fork`, signals, and case sensitivity
- **Paths with `"/"`:** `ocr/config.py:18-20` lists `/opt/homebrew/bin/tesseract`, `/usr/local/bin/tesseract`, `/usr/bin/tesseract` alongside the Windows `C:\Program Files\...` paths (harmless; `find_tesseract` skips missing paths). `interactive/local_llm.py:85, 114, 126` uses HTTP URL paths (`"/api/tags"`, `"/api/generate"`), which are platform-independent. All disk paths across `memory_db.py`, `face_id.py`, `guardian/paths.py`, `mapping/floorplan.py`, `ocr/ocr_engine.py`, `sos/config.py`, and `sos/trigger.py` use `os.path.join()`.
- **`os.fork` and signals:** No occurrences of `os.fork`, `signal.`, or `os.kill` exist in `sense_master.py` or any imported module. All background work uses `subprocess.Popen` or the single `threading.Thread` listener.
- **Case sensitivity:** No colliding mixed-case filenames were found. In `guardian/paths.py:60-62`, `os.path.dirname(path) != folder` compares `os.path.realpath()` outputs; on Windows, `os.path.normcase()` is safer against drive-letter or casing differences if callers pass unnormalized `private_base` strings (**unsure** on mapped/subst drives).

---

## 5. Additional Windows / POSIX Assumptions Found

### 5.1 `ocr/ocr_controller.py` tells Windows users to run `brew install tesseract`
- **Severity:** Medium
- **Location:** `ocr/ocr_controller.py:62-63, 124`
- **Evidence:**
  ```python
  UNAVAILABLE_REPLY = ("Text reading is not set up. Install Tesseract with: brew install tesseract, "
                       "then restart SENSE.")
  ...
  log("📖 Text reading off: Tesseract not found. Install it with: brew install tesseract")
  ```
- **Impact:** If a Windows user runs `"read this"` without Tesseract installed, SENSE tells them to run `brew install tesseract`.
- **Suggested fix:** Obtain the install instruction from `platform_audio.py` (or phrasing that doesn't assume Homebrew on Windows).

### 5.2 `tools/smoke_run.py` intercepts `["say", ...]`, not Windows PowerShell speech
- **Severity:** Medium
- **Location:** `tools/smoke_run.py:89-98`
- **Evidence:**
  ```python
  def _popen(cmd, *a, **k):
      if cmd and cmd[0] == "say":
          spoken.append((state["n"], cmd[-1]))
          return _FakeProc()
      return _real_popen(cmd, *a, **k)
  ```
- **Impact:** After Task 1, running `tools/smoke_run.py` on Windows executes `sense_master.py` with `platform_audio.speak_command()` returning `["powershell", ..., "-EncodedCommand", ...]`. `_popen` will not intercept it, so `smoke_run.py` will neither record `spoken` sentences nor suppress real PowerShell TTS on Windows.
- **Suggested fix:** Have `tools/smoke_run.py` stub `platform_audio` (or pass `platform="darwin"` / intercept `platform_audio.speak_command`) when running headless video checks.

### 5.3 `Ctrl+C` (`KeyboardInterrupt`) on Windows skips `memory_db.close()`, `personal_items.flush()`, and `camera_guard.release()`
- **Severity:** Medium
- **Location:** `sense_master.py:1676-2229`
- **Evidence:**
  ```python
  while True:
      ...
  # Save the learned appearance of every named object identity, then close the DB
  ...
  personal_items.flush()
  memory_db.close()
  ...
  camera_guard.release()
  ```
- **Impact:** The main loop has no `try ... finally:`. Pressing `Ctrl+C` in PowerShell raises `KeyboardInterrupt` and exits before flushing `personal_items`, saving `resolver.entities`, closing `sense_memory.db` (leaving `-wal`/`-shm` uncheckpointed), or releasing the webcam.
- **Suggested fix:** Wrap the `while True:` loop in `try: ... except KeyboardInterrupt: pass finally: ...` covering lines 2217–2229.

### 5.4 SQLite open-file locking (`PermissionError: [WinError 32]`) in `reminders/tests/test_reminders.py`
- **Severity:** Low (test-only; explains the 1 remaining Windows baseline failure)
- **Location:** `reminders/tests/test_reminders.py:236-253`
- **Evidence:**
  ```python
  r2 = Reminders(sqlite3.connect(path), clock=later)
  ...
  r3 = Reminders(sqlite3.connect(path), clock=much_later)
  self.assertIsNone(r3.startup())
  ```
- **Impact:** `r2.conn` and `r3.conn` are not closed before `with tempfile.TemporaryDirectory() as d:` exits. POSIX allows unlinking open files, whereas Windows raises `PermissionError: [WinError 32]`.
- **Suggested fix:** Close `r2.conn.close()` and `r3.conn.close()` (e.g., via `contextlib.closing` or `addCleanup`) in that test.

### 5.5 Unused legacy prototype files in project root
- **Severity:** Info (out of active path, not edited per Task 1 instructions)
- **Location:** `voice_sense.py`, `reliable_sense.py`, `spatial_sense.py`, `sense_assistant.py`, `speak_movement.py`, `temporal_memory.py`
- **Note:** As documented in `README.md`, these earlier prototypes are unused by `sense_master.py` and still contain direct macOS `say` / `killall` calls.
