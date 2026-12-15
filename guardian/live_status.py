"""A small status heartbeat for the dashboard, written by the main loop.

Every `interval` seconds the main loop stores one JSON value in settings
('sense_status'): time, camera state, current room, how many people are in
view (named / unknown) and which objects are visible. The dashboard shows it
and uses the time stamp to tell whether SENSE is running.

The live preview frame is OFF by default (privacy). Only when the guardian
switches it on in the dashboard ('live_view_enabled' = '1') does the main
loop write one small JPEG (480 px wide) about once a second to
private_data/live/latest.jpg, replacing the previous one. It never leaves the
computer; the dashboard serves it only to a signed-in guardian.
"""

import json
import os

from guardian import paths

STATUS_KEY = "sense_status"
LIVE_KEY = "live_view_enabled"
LIVE_FILE = "latest.jpg"


class StatusWriter:
    def __init__(self, conn, private_base=None, interval=2.0, live_interval=1.0):
        self.conn = conn
        self.base = private_base
        self.interval = interval
        self.live_interval = live_interval
        self.next_status = 0.0
        self.next_live = 0.0
        self.live_enabled = False

    def set_live_enabled(self, enabled):
        if self.live_enabled and not enabled:
            paths.remove_private(paths.LIVE, LIVE_FILE, self.base)   # nothing left behind when switched off
        self.live_enabled = bool(enabled)

    def tick(self, now, frame=None, info=None):
        """info: a callable returning the status dict (only called when it is time)."""
        if now >= self.next_status and info is not None:
            self.next_status = now + self.interval
            try:
                data = dict(info())
                data["ts"] = now
                data["live_view"] = self.live_enabled
                self.conn.execute("INSERT INTO settings (key, value) VALUES (?, ?) "
                                  "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                                  (STATUS_KEY, json.dumps(data)))
                self.conn.commit()
            except Exception as e:  # noqa: BLE001
                print(f"📡 Dashboard status not written: {e}")
        if self.live_enabled and frame is not None and now >= self.next_live:
            self.next_live = now + self.live_interval
            try:
                path = os.path.join(paths.subdir(paths.LIVE, self.base), LIVE_FILE)
                paths.write_private_jpeg(path, frame, quality=70, max_width=480)
            except Exception as e:  # noqa: BLE001
                print(f"📡 Live preview not written: {e}")
