# Phone Camera Audit (`sense_master.py` and imported modules)

Read-only audit of `sense_master.py` and the local modules it imports, focused on using a phone Wi-Fi video stream (`--source http://...` / `rtsp://...`) in place of a built-in laptop webcam. No code fixes were applied.

> **Scope note:** Where behaviour depends on a specific phone streaming app or OpenCV FFmpeg/AVFoundation backend (e.g., whether the stream emits EXIF rotation metadata or raw rotated pixels, or exact socket timeout defaults on a given OS build), this report marks it **unsure** rather than guessing.

---

## 1. Slow or Dropped Network Frames (Freezes, Crashes, Wrong Warnings)

### 1.1 Blocking `cv2.VideoCapture`, `grab()`, and `read()` with no open/read timeout
- **Severity:** High
- **Location:** `sense_master.py:104, 116, 121`, `camera_guard.py:93-97, 126`
- **Evidence:**
  ```python
  camera = cv2.VideoCapture(video_source)          # sense_master.py:104
  ret, old_frame = camera.read()                   # sense_master.py:116
  for _ in range(self.stream_drop):                # camera_guard.py:94-97
      if not self.camera.grab():
          break
  ok, frame = self.camera.read()
  ```
- **Risk:** OpenCV network backends (FFmpeg/GStreamer) can block inside `VideoCapture(url)`, `grab()`, or `read()` for many seconds when Wi-Fi stalls or a stream freezes. Because `sense_master.py` runs all video I/O on the single main thread, any stall freezes `process_voice_queue()`, `cv2.waitKey()` (`space` / `q`), `LoomingDetector`, `notifier.tick()`, and reminders. Calling `grab()` up to `stream_drop` (default 2) times also multiplies blocking waits if a slow HTTP/MJPEG stream delivers frames on demand.
- **Suggested fix:** Set `cv2.CAP_PROP_OPEN_TIMEOUT_MSEC` and `cv2.CAP_PROP_READ_TIMEOUT_MSEC` in `configure_capture()` where accepted by the backend, verify `camera.isOpened()` before reading, and stop the `grab()` loop early if a single `grab()` call exceeds a small wall-clock budget (e.g., 20–30 ms). (Unsure which OpenCV build/backend honors both timeout properties on every platform; needs testing on the target Mac.)

### 1.2 Initial frame read bypasses `CameraGuard` and exits immediately
- **Severity:** High
- **Location:** `sense_master.py:116-118, 127`
- **Evidence:**
  ```python
  ret, old_frame = camera.read()
  if not ret:
      raise SystemExit(f"Could not read from video source: {args.source}")
  ```
- **Risk:** If the phone stream takes a moment to start or drops its first frame, SENSE exits at startup before speaking any helpful diagnostic. Also, if `ret` is `True` while `old_frame` is `None`, line 127 (`cv2.cvtColor(old_frame, cv2.COLOR_BGR2GRAY)`) crashes with `cv2.error`.
- **Suggested fix:** Check `if not ret or old_frame is None:`, and for `is_live_source(video_source)` let `CameraGuard` enter its `"waiting"` / reconnect loop instead of raising `SystemExit` on the first failed read.

### 1.3 Optical-flow crash on dynamic stream resolution changes and stale state across transient drops
- **Severity:** High
- **Location:** `sense_master.py:1702-1704, 1724-1725`, `camera_guard.py:100-111`
- **Evidence:**
  ```python
  if cam_state == "recovered":
      p0 = None                  # a fresh picture: restart optical flow from it
      old_gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
  ...
  if p0 is not None and len(p0) > 0:
      p1, st, err = cv2.calcOpticalFlowPyrLK(old_gray, frame_gray, p0, None, **lk_params)
  ```
