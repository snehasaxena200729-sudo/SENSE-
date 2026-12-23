"""Dashboard server: sign-in on every route, CSRF, lockout, no file leaks,
and the guardian workflows through the real HTTP API.

    python -m unittest discover -s portal/tests -t .
"""

import http.client
import json
import os
import shutil
import sqlite3
import tempfile
import threading
import unittest

import numpy as np

from guardian import store as gstore
from guardian.unknown_tracker import UnknownPersonTracker
from people import UNKNOWN
from portal import auth, server

PASSWORD = "correct horse battery"


class Client:
    def __init__(self, port):
        self.port, self.cookie, self.csrf = port, None, None

    def req(self, method, path, body=None, headers=None, raw=False):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=20)
        hdr = dict(headers or {})
        if self.cookie:
            hdr["Cookie"] = self.cookie
        data = None
        if body is not None:
            data = json.dumps(body).encode()
            hdr.setdefault("Content-Type", "application/json")
        if method == "POST" and self.csrf and "X-CSRF-Token" not in hdr:
            hdr["X-CSRF-Token"] = self.csrf
        c.request(method, path, body=data, headers=hdr)
        r = c.getresponse()
        payload = r.read()
        set_cookie = r.getheader("Set-Cookie")
        if set_cookie:
            self.cookie = set_cookie.split(";")[0]
        out = (r.status, payload if raw else (json.loads(payload) if payload and
               (r.getheader("Content-Type") or "").startswith("application/json") else payload), r)
        c.close()
        return out

    def login(self, user="guardian", pw=PASSWORD):
        st, data, _ = self.req("POST", "/api/login", {"username": user, "password": pw})
        if st == 200:
            self.csrf = data["csrf"]
        return st, data


class PortalBase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        cls.db = os.path.join(cls.tmp, "home.db")
        cls.private = os.path.join(cls.tmp, "private")
        conn = sqlite3.connect(cls.db)
        conn.execute("CREATE TABLE face_profiles (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, embedding BLOB, created_at REAL)")
        conn.execute("CREATE TABLE events (id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL, name TEXT, event TEXT, zone TEXT, "
                     "world_angle REAL, session_id TEXT, dist_feet REAL, detail TEXT)")
        conn.execute("CREATE TABLE environmental_memory (object_name TEXT PRIMARY KEY, last_zone TEXT, last_x INTEGER, "
                     "last_y INTEGER, last_seen REAL, status TEXT, world_angle REAL, session_id TEXT, dist_feet REAL)")
        conn.execute("INSERT INTO environmental_memory VALUES ('my keys', 'on your left', 1, 2, 100, 'VISIBLE', 10, 's', 3)")
        conn.commit()
        auth.migrate(conn)
        auth.set_password(conn, "guardian", PASSWORD)
        conn.close()
        cls.spawned = []
        cls.httpd, _ = server.make_server("127.0.0.1", 0, db_file=cls.db, private_base=cls.private,
                                          spawn=lambda db, aid, base=None: cls.spawned.append(aid))
        cls.port = cls.httpd.server_address[1]
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def client(self):
        return Client(self.port)


