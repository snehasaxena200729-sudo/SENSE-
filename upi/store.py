"""upi/store.py - what SENSE and the phone page share, in sense_memory.db.

upi_handoffs       a payment SENSE scanned, waiting for the user's phone to open it
                   (ready -> opened, or expired after HANDOFF_TTL_S, or cancelled)
upi_confirmations  payment messages the phone forwarded (kind, amount, name only;
                   never the SMS text, account number or balance), until SENSE says them
settings           upi_phone_token_hash: the phone link's secret, hashed
                   upi_phone_seen: when the phone page last checked in

Both SENSE (main loop) and the dashboard (portal/server.py) open this file; SQLite
WAL lets them do so at once.
"""

import hashlib
import hmac
import secrets
import time

HANDOFF_TTL_S = 5 * 60          # a scanned code waits 5 minutes on the phone
CONFIRM_KEEP_S = 7 * 86400      # forwarded payment notes are deleted after a week
PHONE_FRESH_S = 30              # the phone page checks in every few seconds while open
TOKEN_KEY = "upi_phone_token_hash"
SEEN_KEY = "upi_phone_seen"


def migrate(conn):
    conn.execute("CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT)")
    conn.execute("""CREATE TABLE IF NOT EXISTS upi_handoffs (
        id INTEGER PRIMARY KEY AUTOINCREMENT, created REAL NOT NULL, uri TEXT NOT NULL,
        name TEXT, vpa TEXT NOT NULL, amount TEXT, state TEXT NOT NULL DEFAULT 'ready', opened_at REAL)""")
    conn.execute("""CREATE TABLE IF NOT EXISTS upi_confirmations (
        id INTEGER PRIMARY KEY AUTOINCREMENT, received REAL NOT NULL, kind TEXT NOT NULL,
        amount TEXT, party TEXT, spoken INTEGER NOT NULL DEFAULT 0)""")
    conn.commit()


def _get(conn, key):
    row = conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
    return row[0] if row else None


def _set(conn, key, value):
    conn.execute("INSERT INTO settings (key, value) VALUES (?, ?) "
                 "ON CONFLICT(key) DO UPDATE SET value = excluded.value", (key, str(value)))
    conn.commit()


# ------------------------------------------------------------------ phone link
def _hash(token):
    return hashlib.sha256(("sense-upi:" + token).encode()).hexdigest()


def new_phone_token(conn):
    """A new secret for the phone page; the old link stops working. Shown once, stored hashed."""
    token = secrets.token_urlsafe(24)
    _set(conn, TOKEN_KEY, _hash(token))
    _set(conn, SEEN_KEY, "0")
    return token


def remove_phone(conn):
    conn.execute("DELETE FROM settings WHERE key IN (?, ?)", (TOKEN_KEY, SEEN_KEY))
    conn.commit()


def phone_token_ok(conn, token):
    stored = _get(conn, TOKEN_KEY)
    if not stored or not token or len(token) > 100:
        return False
    return hmac.compare_digest(stored, _hash(token))


def has_phone(conn):
    return bool(_get(conn, TOKEN_KEY))


def phone_seen(conn, now=None):
    _set(conn, SEEN_KEY, f"{time.time() if now is None else now:.1f}")


def phone_last_seen(conn):
    try:
        return float(_get(conn, SEEN_KEY) or 0)
    except ValueError:
        return 0.0


def phone_online(conn, now=None):
    now = time.time() if now is None else now
    return has_phone(conn) and now - phone_last_seen(conn) <= PHONE_FRESH_S


# ------------------------------------------------------------------ handoffs
def add_handoff(conn, payment, uri, now):
    conn.execute("UPDATE upi_handoffs SET state = 'replaced' WHERE state = 'ready'")
    cur = conn.execute("INSERT INTO upi_handoffs (created, uri, name, vpa, amount) VALUES (?, ?, ?, ?, ?)",
                       (float(now), uri, payment.name, payment.vpa, payment.amount))
    conn.commit()
    return cur.lastrowid


def _expire(conn, now):
    conn.execute("UPDATE upi_handoffs SET state = 'expired' WHERE state = 'ready' AND created < ?",
                 (now - HANDOFF_TTL_S,))


def ready_handoff(conn, now):
    """The payment waiting for the phone, as a dict, or None."""
    _expire(conn, now)
    conn.commit()
    row = conn.execute("SELECT id, created, uri, name, vpa, amount FROM upi_handoffs WHERE state = 'ready' "
                       "ORDER BY id DESC LIMIT 1").fetchone()
    if not row:
        return None
    return dict(zip(("id", "created", "uri", "name", "vpa", "amount"), row))


def phone_handoff(conn, now):
    """For the phone page: the payment waiting, or one opened a moment ago (kept on screen until
    it expires, in case the UPI app didn't open), as a dict with 'opened', or None."""
    _expire(conn, now)
    conn.commit()
    row = conn.execute("SELECT id, created, uri, name, vpa, amount, state FROM upi_handoffs "
                       "WHERE state IN ('ready', 'opened') AND created >= ? ORDER BY id DESC LIMIT 1",
                       (now - HANDOFF_TTL_S,)).fetchone()
    if not row:
        return None
    d = dict(zip(("id", "created", "uri", "name", "vpa", "amount", "state"), row))
    d["opened"] = d.pop("state") == "opened"
    return d


def latest_handoff(conn, since):
    """The last payment sent to the phone since `since` (any state but cancelled), or None."""
    row = conn.execute("SELECT name, vpa, amount, created FROM upi_handoffs WHERE created >= ? "
                       "AND state != 'cancelled' ORDER BY id DESC LIMIT 1", (float(since),)).fetchone()
    return dict(zip(("name", "vpa", "amount", "created"), row)) if row else None


def handoff_state(conn, hid):
    row = conn.execute("SELECT state, opened_at FROM upi_handoffs WHERE id = ?", (hid,)).fetchone()
    return (row[0], row[1]) if row else (None, None)


def mark_opened(conn, hid, now):
    cur = conn.execute("UPDATE upi_handoffs SET state = 'opened', opened_at = ? WHERE id = ? AND state = 'ready'",
                       (float(now), int(hid)))
    conn.commit()
    return cur.rowcount == 1


def cancel_handoffs(conn):
    cur = conn.execute("UPDATE upi_handoffs SET state = 'cancelled' WHERE state IN ('ready', 'opened')")
    conn.commit()
    return cur.rowcount


# ------------------------------------------------------------------ confirmations
def add_confirmation(conn, c, now):
    conn.execute("DELETE FROM upi_confirmations WHERE received < ?", (now - CONFIRM_KEEP_S,))
    cur = conn.execute("INSERT INTO upi_confirmations (received, kind, amount, party) VALUES (?, ?, ?, ?)",
                       (float(now), c.kind, c.amount, c.party))
    conn.commit()
    return cur.lastrowid


def unspoken(conn):
    rows = conn.execute("SELECT id, received, kind, amount, party FROM upi_confirmations WHERE spoken = 0 "
                        "ORDER BY id").fetchall()
    return [dict(zip(("id", "received", "kind", "amount", "party"), r)) for r in rows]


def mark_spoken(conn, cid):
    conn.execute("UPDATE upi_confirmations SET spoken = 1 WHERE id = ?", (int(cid),))
    conn.commit()


def latest_confirmation(conn, since=0.0):
    row = conn.execute("SELECT id, received, kind, amount, party FROM upi_confirmations WHERE received >= ? "
                       "ORDER BY id DESC LIMIT 1", (float(since),)).fetchone()
    return dict(zip(("id", "received", "kind", "amount", "party"), row)) if row else None
