"""Guardian sign-in for the SENSE dashboard.

* Passwords are hashed with scrypt (Python standard library, salted, memory-
  hard). Only the hash is stored, in the household database.
* A sign-in creates a random 256-bit session token. The browser keeps it in an
  HttpOnly, SameSite=Strict cookie; the database keeps only its SHA-256, so a
  copied database cannot be used to sign in.
* Every state-changing request must also send the session's CSRF token in the
  X-CSRF-Token header (and, if the browser sends one, a matching Origin).
* Repeated wrong passwords lock that address out for a while.
* Nothing here prints passwords or tokens.

Create or reset a guardian account from a terminal on the SENSE computer:

    python -m portal.auth set-password <username>

On a brand-new install the dashboard also offers a one-time "create guardian
account" screen, but ONLY to a browser on the SENSE computer itself
(localhost), so nobody else on the Wi-Fi can claim it first.
"""

import getpass
import hashlib
import hmac
import os
import re
import secrets
import sqlite3
import sys
import time

COOKIE = "sense_session"
SESSION_TTL_S = 12 * 3600          # signed out after 12 hours
IDLE_TTL_S = 2 * 3600              # or after 2 hours without activity
MAX_FAILS = 5                      # wrong passwords per address ...
LOCK_WINDOW_S = 15 * 60            # ... within 15 minutes -> locked for 15 minutes
MIN_PASSWORD = 10
USERNAME_RE = re.compile(r"^[A-Za-z0-9_.-]{3,32}$")

_SCRYPT = {"n": 2 ** 14, "r": 8, "p": 1, "dklen": 32}

SCHEMA = (
    """CREATE TABLE IF NOT EXISTS guardian_accounts (
        username TEXT PRIMARY KEY COLLATE NOCASE,
        password_hash TEXT NOT NULL,
        created_at REAL,
        updated_at REAL
    )""",
    """CREATE TABLE IF NOT EXISTS portal_sessions (
        token_hash TEXT PRIMARY KEY,
        username TEXT NOT NULL,
        csrf_token TEXT NOT NULL,
        created_at REAL NOT NULL,
        last_seen REAL NOT NULL,
        expires_at REAL NOT NULL
    )""",
)


class AuthError(Exception):
    def __init__(self, message, status=401):
        super().__init__(message)
        self.message, self.status = message, status


def migrate(conn):
    for sql in SCHEMA:
        conn.execute(sql)
    conn.commit()


# ------------------------------------------------------------------ passwords
def hash_password(password):
    salt = os.urandom(16)
    dk = hashlib.scrypt(password.encode("utf-8"), salt=salt, **_SCRYPT)
    return "scrypt${n}${r}${p}${salt}${dk}".format(salt=salt.hex(), dk=dk.hex(), **_SCRYPT)


def verify_password(password, stored):
    try:
        algo, n, r, p, salt, dk = stored.split("$")
        if algo != "scrypt":
            return False
        test = hashlib.scrypt(password.encode("utf-8"), salt=bytes.fromhex(salt), n=int(n), r=int(r),
                              p=int(p), dklen=len(bytes.fromhex(dk)))
        return hmac.compare_digest(test, bytes.fromhex(dk))
    except (ValueError, TypeError):
        return False


_DUMMY_HASH = None


def _dummy_hash():
    """Spend the same time on unknown usernames, so timing does not reveal them."""
    global _DUMMY_HASH
    if _DUMMY_HASH is None:
        _DUMMY_HASH = hash_password(secrets.token_hex(8))
    return _DUMMY_HASH


def check_new_password(password, username=""):
    if len(password) < MIN_PASSWORD:
        raise AuthError(f"Use at least {MIN_PASSWORD} characters.", 400)
    if len(password) > 256:
        raise AuthError("That password is too long.", 400)
    if username and password.lower() == username.lower():
        raise AuthError("The password can't be the same as the username.", 400)
    if len(set(password)) < 4:
        raise AuthError("That password is too easy to guess.", 400)


# ------------------------------------------------------------------ accounts
def has_accounts(conn):
    return conn.execute("SELECT 1 FROM guardian_accounts LIMIT 1").fetchone() is not None


def set_password(conn, username, password, now=None):
    if not USERNAME_RE.match(username or ""):
        raise AuthError("Usernames use 3-32 letters, digits, '.', '_' or '-'.", 400)
    check_new_password(password, username)
    now = time.time() if now is None else now
    h = hash_password(password)
    with conn:
        conn.execute("INSERT INTO guardian_accounts (username, password_hash, created_at, updated_at) "
                     "VALUES (?, ?, ?, ?) ON CONFLICT(username) DO UPDATE SET "
                     "password_hash = excluded.password_hash, updated_at = excluded.updated_at",
                     (username, h, now, now))
        conn.execute("DELETE FROM portal_sessions WHERE username = ? COLLATE NOCASE", (username,))   # sign out everywhere


