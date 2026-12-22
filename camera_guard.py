"""Keep SENSE running when the camera drops out.

Before: one failed camera read ended SENSE (`if not success: break`), silently,
for a user who can't see the screen. A Mac camera can drop for a moment (another
app grabs it, a USB camera is bumped, the lid closes and opens).

Now, for a live camera:
  * a few failed reads in a row are ignored (a glitch);
  * then SENSE says once that it lost the picture, that it can't warn about
    obstacles, and that voice commands (including "help") still work;
  * it reopens the camera every `reopen_every_s` seconds, and says when the
    picture is back;
  * after `give_up_s` it says so and stops, as before.
For a video file the end of the clip still ends SENSE at once.

No thread: read() is called by the main loop, which keeps answering voice
commands while the camera is away.
"""

import os
import time

LOST = ("I lost the camera picture, so I can't warn you about obstacles right now. "
        "I'm trying to reconnect. Voice commands still work.")
BACK = "The camera is back."
GIVE_UP = "The camera is still not working, so Sense will stop. Please check the camera."

LIVE_SCHEMES = ("http://", "https://", "rtsp://", "rtmp://")


def is_network_source(source):
    """True for live network stream URLs (http, https, rtsp, rtmp)."""
    if not isinstance(source, str):
        return False
    return source.strip().lower().startswith(LIVE_SCHEMES)


def is_live_source(source):
    """True for webcam indices and live network stream URLs; False for files."""
    if isinstance(source, int) and not isinstance(source, bool):
        return True
    return is_network_source(source)


def stream_drop_count(default=2, max_drop=3):
    """Bounded stale-frame drop count from SENSE_STREAM_DROP (0..3, default 2)."""
    raw = os.environ.get("SENSE_STREAM_DROP")
    if raw is None or not raw.strip():
        return default
    try:
        val = int(raw.strip())
    except ValueError:
        return default
    return max(0, min(max_drop, val))


def configure_capture(camera, network, buffer_prop=None):
    """Set CAP_PROP_BUFFERSIZE=1 on network streams when the backend allows it."""
    if not network or camera is None:
        return False
    if buffer_prop is None:
        try:
            import cv2
            buffer_prop = cv2.CAP_PROP_BUFFERSIZE
        except Exception:              # noqa: BLE001
            buffer_prop = 38
    try:
        return bool(camera.set(buffer_prop, 1))
    except Exception:                  # noqa: BLE001
        return False


class CameraGuard:
    def __init__(self, camera, opener, live, retry_reads=5, reopen_every_s=2.0, give_up_s=120.0,
                 stream_drop=0, network=False):
        self.camera = camera
        self.opener = opener              # () -> a new capture object
        self.live = live                  # False for a video file
        self.retry_reads = retry_reads
        self.reopen_every_s = reopen_every_s
        self.give_up_s = give_up_s
        self.network = bool(network)
        self.stream_drop = max(0, int(stream_drop)) if self.network else 0
        self.fails = 0
        self.lost_since = None
        self.last_reopen = None
        self.reopens = 0

    def read(self, now=None):
        """Returns (state, frame, sentence to say or None).
        state: "frame", "recovered" (a frame, first one after a loss), "waiting" or "end"."""
        now = time.time() if now is None else now
        try:
            for _ in range(self.stream_drop):
                if not self.camera.grab():
                    break
            ok, frame = self.camera.read()
        except Exception:                  # noqa: BLE001  a broken capture object
            ok, frame = False, None
        if ok and frame is not None:
            self.fails = 0
            if self.lost_since is not None:
                self.lost_since = None
                print(f"📷 Camera back after {self.reopens} reopen(s).")
                return "recovered", frame, BACK
            return "frame", frame, None
        if not self.live:
            return "end", None, None
        self.fails += 1
        if self.fails < self.retry_reads:
            return "waiting", None, None
        if self.lost_since is None:
            self.lost_since = self.last_reopen = now
            print("📷 Camera lost; reopening every %.0f s." % self.reopen_every_s)
            return "waiting", None, LOST
        if now - self.lost_since >= self.give_up_s:
            return "end", None, GIVE_UP
        if now - self.last_reopen >= self.reopen_every_s:
            self.last_reopen = now
            self.reopens += 1
            try:
                self.camera.release()
            except Exception:              # noqa: BLE001
                pass
            try:
                self.camera = self.opener()
                configure_capture(self.camera, self.network)
            except Exception as e:         # noqa: BLE001
                print(f"📷 Reopen failed: {e!r}")
        return "waiting", None, None

    def release(self):
        try:
            self.camera.release()
        except Exception:                  # noqa: BLE001
            pass
