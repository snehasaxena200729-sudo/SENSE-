"""
latest_frame.py - always hand SENSE the newest camera picture

A camera keeps delivering pictures while SENSE is busy with the last one, and
they queue up: SENSE falls further and further behind (4 to 5 seconds on a real
phone). Here a small background thread reads every picture as soon as it arrives
and keeps only the newest. read() returns a picture SENSE has not seen yet, so no
picture is ever processed twice.

  LatestFrame        a webcam. camera_guard.py reopens it when it is lost.
  LatestFrameStream  a phone (network stream). It reconnects in its own thread:
                     opening a phone that has gone away can take many seconds, and
                     the main loop must keep answering voice commands (SOS included).

Both have read / release like cv2.VideoCapture, so camera_guard.py works with either.
A camera that hangs is reported as a failed read; SENSE itself does not hang.
"""
import threading
import time


OPEN_TIMEOUT_MS = 10000
READ_TIMEOUT_MS = 5000
WINDOW_MAX = (1280, 720)      # a bigger phone picture runs off a laptop screen and looks zoomed in


def window_size(width, height, limit=WINDOW_MAX):
    """(width, height) to show the whole picture in the window; never enlarged."""
    scale = min(1.0, limit[0] / width, limit[1] / height)
    return max(1, round(width * scale)), max(1, round(height * scale))


class StreamReport:
    """A line in the terminal every `every_s`: is a delay in SENSE or before it?"""

    def __init__(self, every_s=10.0):
        self.every_s = every_s
        self.since = None
        self.used = 0
        self.received = 0

    def tick(self, now, received, width, height):
        """Call once per picture SENSE used. Returns the line when it is due, else None."""
        if self.since is None:
            self.since, self.received = now, received
            return None
        self.used += 1
        took = now - self.since
        if took < self.every_s:
            return None
        line = (f"📷 Phone picture {width}x{height}: {(received - self.received) / took:.0f} a second arrive, "
                f"SENSE uses {self.used / took:.0f} a second.")
        self.since, self.received, self.used = now, received, 0
        return line


def open_stream(url):
    """Open a network stream that gives up on a silent phone after a few seconds
    (OpenCV's own limit is 30 s)."""
    import cv2
    return cv2.VideoCapture(url, cv2.CAP_ANY, [
        cv2.CAP_PROP_OPEN_TIMEOUT_MSEC, OPEN_TIMEOUT_MS,
        cv2.CAP_PROP_READ_TIMEOUT_MSEC, READ_TIMEOUT_MS,
    ])


class LatestFrameStream:
    """Looks like cv2.VideoCapture to CameraGuard: read() and release()."""

    def __init__(self, opener, wait_s=0.4, max_age_s=1.0, reopen_every_s=2.0):
        self.opener = opener              # () -> a new capture object
        self.wait_s = wait_s              # longest read() waits for a new picture
        self.max_age_s = max_age_s        # an older picture is never handed out
        self.reopen_every_s = reopen_every_s
        self.received = 0
        self.frame_time = None            # when the picture read() gave last arrived
        self._taken = None
        self._frame = None                # newest picture not handed out yet
        self._frame_at = 0.0
        self._new = threading.Condition()
        self._stop = threading.Event()
        # Only this thread touches the capture object: releasing one while another
        # thread is inside its read() can crash OpenCV.
        self._thread = threading.Thread(target=self._run, name="phone-camera", daemon=True)
        self._thread.start()

    def read(self, wait_s=None):
        """(True, newest picture) or (False, None) if none arrived in time.
        The same picture is never returned twice."""
        deadline = time.monotonic() + (self.wait_s if wait_s is None else wait_s)
        with self._new:
            while True:
                if self._frame is not None:
                    frame, self._frame = self._frame, None
                    if time.monotonic() - self._frame_at <= self.max_age_s:
                        self.frame_time = self._taken
                        return True, frame
                left = deadline - time.monotonic()
                if left <= 0 or self._stop.is_set():
                    return False, None
                self._new.wait(left)

    def wait_first(self, seconds):
        """The first picture. A phone can take several seconds to start."""
        return self.read(wait_s=seconds)

    def release(self):
        self._stop.set()
        with self._new:
            self._new.notify_all()
        self._thread.join(timeout=2.0)

    def _run(self):
        while not self._stop.is_set():
            capture = None
            try:
                capture = self.opener()
                self._drain(capture)
            except Exception as e:         # noqa: BLE001  keep trying: the phone may come back
                print(f"📷 Phone camera error: {e!r}")
            finally:
                if capture is not None:
                    try:
                        capture.release()
                    except Exception:      # noqa: BLE001
                        pass
            self._stop.wait(self.reopen_every_s)

    def _drain(self, capture):
        while not self._stop.is_set():
            ok, frame = capture.read()
            if not ok or frame is None:
                return
            with self._new:
                self._frame = frame
                self._frame_at = time.monotonic()
                self._taken = time.time()
                self.received += 1
                self._new.notify_all()