- **Risk:**
  1. Phone streams can change frame size mid-run (adaptive bitrate or phone rotated portrait/landscape). If `frame_gray.shape != old_gray.shape`, `cv2.calcOpticalFlowPyrLK` raises `cv2.error` (`prev.size() == next.size()` assertion failure) and crashes SENSE.
  2. Transient drops of 1–4 frames (`fails < retry_reads`, `cam_state == "waiting"`) do **not** emit `"recovered"` when frames resume (`camera_guard.py:100-106`), so `sense_master.py:1702` never resets `p0` or `old_gray`. Tracking `p0` across a multi-frame gap can produce wrong `camera_dx`/`heading_dx` jumps or wrong `shift_since_coco`/`shift_since_scene` offsets (`sense_master.py:1762-1765`).
- **Suggested fix:** Before `calcOpticalFlowPyrLK`, check `if old_gray.shape != frame_gray.shape:` and reset `p0 = None`, `old_gray = frame_gray.copy()`, `looming.prev = None`, `turn_estimator.prev = None`. Also track whether the previous loop iteration was `"waiting"` and reset `p0` on the next `"frame"`.

### 1.4 `CameraGuard` still calls `grab()` and `read()` on every 30 ms `"waiting"` tick during reconnect cooldown
- **Severity:** Medium
- **Location:** `camera_guard.py:93-97, 118-128`, `sense_master.py:1683, 1695`
- **Evidence:**
  ```python
  # camera_guard.py:93-97 runs unconditionally on every read() call:
  for _ in range(self.stream_drop):
      if not self.camera.grab():
          break
  ok, frame = self.camera.read()
  ```
- **Risk:** Once `lost_since` is set, SENSE waits `reopen_every_s = 2.0` seconds before reopening, while `sense_master.py:1695` loops every ~30 ms (`cv2.waitKey(30)`). Calling `grab()` + `read()` on a broken network capture ~66 times between reopens can repeatedly block the main thread and freeze `space` voice input.
- **Suggested fix:** When `self.lost_since is not None` and `now - self.last_reopen < self.reopen_every_s`, return `("waiting", None, None)` immediately without calling `grab()`/`read()`, or only probe on the reopen tick.

### 1.5 Low/variable FPS breaks door-distance filter settling, silently disables `LoomingDetector`, and slows YOLO confirmation
- **Severity:** Medium
- **Location:** `sense_master.py:1757-1760, 1786, 1908`, `hazards.py:48-50, 77, 106-123, 202`, `door_distance.py:246, 304`
- **Evidence:**
  ```python
  # hazards.py:50, 77
  MAX_DT = 0.25                 # skip if the loop stalled (dt unreliable)
  if prev is None or dt <= 0 or dt > self.MAX_DT:
      self.streak = 0
      return None

  # hazards.py:202
  if not self.class_ids or frame_count % self.EVERY_N:   # EVERY_N = 5
      return None

  # door_distance.py:246
  if self.x is None or now - self.last_accept_t > FRESH_S:   # FRESH_S = 1.0
      self.reset(z, now)
  ```
- **Risk:**
  - If a Wi-Fi stream drops below **4 fps** (`frame_dt > 0.25 s`), `LoomingDetector.update()` resets `self.streak = 0` on every frame and **silently disables** wall/unlabelled-obstacle looming warnings.
  - Because `SceneHazardDetector` runs only every `EVERY_N = 5` frames (`hazards.py:202`), at `< 5` fps the gap between door checks exceeds `FRESH_S = 1.0` s (`door_distance.py:246`), causing `LogRangeFilter` to reset on every detection and never accumulate `MIN_CONSISTENT = 3` readings—so door distance stays `"cannot estimate its distance reliably"`.
  - When moving, `should_run_yolo = camera_is_stable or (frame_count % 3 == 0)` (`sense_master.py:1786`) reduces YOLO to 1/3 of the stream FPS, so `MIN_FRAMES_TO_CONFIRM = 4` (`sense_master.py:1908`) can delay confirming new objects by several seconds.
- **Suggested fix:** Gate `SceneHazardDetector` and `should_run_yolo` by elapsed time (e.g., run at least every `0.2`–`0.25` s regardless of `frame_count`) in addition to frame modulo, and document the minimum ~5 fps requirement for `LoomingDetector` and `door_distance`.

