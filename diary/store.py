"""diary/store.py - the diary's own data in sense_memory.db (additive migration).

diary_notes   things the user (or the guardian, from the dashboard) asked SENSE to write
              down: "note that I paid the milkman 60 rupees". Deleted only on request.
settings      diary_nightly ("on" / "off"), diary_time ("21:00"), diary_last_night
              (the local date the nightly diary was last said, "2026-12-21").

Everything else the diary says is READ from tables other parts of SENSE already keep
(reminder_log, events + face_profiles, unknown_people, upi_confirmations, upi_handoffs,
sos_alerts). The diary never writes to them.
"""

NOTE_MAX = 200
NIGHTLY_KEY, TIME_KEY, LAST_KEY = "diary_nightly", "diary_time", "diary_last_night"
DEFAULT_TIME = "21:00"


def migrate(conn):
    conn.execute("CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT)")
    conn.execute("""CREATE TABLE IF NOT EXISTS diary_notes (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        ts REAL NOT NULL,
        text TEXT NOT NULL,
        source TEXT NOT NULL DEFAULT 'voice'      -- voice | guardian (dashboard)
    )""")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_diary_notes_ts ON diary_notes(ts)")
    conn.commit()


def table_exists(conn, name):
    return conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)).fetchone() is not None


def get(conn, key, default=None):
    row = conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
    return row[0] if row and row[0] is not None else default


def put(conn, key, value):
    conn.execute("INSERT INTO settings (key, value) VALUES (?, ?) "
                 "ON CONFLICT(key) DO UPDATE SET value = excluded.value", (key, str(value)))
    conn.commit()


def clean_note(text):
    """One line of printable text, at most NOTE_MAX characters, no sentence breaks inside
    (so it is said as one sentence). '' when nothing is left."""
    t = "".join(ch if ch.isprintable() else " " for ch in str(text or ""))
    t = " ".join(t.split()).strip(" .,;:!?-–—।")
    t = t.replace("! ", ", ").replace("? ", ", ").replace(". ", ", ").replace("।", ",")
    return t[:NOTE_MAX].rstrip(" ,;:")


def add_note(conn, ts, text, source="voice"):
    text = clean_note(text)
    if not text:
        return None
    cur = conn.execute("INSERT INTO diary_notes (ts, text, source) VALUES (?, ?, ?)",
                       (float(ts), text, source if source in ("voice", "guardian") else "voice"))
    conn.commit()
    return cur.lastrowid


def notes(conn, start, end):
    rows = conn.execute("SELECT id, ts, text, source FROM diary_notes WHERE ts >= ? AND ts < ? ORDER BY ts, id",
                        (float(start), float(end))).fetchall()
    return [dict(zip(("id", "ts", "text", "source"), r)) for r in rows]


def delete_note(conn, nid):
    cur = conn.execute("DELETE FROM diary_notes WHERE id = ?", (int(nid),))
    conn.commit()
    return cur.rowcount == 1


def delete_notes(conn, start, end):
    cur = conn.execute("DELETE FROM diary_notes WHERE ts >= ? AND ts < ?", (float(start), float(end)))
    conn.commit()
    return cur.rowcount