class AuthTests(PortalBase):
    PROTECTED_GET = ["/api/data", "/api/overview", "/api/live", "/api/people", "/api/memory", "/api/sos/alerts",
                     "/api/sos/config", "/api/settings", "/api/unknown/history", "/api/unknown/1/photo",
                     "/api/people/photo?name=x", "/api/sos/alerts/1/snapshot", "/api/live/frame", "/snapshots/a.jpg",
                     "/api/reminders"]
    PROTECTED_POST = ["/api/sos/trigger", "/api/sos/dismiss", "/api/settings/speed", "/api/ping", "/api/review/name",
                      "/api/unknown/1/identify", "/api/people/delete", "/api/sos/config", "/api/account/password",
                      "/api/settings/language", "/api/reminders/add", "/api/reminders/1/cancel"]

    def test_everything_needs_sign_in(self):
        c = self.client()
        for p in self.PROTECTED_GET:
            self.assertEqual(c.req("GET", p)[0], 401, p)
        for p in self.PROTECTED_POST:
            self.assertEqual(c.req("POST", p, {})[0], 401, p)

    def test_app_shell_and_static_are_public_but_nothing_else(self):
        c = self.client()
        st, body, r = c.req("GET", "/", raw=True)
        self.assertEqual(st, 200)
        self.assertIn(b"SENSE Guardian", body)
        self.assertIn("default-src 'self'", r.getheader("Content-Security-Policy"))
        self.assertEqual(r.getheader("X-Frame-Options"), "DENY")
        self.assertIsNone(r.getheader("Access-Control-Allow-Origin"))
        self.assertEqual(c.req("GET", "/static/js/app.js")[0], 200)
        for p in ("/sense_memory.db", "/../sense_memory.db", "/static/../server.py", "/static/%2e%2e/server.py",
                  "/portal/server.py", "/memory_db.py", "/private_data/sos_config.json", "/snapshots/../../x"):
            self.assertIn(c.req("GET", p)[0], (401, 404), p)

    def test_login_logout_and_session_cookie_flags(self):
        c = self.client()
        st, body, r = c.req("POST", "/api/login", {"username": "guardian", "password": PASSWORD})
        self.assertEqual(st, 200)
        ck = r.getheader("Set-Cookie")
        for flag in ("HttpOnly", "SameSite=Strict", "Path=/"):
            self.assertIn(flag, ck)
        c.csrf = body["csrf"]
        self.assertEqual(c.req("GET", "/api/overview")[0], 200)
        self.assertEqual(c.req("POST", "/api/logout", {})[0], 200)
        c.cookie = ck.split(";")[0]            # replaying the old cookie must fail
        self.assertEqual(c.req("GET", "/api/overview")[0], 401)

    def test_wrong_password_is_generic_and_locks_out(self):
        server_limiter = self.httpd.RequestHandlerClass.limiter
        server_limiter.fails.clear()
        c = self.client()
        st, data = c.login("nobody", "whatever-password")
        self.assertEqual((st, data["error"]), (401, "That name or password is wrong."))
        st2, data2 = c.login("guardian", "wrong-password-1")
        self.assertEqual(data2["error"], data["error"])
        for _ in range(4):
            c.login("guardian", "wrong-password-1")
        st, data = c.login("guardian", PASSWORD)             # even the right password is refused now
        self.assertEqual(st, 429)
        server_limiter.fails.clear()

    def test_csrf_and_origin_required(self):
        c = self.client()
        c.login()
        good = c.csrf
        c.csrf = None
        self.assertEqual(c.req("POST", "/api/settings/speed", {"mode": "fast"}, headers={"X-CSRF-Token": "nope"})[0], 403)
        self.assertEqual(c.req("POST", "/api/settings/speed", {"mode": "fast"},
                               headers={"X-CSRF-Token": good, "Origin": "http://evil.example"})[0], 403)
        self.assertEqual(c.req("POST", "/api/settings/speed", {"mode": "fast"}, headers={"X-CSRF-Token": good})[0], 200)

    def test_setup_only_when_no_account(self):
        c = self.client()
        st, data, _ = c.req("POST", "/api/setup", {"username": "intruder", "password": "x" * 12})
        self.assertEqual(st, 403)
        st, s, _ = c.req("GET", "/api/session")
        self.assertFalse(s["setup_required"])

    def test_password_hashing(self):
        h = auth.hash_password("a long password")
        self.assertTrue(h.startswith("scrypt$"))
        self.assertNotIn("a long password", h)
        self.assertTrue(auth.verify_password("a long password", h))
        self.assertFalse(auth.verify_password("a long passworD", h))
        conn = sqlite3.connect(self.db)
        stored = conn.execute("SELECT password_hash FROM guardian_accounts").fetchone()[0]
        tokens = [r[0] for r in conn.execute("SELECT token_hash FROM portal_sessions")]
        conn.close()
        self.assertNotIn(PASSWORD, stored)
        self.assertTrue(all(len(t) == 64 for t in tokens))      # only SHA-256 of session tokens

    def test_weak_passwords_rejected(self):
        for pw in ("short", "guardian12", "aaaaaaaaaaaa"):
            with self.assertRaises(auth.AuthError):
                auth.check_new_password(pw, "guardian12")