### 1.6 Stale `raw_frame` and crop dicts remain populated during camera loss
- **Severity:** Medium
- **Location:** `sense_master.py:794, 1688-1701, 1802-1805`
- **Evidence:**
  ```python
  if cam_state == "waiting":
      ...
      continue
  ...
  # line 794 (called inside process_voice_queue() at line 1679):
  frame=globals().get("raw_frame")
  ```
- **Risk:** During a 1–120 s camera outage (`cam_state == "waiting"`), `raw_frame`, `active_people_crops`, `active_object_crops`, and `weak_object_crops` are never cleared. Saying `"help me"` attaches an outdated pre-outage frame as the SOS snapshot, and `"this is Sneha"` or `"this is my phone"` can enroll/memorize a person/item who is no longer in front of the camera.
- **Suggested fix:** Clear `active_people_crops`, `active_object_crops`, `weak_object_crops`, and set `raw_frame = None` once `camera_guard.lost_since is not None`.

---

## 2. Laptop Webcam Assumptions (Resolution, Aspect Ratio, Orientation, FOV, Frame Rate)

### 2.1 Hardcoded 65° horizontal FOV in heading estimation and spatial geometry (ignores `FOCAL_RATIO` and portrait orientation)
- **Severity:** High
- **Location:** `sense_master.py:1753-1754`, `spatial.py:25, 34-40, 69-71`, `distance.py:39, 90-97`
- **Evidence:**
  ```python
  # sense_master.py:1753-1754
  cumulative_camera_heading = spatial.wrap_angle(
      cumulative_camera_heading + turn_estimator.add_turn(-heading_dx * (65.0 / float(frame_width))))

  # spatial.py:25
  CAMERA_FOV_DEG = 65.0  # same assumption as the heading code in sense_master.py

  # distance.py:90-97
  def focal_px(frame_width, hfov_deg=DEFAULT_HFOV_DEG, focal_ratio=None):
      if focal_ratio:
          return focal_ratio * frame_width
      return (frame_width / 2.0) / math.tan(math.radians(hfov_deg) / 2.0)
  ```
- **Risk:**
  1. Phone cameras commonly have wider lenses (~70°–78° landscape, ~100°+ ultra-wide) or **narrower horizontal FOV in portrait** (~40°–50° across the short 9:16 edge). Even after calibrating `FOCAL_RATIO`, `sense_master.py:1754` and `spatial.py` still hardcode `65.0°`, causing cumulative heading drift, wrong turn degrees (`"turn about 90 degrees"`), and wrong `is_in_view` decisions (`GONE` vs `OUT_OF_VIEW`).
  2. In **portrait** mode (e.g., `720x1280`), `focal_px(frame_width, focal_ratio=FOCAL_RATIO)` scales `f_px` by `frame_width` (`720` instead of `1280`), assuming `65°` horizontal FOV on the narrow width. That underestimates `f_px` and **underestimates all monocular distances by ~44%** when calibrated in landscape (or uncalibrated at 65° HFOV).
- **Suggested fix:** Derive `hfov_deg = math.degrees(2 * math.atan(0.5 / FOCAL_RATIO))` when calibrated and pass it into `spatial` and `sense_master.py:1754`; store calibration relative to `max(frame_width, frame_height)` or recalibrate per orientation.

### 2.2 Upper-half background optical-flow region assumes landscape framing
- **Severity:** Medium
- **Location:** `sense_master.py:1716-1717`, `heading_fusion.py:49, 95`
- **Evidence:**
  ```python
  # sense_master.py:1716-1717
  bg_mask = np.zeros((frame_height, frame_width), dtype=np.uint8)
  bg_mask[0:int(frame_height * 0.45), :] = 255

  # heading_fusion.py:49, 95
  TOP_FRACTION = 0.5
  top = gray[: int(h * self.TOP_FRACTION)]
  ```
- **Risk:** In portrait mode (9:16), the top 45–50% of the frame captures mostly plain ceiling or sky, leaving few corners for `goodFeaturesToTrack` and weak texture for `phaseCorrelate`, which degrades turn tracking.
- **Suggested fix:** Expand the background mask vertically (e.g., top 60–65%) when `frame_height > frame_width` (portrait).

