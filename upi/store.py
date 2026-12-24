"""upi/store.py - what SENSE and the phone page share, in sense_memory.db.

upi_handoffs       a payment SENSE scanned, waiting for the user's phone to open it
                   (ready -> opened, or expired after HANDOFF_TTL_S, or cancelled)
upi_confirmations  payment messages the phone forwarded (kind, amount, name only;
                   never the SMS text, account number or balance), until SENSE says them
upi_trusted        payees the user trusts (scam guard, guard.py): family and friends added on
                   the dashboard, shops saved by voice ("trust this shop")
upi_paid           payments SENSE saw go out (UPI ID, name, amount, when; nothing else), so
                   the guard knows regular payees and usual amounts. Kept PAID_KEEP_S.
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
PAID_KEEP_S = 180 * 86400      # payment history for the scam guard: six months
MAX_TRUSTED = 200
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
    conn.execute("""CREATE TABLE IF NOT EXISTS upi_trusted (
        id INTEGER PRIMARY KEY AUTOINCREMENT, label TEXT NOT NULL, vpa TEXT, phone TEXT,
        payee_name TEXT, source TEXT NOT NULL DEFAULT 'dashboard', added REAL NOT NULL)""")
    conn.execute("""CREATE TABLE IF NOT EXISTS upi_paid (
        id INTEGER PRIMARY KEY AUTOINCREMENT, at REAL NOT NULL, vpa TEXT NOT NULL, name TEXT,
        amount TEXT, source TEXT NOT NULL, handoff_id INTEGER)""")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_upi_paid_vpa ON upi_paid(vpa)")
    cols = {r[1] for r in conn.execute("PRAGMA table_info(upi_handoffs)")}
    if "warning" not in cols:    # the scam guard's words, shown on the phone page too
        conn.execute("ALTER TABLE upi_handoffs ADD COLUMN warning TEXT")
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
def add_handoff(conn, payment, uri, now, warning=""):
    conn.execute("UPDATE upi_handoffs SET state = 'replaced' WHERE state = 'ready'")
    cur = conn.execute("INSERT INTO upi_handoffs (created, uri, name, vpa, amount, warning) VALUES (?, ?, ?, ?, ?, ?)",
                       (float(now), uri, payment.name, payment.vpa, payment.amount, warning or None))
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
    row = conn.execute("SELECT id, created, uri, name, vpa, amount, state, warning FROM upi_handoffs "
                       "WHERE state IN ('ready', 'opened') AND created >= ? ORDER BY id DESC LIMIT 1",
                       (now - HANDOFF_TTL_S,)).fetchone()
    if not row:
        return None
    d = dict(zip(("id", "created", "uri", "name", "vpa", "amount", "state", "warning"), row))
    d["warning"] = d["warning"] or ""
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


# ------------------------------------------------------------------ scam guard: trusted payees
_TRUSTED_COLS = ("id", "label", "vpa", "phone", "payee_name", "source", "added")


def phone_digits(phone):
    """'+91 98765-43210' -> '9876543210' (the last 10 digits), or '' when it isn't a phone number."""
    d = "".join(ch for ch in str(phone or "") if ch.isdigit())
    return d[-10:] if len(d) >= 10 else ""


def list_trusted(conn):
    rows = conn.execute("SELECT " + ", ".join(_TRUSTED_COLS) + " FROM upi_trusted ORDER BY label COLLATE NOCASE, id")
    return [dict(zip(_TRUSTED_COLS, r)) for r in rows.fetchall()]