class WorkflowTests(PortalBase):
    def setUp(self):
        self.c = self.client()
        self.assertEqual(self.c.login()[0], 200)

    def test_legacy_endpoints_still_work(self):
        st, d, _ = self.c.req("GET", "/api/data")
        self.assertEqual(st, 200)
        for k in ("inventory", "people", "custom_objects", "events", "rooms", "current_room", "pending_reviews",
                  "settings", "server_time"):
            self.assertIn(k, d)
        self.assertEqual(d["inventory"][0]["name"], "My Keys")
        self.assertEqual(self.c.req("POST", "/api/settings/speed", {"mode": "slow"})[1]["speech_mode"], "slow")
        self.assertEqual(self.c.req("POST", "/api/settings/speed", {"mode": "warp"})[0], 400)

    def test_reminders_from_the_dashboard(self):
        import time as _t
        from reminders.manager import Reminders
        st, d, _ = self.c.req("GET", "/api/reminders")
        self.assertEqual((st, d["active"]), (200, []))
        st, d, _ = self.c.req("POST", "/api/reminders/add", {"task": "take your medicine", "time": "21:00",
                                                              "when": "daily"})
        self.assertEqual(st, 200)
        self.assertEqual(d["active"][0]["task"], "take your medicine")
        self.assertEqual(d["active"][0]["repeat"], "daily")
        self.assertTrue(d["active"][0]["when"].startswith("every day at 9 PM"))
        rid = d["added"]
        for bad in ({"task": "", "time": "21:00"}, {"task": "x", "time": "25:00"}, {"task": "x" * 121, "time": "09:00"},
                    {"task": "x", "time": "09:00", "when": "weekly"}):
            self.assertEqual(self.c.req("POST", "/api/reminders/add", bad)[0], 400, bad)
        # SENSE (another process, same database) mentions it once, then says it at the time
        conn = sqlite3.connect(self.db)
        r = Reminders(conn)
        note = r.tick(_t.time(), can_speak=True)
        self.assertEqual(note, "Your guardian added a reminder: take your medicine, every day at 9 PM.")
        self.assertIsNone(r.tick(_t.time() + 6, can_speak=True))
        conn.close()
        st, d, _ = self.c.req("POST", f"/api/reminders/{rid}/cancel", {})
        self.assertEqual((st, d["active"]), (200, []))
        self.assertEqual(d["recent"][0]["state"], "cancelled")
        self.assertEqual(self.c.req("POST", "/api/reminders/99999/cancel", {})[0], 404)

    def test_home_map_view_and_save(self):
        from unittest import mock
        layout_file = os.path.join(self.tmp, "home_layout.json")
        with mock.patch.dict(os.environ, {"SENSE_HOME_LAYOUT": layout_file}):
            st, d, _ = self.c.req("GET", "/api/homemap")
            self.assertEqual(st, 200)
            self.assertFalse(d["saved"])
            self.assertIn("kitchen", d["layout"]["rooms"])
            self.assertIn("stove", d["layout"]["items"])
            self.assertTrue(any(x["name"] == "main gate" for x in d["doors"]))
            lay = d["layout"]
            lay["rooms"]["kitchen"]["w"] = 11
            st, d2, _ = self.c.req("POST", "/api/homemap/save", {"layout": lay})
            self.assertEqual(st, 200)
            self.assertTrue(d2["saved"])
            self.assertEqual(d2["layout"]["rooms"]["kitchen"]["w"], 11)
            self.assertTrue(os.path.isfile(layout_file))
            for bad in ({"layout": {"rooms": {"garage": {"x": 0, "y": 0, "w": 2, "h": 2}}}},
                        {"layout": {"step_m": "long"}}, {"layout": []}, {}):
                self.assertEqual(self.c.req("POST", "/api/homemap/save", bad)[0], 400, bad)
            self.assertEqual(self.c.req("GET", "/api/homemap")[1]["layout"]["rooms"]["kitchen"]["w"], 11)
        anon = self.client()
        self.assertEqual(anon.req("GET", "/api/homemap")[0], 401)
        self.assertEqual(anon.req("POST", "/api/homemap/save", {"layout": {}})[0], 401)

    def test_home_map_route_versions_and_picture(self):
        import base64
        from unittest import mock
        os.makedirs(os.path.join(self.tmp, "routes"), exist_ok=True)
        layout_file = os.path.join(self.tmp, "routes", "home_layout.json")
        with mock.patch.dict(os.environ, {"SENSE_HOME_LAYOUT": layout_file}):
            d = self.c.req("GET", "/api/homemap")[1]
            kitchen_w = d["layout"]["rooms"]["kitchen"]["w"]
            self.assertIn("main gate", d["places"])
            self.assertEqual(d["versions"], [])
            st, r, _ = self.c.req("POST", "/api/homemap/route", {"from": "main gate", "to": "stove"})
            self.assertEqual(st, 200)
            self.assertEqual(r["route"][0], "gate")
            self.assertTrue(r["lines"][0].startswith("Okay, the stove"))
            self.assertEqual(self.c.req("POST", "/api/homemap/route", {"from": "garage", "to": "stove"})[0], 400)
            # a hazard by the gate-pillar walk is spoken in the test route
            lay = d["layout"]
            lay["hazards"] = [{"kind": "stairs", "x": 0.3, "y": 2.0, "note": "two steps down"}]
            self.assertEqual(self.c.req("POST", "/api/homemap/save", {"layout": lay})[0], 200)
            r = self.c.req("POST", "/api/homemap/route", {"from": "main gate", "to": "stove"})[1]
            self.assertIn("Careful: stairs (two steps down) on the way.", r["lines"][1])
            lay["rooms"]["kitchen"]["w"] = 11
            d2 = self.c.req("POST", "/api/homemap/save", {"layout": lay})[1]
            self.assertEqual(len(d2["versions"]), 1)              # the map before the second save
            st, v, _ = self.c.req("GET", "/api/homemap/versions?id=" + d2["versions"][0]["id"])
            self.assertEqual((st, v["layout"]["rooms"]["kitchen"]["w"]), (200, kitchen_w))
            self.assertEqual(self.c.req("GET", "/api/homemap/versions?id=../x")[0], 404)
            # the floor plan picture
            jpeg = "data:image/jpeg;base64," + base64.b64encode(b"\xff\xd8\xff\xe0" + b"0" * 100).decode()
            self.assertEqual(self.c.req("POST", "/api/homemap/background", {"image": jpeg})[0], 200)
            self.assertTrue(self.c.req("GET", "/api/homemap")[1]["has_background"])
            self.assertEqual(self.c.req("POST", "/api/homemap/background", {"image": "data:image/png;base64,AAAA"})[0], 400)
            self.assertEqual(self.c.req("POST", "/api/homemap/background", {"image": None})[0], 200)
            self.assertFalse(self.c.req("GET", "/api/homemap")[1]["has_background"])
            live = self.c.req("GET", "/api/homemap/live")[1]
            self.assertIsNone(live["nav"])
        anon = self.client()
        self.assertEqual(anon.req("GET", "/api/homemap/live")[0], 401)
        self.assertEqual(anon.req("POST", "/api/homemap/route", {"from": "main gate", "to": "stove"})[0], 401)

    def test_home_map_from_a_picture(self):
        import base64
        from unittest import mock
        try:
            from mapping.tests.test_plan_from_image import floor_plan_jpeg
            jpeg = floor_plan_jpeg()
        except Exception:                                  # noqa: BLE001  no OpenCV here
            self.skipTest("needs OpenCV")
        os.makedirs(os.path.join(self.tmp, "picture"), exist_ok=True)
        layout_file = os.path.join(self.tmp, "picture", "home_layout.json")
        with mock.patch.dict(os.environ, {"SENSE_HOME_LAYOUT": layout_file}):
            st, found, _ = self.c.req("POST", "/api/homemap/detect",
                                      {"image": "data:image/jpeg;base64," + base64.b64encode(jpeg).decode()})
            self.assertEqual(st, 200)
            self.assertEqual(len(found["rooms"]), 4)
            names = []
            for r in found["rooms"]:
                cx, cy = r["x"] + r["w"] / 2, r["y"] + r["h"] / 2
                names.append("bathroom" if r["w"] < 200 else "hall" if cx < 500 else "kitchen" if cy < 350 else "bedroom")
            spec = {"width": found["width"], "height": found["height"], "steps_per_px": 0.025,
                    "rooms": [dict(r, name=n) for r, n in zip(found["rooms"], names)], "doors": found["doors"],
                    "gate": next(i for i, d in enumerate(found["doors"]) if d["b"] is None), "version": found["version"]}
            st, d, _ = self.c.req("POST", "/api/homemap/from_image", {"spec": spec})
            self.assertEqual(st, 200)
            self.assertTrue(d["plan_from_picture"])
            self.assertEqual({r["name"] for r in d["rooms"]}, {"hall", "kitchen", "bedroom", "bathroom"})
            self.assertTrue(d["has_background"])
            r = self.c.req("POST", "/api/homemap/route", {"from": "main gate", "to": "bathroom"})[1]
            self.assertIn("through the bathroom door", " ".join(r["lines"]))
            self.assertEqual(self.c.req("POST", "/api/homemap/from_image", {"spec": dict(spec, gate=99)})[0], 400)
            st, d, _ = self.c.req("POST", "/api/homemap/plan_restore", {"id": d["plans"][0]["id"]})
            self.assertEqual(st, 200)
            self.assertFalse(d["plan_from_picture"])
            self.assertIn("my room", {r["name"] for r in d["rooms"]})
            self.assertEqual(self.c.req("POST", "/api/homemap/plan_restore", {"id": "nope"})[0], 404)
        anon = self.client()
        self.assertEqual(anon.req("POST", "/api/homemap/detect", {"image": ""})[0], 401)

    def test_voice_language_setting(self):
        self.assertEqual(self.c.req("GET", "/api/settings")[1]["voice_language"], "english")
        st, d, _ = self.c.req("POST", "/api/settings/language", {"language": "Hindi"})
        self.assertEqual((st, d["voice_language"]), (200, "hindi"))
        self.assertEqual(self.c.req("GET", "/api/settings")[1]["voice_language"], "hindi")
        self.assertEqual(self.c.req("POST", "/api/settings/language", {"language": "french"})[0], 400)
        self.assertEqual(self.c.req("POST", "/api/settings/language", {"language": "english"})[1]["voice_language"],
                         "english")
        st, d, _ = self.c.req("POST", "/api/review/name", {"type": "object", "name": "my mug", "category": "cup"})
        self.assertEqual(st, 200)
        st, d, _ = self.c.req("POST", "/api/review/name", {"type": "person", "name": "Papa"})
        self.assertEqual(st, 409)                         # people are named through Unknown People now

    def test_unknown_person_to_registered_through_the_api(self):
        conn = sqlite3.connect(self.db)
        rng = np.random.default_rng(3)
        base = rng.normal(size=128).astype(np.float32)
        tr = UnknownPersonTracker(conn, "s", private_base=self.private)
        frame = np.full((480, 640, 3), 90, np.uint8)
        for i in range(6):
            tr.observe(1, UNKNOWN, base + rng.normal(scale=0.1, size=128).astype(np.float32), 40, frame,
                       (200, 60, 360, 460), 1000 + i, room="Hall")
        uid = conn.execute("SELECT id FROM unknown_people ORDER BY id DESC").fetchone()[0]
        conn.close()
        st, d, _ = self.c.req("GET", "/api/people")
        u = next(x for x in d["unknown"] if x["id"] == uid)
        self.assertNotIn("photo_file", u)                  # file names never reach the browser
        st, img, r = self.c.req("GET", f"/api/unknown/{uid}/photo", raw=True)
        self.assertEqual((st, r.getheader("Content-Type")), (200, "image/jpeg"))
        self.assertIn("no-store", r.getheader("Cache-Control"))
        st, p, _ = self.c.req("POST", f"/api/unknown/{uid}/preview", {"name": "asha", "relationship": "Neighbour"})
        self.assertEqual((st, p["name"]), (200, "Asha"))
        st, e, _ = self.c.req("POST", f"/api/unknown/{uid}/identify", {"name": "Asha", "relationship": "Neighbour"})
        self.assertEqual(st, 409)                          # confirmation required
        st, r2, _ = self.c.req("POST", f"/api/unknown/{uid}/identify",
                               {"name": "Asha", "relationship": "Neighbour", "confirm": True})
        self.assertEqual((st, r2["name"]), (200, "Asha"))
        reg = {x["name"]: x for x in self.c.req("GET", "/api/people")[1]["registered"]}
        self.assertEqual(reg["Asha"]["relationship"], "Neighbour")
        conn = sqlite3.connect(self.db)
        self.assertEqual(conn.execute("SELECT COUNT(*) FROM face_profiles WHERE name='Asha'").fetchone()[0], 5)
        self.assertIsNotNone(gstore.get_setting(conn, gstore.PROFILES_VERSION_KEY))
        conn.close()
        self.assertEqual(self.c.req("POST", "/api/people/delete", {"name": "Asha"})[0], 409)   # needs confirm
        self.assertEqual(self.c.req("POST", "/api/people/delete", {"name": "Asha", "confirm": True})[0], 200)

    def test_sos_from_dashboard(self):
        type(self).spawned.clear()
        st, d, _ = self.c.req("POST", "/api/sos/trigger", {"detail": "test"})
        self.assertEqual(st, 200)
        self.assertTrue(d["sos_active"])
        self.assertFalse(d["guardian_contact_ready"])      # nothing configured in this test
        st, a, _ = self.c.req("GET", "/api/sos/alerts")
        self.assertEqual(a["alerts"][0]["delivery_status"], "NOT_CONFIGURED")
        st, cfg, _ = self.c.req("POST", "/api/sos/config", {"telegram_bot_token": "1:SECRET", "telegram_chat_id": "42"})
        self.assertEqual(st, 200)
        self.assertNotIn("SECRET", json.dumps(cfg))
        self.assertEqual(self.c.req("POST", "/api/sos/config", {"telegram_chat_id": "abc"})[0], 400)
        aid = a["alerts"][0]["id"]
        self.assertEqual(self.c.req("POST", "/api/sos/retry", {"alert_id": aid})[0], 200)
        self.assertEqual(type(self).spawned, [aid])
        self.assertEqual(self.c.req("POST", "/api/sos/dismiss", {})[1]["sos_active"], False)
        self.c.req("POST", "/api/sos/config", {"telegram_bot_token": "", "telegram_chat_id": ""})

    def test_delete_sos_snapshot(self):
        from guardian import paths
        from sos import store as sos_store
        conn = sqlite3.connect(self.db)
        sos_store.migrate(conn)
        a, _ = sos_store.create(conn, "voice", "help", now=1.0)
        folder = paths.subdir(paths.SOS_SNAPSHOTS, self.private)
        os.makedirs(folder, exist_ok=True)
        photo = os.path.join(folder, "snap_test.jpg")
        with open(photo, "wb") as f:
            f.write(b"jpg")
        sos_store.set_snapshot(conn, a["id"], "snap_test.jpg")
        sos_store.finish_delivery(conn, a["id"], sos_store.SENDING, {}, now=1.0)
        url = f"/api/sos/alerts/{a['id']}/snapshot"
        self.assertEqual(self.c.req("POST", url + "/delete", {})[0], 409)       # still being sent
        sos_store.finish_delivery(conn, a["id"], sos_store.SENT, {}, now=2.0)
        self.assertEqual(self.c.req("GET", url, raw=True)[0], 200)
        self.assertEqual(self.c.req("POST", url + "/delete", {})[0], 200)
        self.assertFalse(os.path.exists(photo))
        self.assertEqual(self.c.req("GET", url, raw=True)[0], 404)
        self.assertEqual(self.c.req("POST", url + "/delete", {})[0], 404)
        alerts = self.c.req("GET", "/api/sos/alerts")[1]["alerts"]
        row = [x for x in alerts if x["id"] == a["id"]][0]
        self.assertFalse(row["has_snapshot"])                                   # alert itself kept
        self.assertEqual(self.client().req("POST", url + "/delete", {})[0], 401)
        sos_store.dismiss(conn, None, now=3.0)
        conn.close()

    def test_body_limits(self):
        st, d, _ = self.c.req("POST", "/api/settings/speed", {"mode": "fast"}, headers={"Content-Type": "text/plain"})
        self.assertEqual(st, 415)
        big = {"x": "a" * 70000}
        self.assertEqual(self.c.req("POST", "/api/settings/speed", big)[0], 413)