### 2.3 Motion and size thresholds use unscaled pixels/frame (assumes ~30 fps, ~640–1280 px webcam)
- **Severity:** Medium
- **Location:** `sense_master.py:112-113, 1771, 2055-2063, 2183-2193, 2206`, `heading_fusion.py:51-52`, `face_id.py:57`, `identity.py:63`
- **Evidence:**
  ```python
  # sense_master.py:1771
  is_camera_moving = camera_speed > 3.0
  # heading_fusion.py:51-52
  BIG_MOVE_PX = 30.0        # full-resolution pixels per frame
  STILL_PX = 2.0
  # identity.py:63
  PROXIMITY_RADIUS_PX = 200
  ```
- **Risk:**
  - `camera_speed > 3.0` is pixels **per frame**, not pixels/sec or deg/sec. At 5–10 fps over Wi-Fi, slow walking/swaying exceeds 3 px/frame (`camera_is_stable = False`), blocking `live_memory`, `events`, `whereabouts`, `personal`, and `mapping`. Conversely, at 60 fps or low resolution (480p), faster turns stay under `3.0` px/frame (`camera_is_stable = True`), storing blurry/moving observations.
  - `cv2.imshow("SENSE Master Assistive System", frame)` (`sense_master.py:2206`) displays the raw unscaled frame; a 1080p portrait (`1080x1920`) or 4K phone stream overflows a laptop screen, and fixed-size HUD text (`fontScale=0.55–0.7`) becomes tiny or clipped.
- **Suggested fix:** Express motion thresholds in `deg/s` or resolution-normalized `px/s` (`* (1280.0 / frame_width) / max(frame_dt, 1e-3)`), scale `PROXIMITY_RADIUS_PX` by `frame_width`, and resize only the display copy before `cv2.imshow`.

### 2.4 Sideways phone orientation / missing rotation handling breaks left/right, face detection, and furniture geometry
- **Severity:** Medium
- **Location:** `sense_master.py:1707, 1915`, `face_id.py:108-109, 188`, `whereabouts/furniture.py:32, 45-52`, `guardian/unknown_tracker.py:224`
- **Evidence:**
  ```python
  # face_id.py:188
  y2 = min(y2, y1 + max(int((x2 - x1) * 1.6), 40))    # head is in the upper part
  # whereabouts/furniture.py:32
  cx, bottom = g.bottom_centre(item_box)
  ```
- **Risk:** OpenCV `VideoCapture` over HTTP/RTSP may not auto-rotate frames if a phone app sends raw sensor orientation with rotation metadata (unsure—depends on the phone streaming app and OpenCV build). If frames arrive rotated 90°/270°, `spatial.pixel_to_angle` maps vertical positions to `"on your left"` / `"on your right"`, `FaceID` crops the wrong side of the person box and fails its upright yaw check, and `whereabouts/furniture.py` cannot detect items resting on tables.
- **Suggested fix:** Add an optional `--rotate 0|90|180|270` flag (applied right after `camera_guard.read()`) and remind users to verify the HUD preview is right-side up.

### 2.5 `tools/validate_distance.py --live --camera` only accepts `int`
- **Severity:** Medium
- **Location:** `tools/validate_distance.py:123` (referenced by `sense_master.py:209` and `README.md`)
- **Evidence:**
  ```python
  ap.add_argument("--camera", type=int, default=0)
  ```
- **Risk:** Following the startup log `"Run tools/validate_distance.py to calibrate"` with `--live --camera http://...` fails immediately with an `argparse` integer conversion error (only `--images` works for a phone today).
- **Suggested fix:** Parse `--camera` as string and convert `.isdigit()` to `int` (same as `sense_master.py:48`).

---

## 3. Error Handling Gaps (Crashes & Silent Failures)

