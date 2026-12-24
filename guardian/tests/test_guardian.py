"""Guardian-assisted identification: unknown-person records, guardian actions,
and the main-loop reload. Runs without cameras or face models: embeddings are
synthetic 128-number vectors (one base vector per "person" plus small noise),
compared with the real face_id.cosine and thresholds.

    python -m unittest discover -s guardian/tests -t .
"""

import os
import shutil
import sqlite3
import tempfile
import unittest

import numpy as np

import face_id
from guardian import identify as G
from guardian import paths, store
from guardian.main_loop import GuardianHooks
from guardian.sync import SettingsWatcher
from guardian.unknown_tracker import UnknownPersonTracker
from people import NO_FACE, UNKNOWN, PersonIdentityGate

RNG = np.random.default_rng(42)


def person():
    return RNG.normal(size=128).astype(np.float32)


def sample(base, noise=0.15):
    return (base + RNG.normal(scale=noise * np.linalg.norm(base) / np.sqrt(128), size=128)).astype(np.float32)


def frame():
    f = np.zeros((480, 640, 3), np.uint8)
    f[60:300, 200:360] = (90, 140, 200)
    return f


BOX = (200, 60, 360, 460)


def new_db():
    conn = sqlite3.connect(":memory:")
    conn.execute("CREATE TABLE face_profiles (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, embedding BLOB, "
                 "created_at REAL)")
    conn.execute("CREATE TABLE people_profiles (name TEXT PRIMARY KEY, face_hist BLOB, cloth_hist BLOB, "
                 "created_at REAL)")
    conn.execute("CREATE TABLE events (id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL, name TEXT, event TEXT, "
                 "zone TEXT, world_angle REAL, session_id TEXT, dist_feet REAL, detail TEXT)")
    store.migrate(conn)
    return conn


def register(conn, name, base, n=3):
    conn.executemany("INSERT INTO face_profiles (name, embedding, created_at) VALUES (?, ?, 1)",
                     [(name, store.to_blob(sample(base)), ) for _ in range(n)])
    conn.commit()


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.conn = new_db()
        self.addCleanup(self.conn.close)
        self.tracker = UnknownPersonTracker(self.conn, "run1", private_base=self.tmp)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def see(self, tid, base, now, n=1, result=UNKNOWN, gate=None, eye=40.0, profiles=None):
        rec = None
        for i in range(n):
            emb = sample(base) if base is not None else None
            rec = self.tracker.observe(tid, result, emb, eye, frame(), BOX, now + i * 0.1,
                                       room="Kitchen", gate_label=gate, profiles=profiles)
        return rec

    def records(self):
        return self.conn.execute("SELECT id, status, photo_file, room FROM unknown_people ORDER BY id").fetchall()

    def photos(self):
        return sorted(os.listdir(paths.subdir(paths.UNKNOWN_FACES, self.tmp)))


