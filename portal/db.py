"""The dashboard's connection to the household database (the same file the
main loop uses; SQLite WAL lets both processes use it at once)."""

import os
import sqlite3

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def db_path():
    return os.path.abspath(os.environ.get("SENSE_DB_PATH") or os.path.join(ROOT, "sense_memory.db"))


def connect(path=None):
    conn = sqlite3.connect(path or db_path(), timeout=5.0, check_same_thread=False)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA busy_timeout=5000")
    return conn


def table_exists(conn, name):
    return conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)).fetchone() is not None