### 3.1 Unhandled `killall` / `say` `FileNotFoundError` crashes on non-macOS systems
- **Severity:** High
- **Location:** `sense_master.py:317, 320-322, 1534, 1549, 1697, 2210`
- **Evidence:**
  ```python
  subprocess.run(["killall", "say"], stderr=subprocess.DEVNULL)    # sense_master.py:317
  try:
      speech_process = subprocess.Popen(argv)
  except Exception:  # noqa: BLE001
      speech_process = subprocess.Popen(multilingual_tts.english_command(message, effective_rate))
  ```
- **Risk:** `subprocess.run(["killall", "say"], ...)` is unguarded at lines 317, 1534, 1697, and 2210, and the fallback on line 322 also runs `say`. On Windows or Linux (e.g., testing a phone stream on a non-Mac laptop), `speak(startup)` at line 1671 crashes immediately with `FileNotFoundError`.
- **Suggested fix:** Guard `killall` and `say` calls against `OSError` / `FileNotFoundError` (falling back to console output or a no-op process handle when `say` is missing).

### 3.2 Unhandled exceptions in main-loop frame/CV/YOLO/SQLite calls
- **Severity:** High
- **Location:** `sense_master.py:127-128, 1707-1709, 1767, 1793, 1812, 1927, 2084, 2112`
- **Evidence:**
  ```python
  frame_height, frame_width, _ = frame.shape                       # sense_master.py:1707
  frame_gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)             # sense_master.py:1709
  results = model.track(frame, persist=True, ...)                  # sense_master.py:1793
  result, eye_px, emb = face_ident.check(raw_frame, ...)           # sense_master.py:1927
  memory_db.save_object_observation(...)                           # sense_master.py:2084
  ```
- **Risk:**
  - A malformed/corrupted network frame (wrong channel count, 2D grayscale, or zero-size decode) crashes line 1707 (`ValueError` unpacking 3 dims) or line 1709 (`cv2.error`), or line 127 at startup.
  - `model.track`, `scene_hazards.detect`, and `face_ident.check` have no `try/except` around inference; any transient error ends the app.
  - `memory_db.save_object_observation`, `log_event`, `save_entity`, and `set_setting` (lines 893, 901, 1473, 2084, 2112) have no `sqlite3.OperationalError` handling (whereas `portal/server.py` and `sos.dispatch` can access `sense_memory.db` concurrently).
- **Suggested fix:** Validate `frame is not None and frame.ndim == 3 and frame.shape[2] == 3 and frame.size > 0` right after `camera_guard.read()` (treat invalid frames as failed reads), wrap inference and SQLite writes in targeted `try/except` blocks that log and continue.

### 3.3 `is_listening` can latch `True` permanently if thread creation fails, muting voice and P2/P3 alerts
- **Severity:** Medium
- **Location:** `sense_master.py:1585-1586, 1635-1645`
- **Evidence:**
  ```python
  def trigger_voice():
      global is_listening
      if not is_listening:
          is_listening = True
          ...
          threading.Thread(target=listen_in_background, args=(opts,), daemon=True).start()
  ```
- **Risk:** If `.start()` raises before entering `listen_in_background`'s `try ... finally: is_listening = False`, `is_listening` stays `True` forever, permanently disabling `trigger_voice()`, reminders, and `notifier.tick(..., hold=is_listening | ...)`.
- **Suggested fix:** Wrap `.start()` in `try/except` and reset `is_listening = False` on failure.

### 3.4 Silent exception swallowing obscures stream, DB, and OCR failures
- **Severity:** Medium
- **Location:** `camera_guard.py:98-99`, `sense_master.py:301-302, 314-315, 754-755, 1286-1287, 1306-1307, 2098-2099`, `ocr/ocr_controller.py:119-120`
- **Evidence:**
  ```python
  # camera_guard.py:98-99
  except Exception:                  # noqa: BLE001  a broken capture object
      ok, frame = False, None
  # sense_master.py:312-315
  try:
      memory_db.set_setting("last_voice_reply", spoken)
  except Exception:
      pass
  ```