class UnknownDetectionTests(Base):
    def test_one_record_and_one_photo_per_tracked_person(self):
        stranger = person()
        rec = self.see(1, stranger, 100.0, n=40)
        self.assertIsNotNone(rec)
        self.assertEqual(len(self.records()), 1)
        self.assertEqual(self.photos(), [f"unknown_{rec}.jpg"])
        n = self.conn.execute("SELECT COUNT(*) FROM unknown_face_samples").fetchone()[0]
        self.assertEqual(n, UnknownPersonTracker.SAVED_SAMPLES)
        self.assertEqual(self.records()[0][3], "Kitchen")

    def test_needs_three_clear_unknown_faces(self):
        stranger = person()
        self.assertIsNone(self.see(1, stranger, 100.0, n=2))
        self.assertIsNone(self.see(1, None, 101.0, n=10, result=NO_FACE))   # back of the head: nothing
        self.assertEqual(self.records(), [])
        self.assertIsNotNone(self.see(1, stranger, 102.0, n=1))

    def test_no_face_never_creates_a_record(self):
        self.see(1, None, 100.0, n=50, result=NO_FACE)
        self.assertEqual(self.records(), [])
        self.assertEqual(self.photos(), [])

    def test_registered_person_with_borderline_frames_creates_nothing(self):
        # face_id said "Sneha" on some checks and UNKNOWN on others: not a stranger
        sneha = person()
        for i, r in enumerate([UNKNOWN, "Sneha", UNKNOWN, UNKNOWN, "Sneha", UNKNOWN]):
            self.tracker.observe(1, r, sample(sneha), 40, frame(), BOX, 100 + i * 0.1, gate_label=None)
        self.assertEqual(self.records(), [])

    def test_gate_naming_the_track_marks_record_matched_and_deletes_photo(self):
        p = person()
        rec = self.see(1, p, 100.0, n=4)
        self.assertEqual(len(self.photos()), 1)
        self.see(1, p, 101.0, n=1, result="Asha", gate="Asha")
        row = self.conn.execute("SELECT status, identified_name, photo_file FROM unknown_people WHERE id = ?",
                                (rec,)).fetchone()
        self.assertEqual(row, (store.MATCHED, "Asha", None))
        self.assertEqual(self.photos(), [])
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM unknown_face_samples").fetchone()[0], 0)

    def test_inconsistent_samples_create_nothing(self):
        # the track jumped between two different people
        a, b = person(), person()
        for i in range(6):
            self.tracker.observe(1, UNKNOWN, sample(a if i % 2 else b), 40, frame(), BOX, 100 + i * 0.1)
        self.assertEqual(self.records(), [])

    def test_bytetrack_renumbering_continues_the_same_record(self):
        p = person()
        r1 = self.see(1, p, 100.0, n=5)
        r2 = self.see(2, p, 102.0, n=5)               # new id 2 s later, same face
        self.assertEqual(r1, r2)
        self.assertEqual(len(self.records()), 1)
        self.assertEqual(len(self.photos()), 1)

    def test_two_different_strangers_get_two_records(self):
        r1 = self.see(1, person(), 100.0, n=5)
        r2 = self.see(2, person(), 100.5, n=5)
        self.assertNotEqual(r1, r2)
        self.assertEqual(len(self.photos()), 2)

    def test_same_face_much_later_is_new_record_flagged_not_merged(self):
        p = person()
        r1 = self.see(1, p, 100.0, n=5)
        self.tracker.prune(200.0)
        r2 = self.see(7, p, 5000.0, n=5)
        self.assertNotEqual(r1, r2)
        kind, ref = self.conn.execute("SELECT possible_match_kind, possible_match_ref FROM unknown_people "
                                      "WHERE id = ?", (r2,)).fetchone()
        self.assertEqual((kind, ref), ("unknown", str(r1)))

    def test_better_photo_replaces_same_file(self):
        p = person()
        rec = self.see(1, p, 100.0, n=4, eye=30.0)
        q1 = self.conn.execute("SELECT photo_quality FROM unknown_people WHERE id=?", (rec,)).fetchone()[0]
        self.see(1, p, 101.0, n=2, eye=60.0)
        q2 = self.conn.execute("SELECT photo_quality FROM unknown_people WHERE id=?", (rec,)).fetchone()[0]
        self.assertGreater(q2, q1)
        self.assertEqual(self.photos(), [f"unknown_{rec}.jpg"])

    @unittest.skipIf(os.name == "nt", "POSIX file mode bits do not apply on Windows")
    def test_photos_are_private(self):
        self.see(1, person(), 100.0, n=4)
        d = paths.subdir(paths.UNKNOWN_FACES, self.tmp)
        self.assertEqual(os.stat(d).st_mode & 0o777, 0o700)
        self.assertEqual(os.stat(os.path.join(d, self.photos()[0])).st_mode & 0o777, 0o600)


