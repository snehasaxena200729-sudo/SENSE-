"""Phone / network camera: always hand SENSE the newest picture.

A phone sends about 30 pictures a second, whether or not SENSE is ready. SENSE
handles fewer than that, and the unread pictures wait in the network buffers, so
SENSE falls further and further behind (4 to 5 seconds on a real phone).

Here a background thread reads every picture as soon as it arrives and keeps only
the newest one. The main loop gets that one, however slow it is.

The same thread opens and reopens the stream: opening a phone that has gone away
can take many seconds, and the main loop must keep answering voice commands
(SOS included) during that time.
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
                        return True, frame
                left = deadline - time.monotonic()
                if left <= 0 or self._stop.is_set():
                    return False, None
                self._new.wait(left)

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
                self.received += 1
                self._new.notify_all()
