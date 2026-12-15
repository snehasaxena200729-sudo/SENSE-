"""Let the main loop notice what the dashboard changed, without a new thread.

The dashboard is a separate process that writes to the same SQLite file. The
main loop calls SettingsWatcher.poll(now) once per frame; at most every
`interval` seconds it reads a few settings keys (one small indexed query) and
returns the keys whose value changed since the last read.
"""


class SettingsWatcher:
    def __init__(self, conn, keys, interval=2.0):
        self.conn = conn
        self.keys = tuple(keys)
        self.interval = interval
        self.next_at = 0.0
        self.values = self._read()           # changes are reported relative to start-up

    def _read(self):
        try:
            marks = ",".join("?" * len(self.keys))
            rows = self.conn.execute(f"SELECT key, value FROM settings WHERE key IN ({marks})", self.keys).fetchall()
        except Exception:  # noqa: BLE001  (database busy or table missing: try again later)
            return None
        out = {k: None for k in self.keys}
        out.update({k: v for k, v in rows})
        return out

    def get(self, key, default=None):
        v = (self.values or {}).get(key)
        return default if v is None else v

    def poll(self, now):
        """Changed keys (a set), or an empty set between polls."""
        if now < self.next_at:
            return set()
        self.next_at = now + self.interval
        new = self._read()
        if new is None:
            return set()
        old, self.values = self.values or {}, new
        return {k for k in self.keys if new.get(k) != old.get(k)}