class GuardianActionTests(Base):
    def make_unknown(self, base, tid=1, now=100.0):
        return self.see(tid, base, now, n=5)

    def test_identify_registers_face_and_persists(self):
        p = person()
        uid = self.make_unknown(p)
        prev = G.preview_identify(self.conn, uid, "ravi kumar", "Friend")
        self.assertEqual(prev["name"], "Ravi Kumar")
        with self.assertRaises(G.GuardianError):                  # confirmation step is required
            G.identify(self.conn, uid, "Ravi Kumar", "Friend")
        out = G.identify(self.conn, uid, "Ravi Kumar", "Friend", confirm=True, base=self.tmp)
        self.assertEqual(out["name"], "Ravi Kumar")
        profiles = store.registered_profiles(self.conn)
        self.assertIn("Ravi Kumar", profiles)
        # The real face_id decision now names a new sample of this face
        name, best, _ = face_id.decide(sample(p), profiles)
        self.assertEqual(name, "Ravi Kumar")
        people = {x["name"]: x for x in G.list_people(self.conn)}
        self.assertEqual(people["Ravi Kumar"]["relationship"], "Friend")
        self.assertTrue(people["Ravi Kumar"]["has_photo"])
        self.assertEqual(G.list_unknown(self.conn), [])          # no longer pending
        self.assertIsNotNone(store.get_setting(self.conn, store.PROFILES_VERSION_KEY))

    def test_identified_person_not_recorded_as_unknown_again(self):
        p = person()
        uid = self.make_unknown(p)
        G.identify(self.conn, uid, "Ravi", None, confirm=True, base=self.tmp)
        self.tracker.prune(500.0)
        # next session: face_id recognises them, the gate names the track -> nothing new
        for i in range(6):
            self.tracker.observe(9, "Ravi", sample(p), 40, frame(), BOX, 1000 + i * 0.1,
                                 gate_label="Ravi" if i >= 2 else None)
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM unknown_people WHERE status='PENDING'")
                         .fetchone()[0], 0)

    def test_same_name_needs_explicit_add_to_existing(self):
        a = person()
        register(self.conn, "Ravi", a)
        uid = self.make_unknown(a)
        with self.assertRaises(G.GuardianError) as cm:
            G.identify(self.conn, uid, "ravi", confirm=True)
        self.assertEqual(cm.exception.status, 409)
        out = G.identify(self.conn, uid, "ravi", confirm=True, add_to_existing=True, base=self.tmp)
        self.assertTrue(out["added_to_existing"])
        names = {r[0] for r in self.conn.execute("SELECT DISTINCT name FROM face_profiles")}
        self.assertEqual(names, {"Ravi"})                          # no duplicate identity

    def test_lookalike_warning_in_preview(self):
        a = person()
        register(self.conn, "Meera", a)
        uid = self.make_unknown(a)
        prev = G.preview_identify(self.conn, uid, "Someone Else")
        self.assertEqual(prev["lookalikes"][0]["name"], "Meera")

    def test_rejects_bad_names_and_relationships(self):
        uid = self.make_unknown(person())
        for bad in ("", "   ", "<script>", "a" * 60, "../../etc"):
            with self.assertRaises(G.GuardianError):
                G.preview_identify(self.conn, uid, bad)
        with self.assertRaises(G.GuardianError):
            G.preview_identify(self.conn, uid, "Ravi", "Boss")

    def test_dismiss_deletes_record_samples_history_and_photo(self):
        uid = self.make_unknown(person())
        self.assertEqual(len(self.photos()), 1)
        G.dismiss_unknown(self.conn, uid, base=self.tmp)
        self.assertEqual(self.photos(), [])
        for t in ("unknown_people", "unknown_face_samples", "unknown_sightings"):
            self.assertEqual(self.conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0], 0)

    def test_edit_and_delete_registered_person(self):
        p = person()
        uid = self.make_unknown(p)
        G.identify(self.conn, uid, "Ravi", "Friend", confirm=True, base=self.tmp)
        self.conn.execute("INSERT INTO events (ts, name, event) VALUES (1, 'ravi', 'APPEARED')")
        G.update_person(self.conn, "ravi", new_name="Ravi Kumar", relationship="Neighbour")
        people = {x["name"]: x for x in G.list_people(self.conn)}
        self.assertEqual(people["Ravi Kumar"]["relationship"], "Neighbour")
        self.assertNotIn("Ravi", people)
        self.assertEqual(self.conn.execute("SELECT name FROM events").fetchone()[0], "ravi kumar")
        G.delete_person(self.conn, "Ravi Kumar", base=self.tmp)
        self.assertEqual(G.list_people(self.conn), [])
        self.assertEqual(self.photos(), [])
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM events").fetchone()[0], 0)

    def test_rename_onto_existing_name_is_refused(self):
        register(self.conn, "Asha", person())
        register(self.conn, "Meera", person())
        with self.assertRaises(G.GuardianError):
            G.update_person(self.conn, "Asha", new_name="meera")

    def test_duplicates_found_and_merged(self):
        a = person()
        register(self.conn, "Papa", a)
        register(self.conn, "Dad", a)
        register(self.conn, "Asha", person())
        dup = G.duplicates(self.conn)
        self.assertEqual([(d["a"], d["b"]) for d in dup if d["kind"] == "registered"], [("Dad", "Papa")])
        G.merge_people(self.conn, "Dad", "Papa")
        names = {r[0] for r in self.conn.execute("SELECT DISTINCT name FROM face_profiles")}
        self.assertEqual(names, {"Papa", "Asha"})
        self.assertEqual(G.duplicates(self.conn), [])

    def test_merge_unknown_records(self):
        p = person()
        r1 = self.see(1, p, 100.0, n=5)
        self.tracker.prune(200.0)
        r2 = self.see(2, p, 5000.0, n=5)
        self.assertEqual(len(self.photos()), 2)
        G.merge_unknown(self.conn, r2, r1, base=self.tmp)
        self.assertEqual([r[0] for r in self.records()], [r1])
        self.assertEqual(len(self.photos()), 1)
        self.assertEqual(self.conn.execute("SELECT sightings FROM unknown_people").fetchone()[0], 2)

    def test_too_few_samples_cannot_register(self):
        uid = self.make_unknown(person())
        self.conn.execute("DELETE FROM unknown_face_samples WHERE id IN "
                          "(SELECT id FROM unknown_face_samples LIMIT 4)")
        with self.assertRaises(G.GuardianError) as cm:
            G.preview_identify(self.conn, uid, "Ravi")
        self.assertEqual(cm.exception.status, 422)

    def test_photo_path_cannot_escape_private_folder(self):
        uid = self.make_unknown(person())
        self.conn.execute("UPDATE unknown_people SET photo_file = '../../sense_memory.db' WHERE id = ?", (uid,))
        self.assertIsNone(G.unknown_photo_path(self.conn, uid, self.tmp))
        self.assertIsNone(paths.resolve(paths.UNKNOWN_FACES, "../x.jpg", self.tmp))
        self.assertIsNone(paths.resolve(paths.UNKNOWN_FACES, "/etc/passwd", self.tmp))