class StaticAndCSPComplianceTests(PortalBase):
    """Prove no inline style, <style>, inline <script>, or remote assets exist."""

    PORTAL_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

    def test_no_inline_styles_scripts_or_remote_urls(self):
        import re

        index_path = os.path.join(self.PORTAL_DIR, "templates", "index.html")
        with open(index_path, encoding="utf-8") as f:
            html = f.read()

        self.assertNotRegex(html, re.compile(r"<\s*style\b", re.I))
        self.assertNotRegex(html, re.compile(r"\bstyle\s*=", re.I))
        self.assertNotRegex(html, re.compile(r"\bon[a-z]+\s*=", re.I))
        for m in re.finditer(r"<\s*script\b([^>]*)>", html, re.I):
            self.assertRegex(m.group(1), re.compile(r"\bsrc\s*=", re.I), "inline <script> forbidden")
        self.assertNotRegex(html, re.compile(r"https?://", re.I))
        self.assertIn('/static/css/app.css', html)

        static_dir = os.path.join(self.PORTAL_DIR, "static")
        for dirpath, dirs, files in os.walk(static_dir):
            dirs[:] = [d for d in dirs if d != "vendor"]      # three.js: links in its licence comments
            for name in files:
                if not name.endswith((".js", ".css")):
                    continue
                fpath = os.path.join(dirpath, name)
                with open(fpath, encoding="utf-8") as f:
                    text = f.read()
                self.assertNotRegex(text, re.compile(r"<\s*style\b", re.I), fpath)
                self.assertNotRegex(text, re.compile(r"\bstyle\s*=\s*['\"]", re.I), fpath)
                self.assertNotRegex(text, re.compile(r"setAttribute\s*\(\s*['\"]style['\"]", re.I), fpath)
                self.assertNotRegex(text, re.compile(r"\.style\.cssText\b", re.I), fpath)
                self.assertNotRegex(text, re.compile(r"<\s*script\b", re.I), fpath)
                self.assertNotRegex(
                    text,
                    re.compile(r"https?://(?!www\.w3\.org/2000/svg\b|localhost\b)", re.I),
                    fpath,
                )

    def test_intro_art_and_fonts_exist_and_are_served(self):
        c = self.client()
        static_dir = os.path.join(self.PORTAL_DIR, "static")
        urls = ["/static/css/app.css", "/static/css/intro.css", "/static/js/app.js", "/static/js/intro/intro.js"]
        for sub in (("intro", "art"), ("vendor", "fonts")):
            folder = os.path.join(static_dir, *sub)
            urls += ["/static/" + "/".join(sub) + "/" + n for n in sorted(os.listdir(folder))
                     if n.endswith((".webp", ".woff2"))]
        self.assertGreater(len(urls), 8)
        for url in urls:
            st, body, hdrs = c.req("GET", url, raw=True)
            self.assertEqual(st, 200, url)
            self.assertTrue(len(body) > 0, url)
            self.assertIn("default-src 'self'", hdrs.getheader("Content-Security-Policy", ""))

    def test_intro_art_within_budget(self):
        art = os.path.join(self.PORTAL_DIR, "static", "intro", "art")
        total = sum(os.path.getsize(os.path.join(art, n)) for n in os.listdir(art))
        self.assertLessEqual(total, int(2.5 * 1024 * 1024))


if __name__ == "__main__":
    unittest.main()
