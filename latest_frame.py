"""
latest_frame.py - always hand SENSE the newest camera picture

A camera keeps delivering pictures while SENSE is busy with the last one, and
they queue up. Reading them one by one means looking at the past: a phone stream
was read three frames at a time to stay close to live, and each of those reads
waited for the network.

LatestFrame reads the camera on its own small thread and keeps only the newest
picture. read() returns a picture SENSE has not seen yet, waiting for one if
needed, so no picture is ever processed twice.

It has the same read / grab / release as cv2.VideoCapture, so camera_guard.py
(camera lost, reconnect) works with it unchanged. The camera is also opened on
that thread. A camera that hangs, while opening or later, is reported as a failed
read; before, SENSE itself would hang with it, voice commands and SOS included.
"""
import threading
import time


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

    def grab(self):
        return True                        # nothing is queued, so there is nothing to skip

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
    """LatestFrame for a webcam number or a stream address."""
    import platform_audio
    from camera_guard import configure_capture, is_network_source

    def connect():
        if is_network_source(source):      # a phone out of reach must fail soon, so it can be tried again
            cap = cv2_module.VideoCapture(source, cv2_module.CAP_FFMPEG,
                                          [cv2_module.CAP_PROP_OPEN_TIMEOUT_MSEC, 5000,
                                           cv2_module.CAP_PROP_READ_TIMEOUT_MSEC, 5000])
            configure_capture(cap, True)
            return cap
        cap = platform_audio.open_video_capture(source, cv2_module)
        if platform_audio.is_windows():
            set_webcam_mode(cap, cv2_module)
        return cap
    if platform_audio.is_macos() and not is_network_source(source):
        # macOS can only ask for camera permission from the main thread: open it here,
        # and let the camera thread just read from it
        cap = connect()
        return LatestFrame(lambda: cap)
    return LatestFrame(connect)
