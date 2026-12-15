"""The sos_alerts table (additive) and the legacy settings keys.

The dashboard of the first SOS version read three settings keys
(sos_active, sos_detail, sos_timestamp). They are still written, so anything
that reads them keeps working; the full record is in sos_alerts.
"""

import json
import time

ACTIVE, DISMISSED = "ACTIVE", "DISMISSED"
PENDING, SENDING, SENT, PARTIAL, FAILED, NOT_CONFIGURED = (
    "PENDING", "SENDING", "SENT", "PARTIAL", "FAILED", "NOT_CONFIGURED")
DEDUP_S = 120.0                 # a repeated "help me" within 2 minutes is the same emergency
DELIVERY_KEY = "sos_delivery"   # settings key the main loop watches to tell the user the result

SCHEMA = (
    """CREATE TABLE IF NOT EXISTS sos_alerts (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        created_at REAL NOT NULL,
        source TEXT,
        detail TEXT,
        room TEXT,
        snapshot_file TEXT,
        status TEXT NOT NULL DEFAULT 'ACTIVE',
        delivery_status TEXT NOT NULL DEFAULT 'PENDING',
        delivery_detail TEXT,
        attempts INTEGER DEFAULT 0,
        delivered_at REAL,
        dismissed_at REAL
    )""",
    "CREATE INDEX IF NOT EXISTS idx_sos_alerts_created ON sos_alerts(created_at)",
    "CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT)",
)

COLS = ("id", "created_at", "source", "detail", "room", "snapshot_file", "status", "delivery_status",
        "delivery_detail", "attempts", "delivered_at", "dismissed_at")


def migrate(conn):
    for sql in SCHEMA:
        conn.execute(sql)
    conn.commit()


def _set(conn, key, value):
    conn.execute("INSERT INTO settings (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                 (key, str(value)))


def get(conn, alert_id):
    row = conn.execute(f"SELECT {', '.join(COLS)} FROM sos_alerts WHERE id = ?", (int(alert_id),)).fetchone()
    return dict(zip(COLS, tuple(row))) if row else None


def recent_active(conn, now, window_s=DEDUP_S):
    row = conn.execute("SELECT id FROM sos_alerts WHERE status = ? AND created_at >= ? ORDER BY created_at DESC LIMIT 1",
                       (ACTIVE, now - window_s)).fetchone()
    return get(conn, row[0]) if row else None


def create(conn, source, detail, room=None, now=None):
    """Returns (alert, is_new). A second trigger within DEDUP_S of an active
    alert returns that alert instead of making (and sending) a new one."""
    now = time.time() if now is None else now
    with conn:
        existing = recent_active(conn, now)
        if existing:
            return existing, False
        cur = conn.execute("INSERT INTO sos_alerts (created_at, source, detail, room) VALUES (?, ?, ?, ?)",
                           (now, source, detail, room))
        _set(conn, "sos_active", "1")
        _set(conn, "sos_detail", detail or "")
        _set(conn, "sos_timestamp", now)
    return get(conn, cur.lastrowid), True


def set_snapshot(conn, alert_id, fname):
    with conn:
        conn.execute("UPDATE sos_alerts SET snapshot_file = ? WHERE id = ?", (fname, alert_id))


def claim_for_sending(conn, alert_id):
    """Atomically move PENDING/FAILED -> SENDING. False if another sender has it
    (or it was already sent): this is what stops duplicate messages."""
    with conn:
        cur = conn.execute("UPDATE sos_alerts SET delivery_status = ?, attempts = attempts + 1 "
                           "WHERE id = ? AND delivery_status IN (?, ?, ?)",
                           (SENDING, alert_id, PENDING, FAILED, NOT_CONFIGURED))
    return cur.rowcount == 1


def finish_delivery(conn, alert_id, status, detail, now=None):
    now = time.time() if now is None else now
    alert = get(conn, alert_id)
    with conn:
        conn.execute("UPDATE sos_alerts SET delivery_status = ?, delivery_detail = ?, "
                     "delivered_at = CASE WHEN ? IN ('SENT', 'PARTIAL') THEN ? ELSE delivered_at END WHERE id = ?",
                     (status, json.dumps(detail), status, now, alert_id))
        _set(conn, DELIVERY_KEY, json.dumps({"alert_id": alert_id, "status": status, "ts": now,
                                             "source": alert["source"] if alert else None}))


def dismiss(conn, alert_id=None, now=None):
    now = time.time() if now is None else now
    with conn:
        if alert_id is None:
            conn.execute("UPDATE sos_alerts SET status = ?, dismissed_at = ? WHERE status = ?", (DISMISSED, now, ACTIVE))
        else:
            conn.execute("UPDATE sos_alerts SET status = ?, dismissed_at = ? WHERE id = ?", (DISMISSED, now, int(alert_id)))
        still = conn.execute("SELECT COUNT(*) FROM sos_alerts WHERE status = ?", (ACTIVE,)).fetchone()[0]
        if not still:
            _set(conn, "sos_active", "0")
            _set(conn, "sos_detail", "")


def history(conn, limit=50):
    rows = conn.execute(f"SELECT {', '.join(COLS)} FROM sos_alerts ORDER BY created_at DESC LIMIT ?",
                        (int(limit),)).fetchall()
    out = []
    for r in rows:
        d = dict(zip(COLS, tuple(r)))
        try:
            d["delivery_detail"] = json.loads(d["delivery_detail"]) if d["delivery_detail"] else None
        except ValueError:
            d["delivery_detail"] = None
        d["has_snapshot"] = bool(d.pop("snapshot_file"))
        out.append(d)
    return out