def add_trusted(conn, label, vpa="", phone="", payee_name="", source="dashboard", now=None):
    """Add (or update, same UPI ID or phone) a trusted payee. Returns its id. Raises ValueError
    when there is no name, or neither a UPI ID nor a phone number."""
    from .link import VPA_RE, _clean_text
    label = _clean_text(label, 40)
    vpa = (vpa or "").strip().lower()
    phone = phone_digits(phone)
    if not label:
        raise ValueError("Give the payee a name.")
    if vpa and not VPA_RE.match(vpa):
        raise ValueError("That isn't a valid UPI ID (it looks like name@bank).")
    if not vpa and not phone:
        raise ValueError("Give a UPI ID or a 10-digit phone number.")
    payee_name = _clean_text(payee_name, 60)
    now = time.time() if now is None else now
    row = None
    if vpa:
        row = conn.execute("SELECT id FROM upi_trusted WHERE vpa = ?", (vpa,)).fetchone()
    if row is None and phone and not vpa:
        row = conn.execute("SELECT id FROM upi_trusted WHERE phone = ? AND (vpa IS NULL OR vpa = '')",
                           (phone,)).fetchone()
    if row is not None:
        conn.execute("UPDATE upi_trusted SET label = ?, phone = COALESCE(NULLIF(?, ''), phone), "
                     "payee_name = COALESCE(NULLIF(?, ''), payee_name) WHERE id = ?",
                     (label, phone, payee_name, row[0]))
        conn.commit()
        return row[0]
    n = conn.execute("SELECT COUNT(*) FROM upi_trusted").fetchone()[0]
    if n >= MAX_TRUSTED:
        raise ValueError(f"You already have {MAX_TRUSTED} trusted payees. Remove one first.")
    cur = conn.execute("INSERT INTO upi_trusted (label, vpa, phone, payee_name, source, added) VALUES (?, ?, ?, ?, ?, ?)",
                       (label, vpa or None, phone or None, payee_name or None, source, float(now)))
    conn.commit()
    return cur.lastrowid


def remove_trusted(conn, tid=None, vpa=None):
    if tid is not None:
        cur = conn.execute("DELETE FROM upi_trusted WHERE id = ?", (int(tid),))
    else:
        cur = conn.execute("DELETE FROM upi_trusted WHERE vpa = ?", ((vpa or "").strip().lower(),))
    conn.commit()
    return cur.rowcount


# ------------------------------------------------------------------ scam guard: payment history
_PAID_COLS = ("id", "at", "vpa", "name", "amount", "source", "handoff_id")


def record_paid(conn, vpa, name, amount, now, source, handoff_id=None):
    """A payment that went out: source 'message' (the bank SMS said so) or 'opened' (the user
    opened the UPI app from the phone page). A message for a hand-off already recorded as
    opened updates that row, so one payment is never counted twice."""
    vpa = (vpa or "").strip().lower()
    if not vpa:
        return None
    conn.execute("DELETE FROM upi_paid WHERE at < ?", (now - PAID_KEEP_S,))
    if handoff_id is not None:
        row = conn.execute("SELECT id FROM upi_paid WHERE handoff_id = ?", (int(handoff_id),)).fetchone()
        if row is not None:
            if source == "message":
                conn.execute("UPDATE upi_paid SET source = 'message', amount = COALESCE(NULLIF(?, ''), amount) "
                             "WHERE id = ?", (amount or "", row[0]))
                conn.commit()
            return row[0]
    cur = conn.execute("INSERT INTO upi_paid (at, vpa, name, amount, source, handoff_id) VALUES (?, ?, ?, ?, ?, ?)",
                       (float(now), vpa, name or None, amount or None, source,
                        int(handoff_id) if handoff_id is not None else None))
    conn.commit()
    return cur.lastrowid


def forget_opened(conn, vpa, since):
    """The payment failed: drop the newest one noted only because the UPI app was opened."""
    cur = conn.execute("DELETE FROM upi_paid WHERE id = (SELECT id FROM upi_paid WHERE vpa = ? AND source = 'opened' "
                       "AND at >= ? ORDER BY id DESC LIMIT 1)", ((vpa or "").strip().lower(), float(since)))
    conn.commit()
    return cur.rowcount


def paid_history(conn, since=0.0):
    rows = conn.execute("SELECT " + ", ".join(_PAID_COLS) + " FROM upi_paid WHERE at >= ? ORDER BY at",
                        (float(since),)).fetchall()
    return [dict(zip(_PAID_COLS, r)) for r in rows]