class LatestFrame:
    def __init__(self, open_fn, timeout_s=1.0, retry_timeout_s=0.4, clock=time.monotonic):
        self.open_fn = open_fn            # () -> cv2.VideoCapture
        self.timeout_s = timeout_s        # how long read() waits for a picture ...
        self.retry_timeout_s = retry_timeout_s   # ... and once one is overdue
        self.overdue = False
        self.clock = clock
        self.frame_time = None            # when the picture read() gave last was taken
        self.skipped = 0                  # pictures replaced by a newer one before SENSE read them
        self._cond = threading.Condition()
        self._result = None               # (ok, frame) not read yet
        self._taken = None
        self._stop = False
        self._thread = threading.Thread(target=self._run, name="camera", daemon=True)
        self._thread.start()

    def _run(self):
        camera = None
        try:
            while not self._stop:
                try:
                    if camera is None:
                        camera = self.open_fn()
                    ok, frame = camera.read()
                except Exception:          # noqa: BLE001  a broken capture object
                    ok, frame = False, None
                ok = bool(ok) and frame is not None
                with self._cond:
                    if ok and self._result is not None and self._result[0]:
                        self.skipped += 1
                    self._result = (ok, frame if ok else None)
                    self._taken = time.time()
                    self._cond.notify()
                if not ok:
                    time.sleep(0.02)       # a dead camera fails at once: do not spin
        finally:
            # released here, never while another thread is inside read(): that crashes OpenCV
            try:
                camera.release()
            except Exception:              # noqa: BLE001
                pass

    def read(self):
        end = self.clock() + (self.retry_timeout_s if self.overdue else self.timeout_s)
        with self._cond:
            while self._result is None:
                left = end - self.clock()
                if left <= 0 or self._stop:
                    self.overdue = True
                    return False, None
                self._cond.wait(left)
            result, self._result = self._result, None
            self.overdue = False
            if result[0]:
                self.frame_time = self._taken
        return result

    def wait_first(self, seconds):
        """The first picture. A webcam or a phone can take several seconds to start."""
        end = self.clock() + seconds
        while True:
            ok, frame = self.read()
            if ok or self.clock() >= end:
                return ok, frame

    def set(self, prop, value):
        return False                       # settings are made in open_fn, before the first read

    def release(self):
        self._stop = True
        self._thread.join(timeout=0.5)     # a hung camera is left behind; its thread ends with SENSE


def set_webcam_mode(camera, cv2_module, width=1280, height=720, fps=30):
    """Ask a USB webcam for 720p at 30 pictures a second. Uncompressed 720p does not
    fit through many webcams' USB link at full speed, so MJPG is asked for first."""
    try:
        camera.set(cv2_module.CAP_PROP_FOURCC, cv2_module.VideoWriter_fourcc(*"MJPG"))
        camera.set(cv2_module.CAP_PROP_FRAME_WIDTH, width)
        camera.set(cv2_module.CAP_PROP_FRAME_HEIGHT, height)
        camera.set(cv2_module.CAP_PROP_FPS, fps)
        camera.set(cv2_module.CAP_PROP_BUFFERSIZE, 1)
        return True
    except Exception:                      # noqa: BLE001
        return False


def open_live(source, cv2_module):
    """The newest-picture reader for a webcam number or a phone's stream address."""
    import platform_audio
    from camera_guard import is_network_source

    if is_network_source(source):
        return LatestFrameStream(lambda: open_stream(source))

    def connect():
        cap = platform_audio.open_video_capture(source, cv2_module)
        if platform_audio.is_windows():
            set_webcam_mode(cap, cv2_module)
        return cap
    if platform_audio.is_macos():
        # macOS can only ask for camera permission from the main thread: open it here,
        # and let the camera thread just read from it
        cap = connect()
        return LatestFrame(lambda: cap)
    return LatestFrame(connect)