- **Risk:** Network stream errors inside `grab()`/`read()` (e.g., auth/TLS/codec failures) and SQLite/mapping errors are swallowed without printing the exception, making field debugging difficult.
- **Suggested fix:** Log swallowed exceptions once per failure streak (as `mapping/manager.py` and `whereabouts/tracker.py` already do with `self._errors`).

### 3.5 `guardian_status()` labels network streams as `"video file"`
- **Severity:** Low
- **Location:** `sense_master.py:439`
- **Evidence:**
  ```python
  "source": "video file" if not str(args.source).isdigit() else f"camera {args.source}",
  ```
- **Risk:** With `--source http://...`, the dashboard displays `"video file"` instead of `"network stream"`. Also, while `cam_state == "waiting"`, `guardian_hooks.per_frame()` is skipped, so the dashboard sees a stale heartbeat instead of `"camera": "reconnecting"`.
- **Suggested fix:** Use `is_network_source(video_source)` in `guardian_status()` and optionally call `guardian_hooks.per_frame(...)` with `"camera": "reconnecting"` during `"waiting"`.

---

## 4. Other Bugs Observed (with File and Line Numbers)

### 4.1 `ApproachTracker` uses ByteTrack's Kalman-smoothed box instead of `raw_detection_box`
- **Severity:** Medium
- **Location:** `sense_master.py:54-58, 1816, 1823, 1838-1842`
- **Evidence:**
  ```python
  # sense_master.py:54-58 explains that ByteTrack's Kalman box starts small and grows
  # over ~1 s, causing false approach warnings; line 1823 fixes this for CONTINUITY_CLASSES:
  rb = raw_detection_box((x1, y1, x2, y2), conf, int(box.cls[0]))
  # ...but line 1838-1839 still uses ByteTrack's smoothed y2 - y1:
  if sense_name not in CONTINUITY_CLASSES and conf >= 0.35 and approach.update(
          track_id, current_time, y2 - y1, frame_height, ...):
  ```
- **Risk:** For non-continuity classes (all other 80 COCO classes), ByteTrack's initial Kalman box ramp-up can still trigger false `"Careful, a <item> right in front of you"` alerts—more noticeably when variable network FPS stretches Kalman convergence across `MIN_AGE_S = 0.25`.
- **Suggested fix:** Pass `rb = raw_detection_box((x1, y1, x2, y2), conf, int(box.cls[0]))` height (`rb[3] - rb[1]`) into `approach.update(...)`.

### 4.2 Unreachable duplicate `if not seen:` branch in `answer_who()`
- **Severity:** Low
- **Location:** `sense_master.py:1199-1204`
- **Evidence:**
  ```python
  if not seen:
      speak("I have not recognised anyone by face today.")
      return
  if not seen:
      speak("I have not recognised anyone I know today.")
      return
  ```
- **Risk:** Lines 1202–1204 are dead code and can never execute.
- **Suggested fix:** Remove lines 1202–1204.

### 4.3 `get_unified_chroma_signature()` assumes 3 channels (`h, w, _ = crop.shape`)
- **Severity:** Low
- **Location:** `sense_master.py:496`
- **Evidence:**
  ```python
  h, w, _ = crop.shape
  ```
- **Risk:** Raises `ValueError` if a non-3-channel crop/frame ever reaches this helper (same assumption at `sense_master.py:1707`).
- **Suggested fix:** Use `h, w = crop.shape[:2]` and validate `crop.ndim == 3 and crop.shape[2] == 3`.

### 4.4 `continuity.py` computes `obj.trend(now)` twice on every approaching frame
- **Severity:** Low
- **Location:** `continuity.py:329-331`
- **Evidence:**
  ```python
  if obj.approaching(now):
      obj.last_approach_t = now
      obj.closing_rate = min(1.0, obj.trend(now)[0])
  ```
- **Risk:** Redundant `np.polyfit` call per approaching object per YOLO frame (minor CPU overhead on low-power laptops).
- **Suggested fix:** Reuse the `trend(now)` tuple returned inside `approaching(now)` (without altering any thresholds or behaviour).