class MainLoopReloadTests(unittest.TestCase):
    """The running main loop picks up dashboard changes without a restart."""

    def test_reload_after_identify_and_delete(self):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        conn = new_db()
        self.addCleanup(conn.close)
        known = {}

        class FakeFaceID:
            profiles = {}

        fid = FakeFaceID()

        def refresh():
            fid.profiles = store.registered_profiles(conn)
            known.clear()
            known.update({n: 1 for n in fid.profiles})

        gate = PersonIdentityGate()
        hooks = GuardianHooks(conn, "run1", fid, gate, refresh, known, private_base=tmp)
        hooks.watcher.interval = 0.0
        p = person()
        for i in range(5):
            hooks.on_face_check(1, UNKNOWN, sample(p), 40, frame(), BOX, 100 + i * 0.1)
        uid = conn.execute("SELECT id FROM unknown_people").fetchone()[0]
        G.identify(conn, uid, "Kiran", confirm=True, base=tmp, now=200.0)
        hooks.per_frame(201.0, frame(), lambda: {"camera": "on"})
        self.assertIn("Kiran", known)
        self.assertEqual(face_id.decide(sample(p), fid.profiles)[0], "Kiran")
        # the gate had named a track Kiran; deleting Kiran clears it
        for _ in range(3):
            gate.observe(5, "Kiran")
        self.assertEqual(gate.label(5), "Kiran")
        G.delete_person(conn, "Kiran", base=tmp, now=300.0)
        hooks.per_frame(301.0, frame(), lambda: {"camera": "on"})
        self.assertNotIn("Kiran", known)
        self.assertIsNone(gate.label(5))
        # heartbeat written
        self.assertIn("camera", store.get_setting(conn, "sense_status"))

    def test_watcher_reports_changes_only(self):
        conn = new_db()
        self.addCleanup(conn.close)
        w = SettingsWatcher(conn, ("a",), interval=0.0)
        self.assertEqual(w.poll(1.0), set())
        store.set_setting(conn, "a", "1")
        self.assertEqual(w.poll(2.0), {"a"})
        self.assertEqual(w.poll(3.0), set())

    def test_live_view_off_by_default_and_cleaned_up(self):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        conn = new_db()
        self.addCleanup(conn.close)

        class F:
            profiles = {}
        hooks = GuardianHooks(conn, "r", F(), PersonIdentityGate(), lambda: None, {}, private_base=tmp)
        hooks.watcher.interval = 0.0
        live = os.path.join(paths.subdir(paths.LIVE, tmp), "latest.jpg")
        hooks.per_frame(10.0, frame(), lambda: {})
        self.assertFalse(os.path.exists(live))
        store.set_setting(conn, "live_view_enabled", "1")
        hooks.per_frame(11.0, frame(), lambda: {})
        self.assertTrue(os.path.exists(live))
        store.set_setting(conn, "live_view_enabled", "0")
        hooks.per_frame(13.0, frame(), lambda: {})
        self.assertFalse(os.path.exists(live))


if __name__ == "__main__":
    unittest.main()