def change_password(conn, username, old_password, new_password):
    row = conn.execute("SELECT password_hash FROM guardian_accounts WHERE username = ?", (username,)).fetchone()
    if not row or not verify_password(old_password, row[0]):
        raise AuthError("The current password is not correct.", 403)
    set_password(conn, username, new_password)


# ------------------------------------------------------------------ rate limiting
class LoginLimiter:
    def __init__(self, max_fails=MAX_FAILS, window_s=LOCK_WINDOW_S, clock=time.time):
        self.max_fails, self.window_s, self.clock = max_fails, window_s, clock
        self.fails = {}       # address -> [timestamps]

    def locked(self, addr):
        now = self.clock()
        recent = [t for t in self.fails.get(addr, []) if now - t < self.window_s]
        self.fails[addr] = recent
        return len(recent) >= self.max_fails

    def failed(self, addr):
        self.fails.setdefault(addr, []).append(self.clock())

    def succeeded(self, addr):
        self.fails.pop(addr, None)


# ------------------------------------------------------------------ sessions
def _token_hash(token):
    return hashlib.sha256(token.encode("ascii")).hexdigest()


def login(conn, username, password, now=None):
    """Returns (token, csrf_token). Raises AuthError with a generic message."""
    now = time.time() if now is None else now
    row = conn.execute("SELECT username, password_hash FROM guardian_accounts WHERE username = ?",
                       (str(username or ""),)).fetchone()
    ok = verify_password(str(password or ""), row[1] if row else _dummy_hash())
    if not row or not ok:
        raise AuthError("Wrong username or password.")
    token, csrf = secrets.token_urlsafe(32), secrets.token_urlsafe(24)
    with conn:
        conn.execute("DELETE FROM portal_sessions WHERE expires_at < ? OR last_seen < ?", (now, now - IDLE_TTL_S))
        conn.execute("INSERT INTO portal_sessions (token_hash, username, csrf_token, created_at, last_seen, expires_at) "
                     "VALUES (?, ?, ?, ?, ?, ?)", (_token_hash(token), row[0], csrf, now, now, now + SESSION_TTL_S))
    return token, csrf


def session_for(conn, token, now=None, touch=True):
    """{'username', 'csrf'} for a valid token, else None."""
    if not token or len(token) > 200:
        return None
    now = time.time() if now is None else now
    th = _token_hash(token)
    row = conn.execute("SELECT username, csrf_token, last_seen, expires_at FROM portal_sessions WHERE token_hash = ?",
                       (th,)).fetchone()
    if not row:
        return None
    if now > row[3] or now - row[2] > IDLE_TTL_S:
        with conn:
            conn.execute("DELETE FROM portal_sessions WHERE token_hash = ?", (th,))
        return None
    if touch and now - row[2] > 30:
        with conn:
            conn.execute("UPDATE portal_sessions SET last_seen = ? WHERE token_hash = ?", (now, th))
    return {"username": row[0], "csrf": row[1]}


def logout(conn, token):
    if token:
        with conn:
            conn.execute("DELETE FROM portal_sessions WHERE token_hash = ?", (_token_hash(token),))


def csrf_ok(session, header_value):
    return bool(session and header_value) and hmac.compare_digest(str(session["csrf"]), str(header_value))


def cookie_header(token, max_age=SESSION_TTL_S, secure=False):
    attrs = [f"{COOKIE}={token}", "Path=/", "HttpOnly", "SameSite=Strict", f"Max-Age={int(max_age)}"]
    if secure:
        attrs.append("Secure")
    return "; ".join(attrs)


def clear_cookie_header():
    return f"{COOKIE}=; Path=/; HttpOnly; SameSite=Strict; Max-Age=0"


def token_from_cookie(cookie_header_value):
    for part in (cookie_header_value or "").split(";"):
        k, _, v = part.strip().partition("=")
        if k == COOKIE:
            return v
    return None


# ------------------------------------------------------------------ CLI
def _cli(argv):
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    from portal.db import connect
    if len(argv) != 2 or argv[0] != "set-password":
        print("Usage: python -m portal.auth set-password <username>")
        return 2
    username = argv[1]
    pw = getpass.getpass(f"New password for {username}: ")
    if pw != getpass.getpass("Type it again: "):
        print("The two passwords are different. Nothing changed.")
        return 1
    conn = connect()
    migrate(conn)
    try:
        set_password(conn, username, pw)
    except AuthError as e:
        print(e.message)
        return 1
    finally:
        conn.close()
    print(f"Guardian account '{username}' is ready. Sign in on the dashboard.")
    return 0


if __name__ == "__main__":
    sys.exit(_cli(sys.argv[1:]))
