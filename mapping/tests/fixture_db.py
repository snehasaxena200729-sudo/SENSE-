"""A household-like SENSE database for tests, built from scratch.

Tests used to copy the real sense_memory.db from the repository. That made
them depend on whatever the user had taught SENSE: once two rooms were taught
for real, SchemaTests.test_repeatable failed, and once the database stopped
being tracked by git (it is personal data) a fresh clone had no file to copy.

build(path) creates every table memory_db creates, with a few records in the
tables mapping must never touch, and NO rooms (the state a new user starts in).
"""

import os
import sqlite3
import time

import numpy as np


def build(path, rooms=()):
    """Create a fixture database at `path`. Optional `rooms`: names to pre-register
    through the mapping package, to simulate a home that was already taught."""
    import memory_db
    if os.path.exists(path):
        os.remove(path)
    old_path, old_conn = memory_db.DB_PATH, memory_db._conn
    memory_db._conn = None
    memory_db.DB_PATH = path
    try:
        memory_db.init_database()
        t = 1_700_000_000.0
        memory_db.save_object_observation("my bottle", "on your left", 120, 300,
                                          status="VISIBLE", world_angle=-30.0, session_id="fixture",
                                          dist_feet=3.0)
        memory_db.save_object_observation("laptop", "straight ahead", 320, 260,
                                          status="OUT_OF_VIEW", world_angle=0.0, session_id="fixture")
        sig = np.zeros((16, 20), np.float32)
        memory_db.save_person_visual_profile("Legacy Person", sig, sig)
        memory_db.save_custom_object_profile("my cup", "cup", sig)
        rng = np.random.default_rng(7)
        memory_db.save_face_embeddings("Test Person", rng.normal(size=(3, 128)).astype(np.float32),
                                       created_at=t)
        memory_db.log_event(t, "my bottle", "APPEARED", zone="on your left", session_id="fixture")
        memory_db.set_setting("alert_level", "normal")
        memory_db._get_conn().commit()
    finally:
        memory_db.close()
        memory_db.DB_PATH, memory_db._conn = old_path, old_conn
    if rooms:
        import mapping
        conn = sqlite3.connect(path)
        home = mapping.create("fixture", conn)
        for name in rooms:
            home.rooms.register(name, "fixture", now=time.time())
        conn.commit()
        conn.close()
    return path
