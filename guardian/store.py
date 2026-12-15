"""Additive SQLite tables for guardian-assisted identification.

Nothing here changes or deletes an existing table. migrate() only creates
tables that are missing, so it is safe to run on every start, from the main
loop and from the dashboard (two processes, one database file).

    unknown_people        one row per unfamiliar person SENSE saw clearly
    unknown_face_samples  their SFace embeddings (128 float32), for registration
    unknown_sightings     when and where they were seen (detection history)
    person_details        relationship and photo for a registered person;
                          the identity itself stays in face_profiles

Registered identities remain where face_id.py and memory_db.py already keep
them: face_profiles (name, embedding). Registration adds rows there in exactly
the format memory_db.save_face_embeddings() writes.
"""

import time

import numpy as np

PENDING = "PENDING"          # waiting for the guardian
IDENTIFIED = "IDENTIFIED"    # the guardian named them; now in face_profiles
MATCHED = "MATCHED"          # turned out to be someone already registered
STATUSES = (PENDING, IDENTIFIED, MATCHED)

RELATIONSHIPS = ("Friend", "Relative", "Neighbour", "Caregiver", "Other")

PROFILES_VERSION_KEY = "face_profiles_version"   # settings key: bumped on every dashboard change

SCHEMA = (
    """CREATE TABLE IF NOT EXISTS unknown_people (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        first_seen REAL NOT NULL,
        last_seen REAL NOT NULL,
        session_id TEXT,
        track_id INTEGER,
        room TEXT,
        photo_file TEXT,
        photo_quality REAL DEFAULT 0,
        sightings INTEGER DEFAULT 1,
        status TEXT NOT NULL DEFAULT 'PENDING',
        identified_name TEXT,
        resolved_at REAL,
        possible_match_kind TEXT,
        possible_match_ref TEXT,
        possible_match_score REAL
    )""",
    "CREATE INDEX IF NOT EXISTS idx_unknown_people_status ON unknown_people(status, last_seen)",
    """CREATE TABLE IF NOT EXISTS unknown_face_samples (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        unknown_id INTEGER NOT NULL,
        embedding BLOB NOT NULL,
        quality REAL DEFAULT 0,
        ts REAL
    )""",
    "CREATE INDEX IF NOT EXISTS idx_unknown_samples ON unknown_face_samples(unknown_id)",
    """CREATE TABLE IF NOT EXISTS unknown_sightings (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        unknown_id INTEGER NOT NULL,
        ts REAL NOT NULL,
        room TEXT,
        session_id TEXT
    )""",
    "CREATE INDEX IF NOT EXISTS idx_unknown_sightings ON unknown_sightings(unknown_id, ts)",
    """CREATE TABLE IF NOT EXISTS person_details (
        name TEXT PRIMARY KEY COLLATE NOCASE,
        relationship TEXT,
        photo_file TEXT,
        source TEXT,
        created_at REAL,
        updated_at REAL
    )""",
    """CREATE TABLE IF NOT EXISTS settings (
        key TEXT PRIMARY KEY,
        value TEXT
    )""",
)


def migrate(conn):
    for sql in SCHEMA:
        conn.execute(sql)
    conn.commit()


def to_blob(embedding):
    return np.asarray(embedding, np.float32).ravel().tobytes()


def from_blob(blob):
    return np.frombuffer(blob, np.float32)


def bump_profiles_version(conn, now=None):
    """Tell the running main loop to reload faces (it polls this setting)."""
    value = repr(time.time() if now is None else now)
    conn.execute("INSERT INTO settings (key, value) VALUES (?, ?) "
                 "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                 (PROFILES_VERSION_KEY, value))


def get_setting(conn, key, default=None):
    try:
        row = conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
    except Exception:  # noqa: BLE001  (table missing in a brand-new database)
        return default
    return row[0] if row else default


def set_setting(conn, key, value):
    conn.execute("INSERT INTO settings (key, value) VALUES (?, ?) "
                 "ON CONFLICT(key) DO UPDATE SET value = excluded.value", (key, str(value)))


def samples_for(conn, unknown_id):
    rows = conn.execute("SELECT embedding FROM unknown_face_samples WHERE unknown_id = ? ORDER BY quality DESC",
                        (unknown_id,)).fetchall()
    return [from_blob(r[0]) for r in rows]


def registered_profiles(conn):
    """{name: array (k, 128)} from face_profiles (the existing identity table)."""
    out = {}
    try:
        rows = conn.execute("SELECT name, embedding FROM face_profiles").fetchall()
    except Exception:  # noqa: BLE001
        return out
    for name, blob in rows:
        if blob:
            out.setdefault(name, []).append(from_blob(blob))
    return {n: np.vstack(v) for n, v in out.items()}
