"""SOS alerts: de-duplication, delivery through a fake Telegram / Twilio server,
failure handling, the separate sending process, and privacy of secrets.

    python -m unittest discover -s sos/tests -t .
"""

import http.server
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import unittest

import numpy as np

from sos import config, dispatch, message, providers, store, trigger

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
TOKEN = "123456:SECRET-TOKEN-abcdef"


class FakeAPI:
    """A local stand-in for api.telegram.org and api.twilio.com."""

    def __init__(self, fail_times=0, status=200):
        self.calls, self.fail_times, self.status = [], fail_times, status
        api = self

        class H(http.server.BaseHTTPRequestHandler):
            def do_POST(self):
                body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
                api.calls.append({"path": self.path, "body": body, "ctype": self.headers.get("Content-Type"),
                                  "auth": self.headers.get("Authorization")})
                if api.fail_times > 0:
                    api.fail_times -= 1
                    code, out = 500, {"ok": False, "description": "Internal error with " + TOKEN}
                elif api.status != 200:
                    code, out = api.status, {"ok": False, "description": "Bad Request: chat not found"}
                else:
                    code, out = 200, {"ok": True, "sid": "SM1"}
                data = json.dumps(out).encode()
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def log_message(self, *a):
                pass

        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.db = os.path.join(self.tmp, "home.db")
        self.conn = sqlite3.connect(self.db)
        self.addCleanup(self.conn.close)
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.private = os.path.join(self.tmp, "private")
        self.spawned = []

    def spawn(self, db, alert_id, base=None):
        self.spawned.append(alert_id)

    def configure(self, **kw):
        config.save(kw, self.private)

    def frame(self):
        return np.full((480, 640, 3), 120, np.uint8)


class TriggerTests(Base):
    def test_not_configured_is_honest(self):
        r = trigger.trigger(self.conn, self.db, "voice", "help", room="Kitchen", frame=self.frame(),
                            private_base=self.private, spawn=self.spawn)
        self.assertTrue(r["new"])
        self.assertFalse(r["sending"])
        self.assertEqual(self.spawned, [])
        self.assertEqual(r["alert"]["delivery_status"], store.NOT_CONFIGURED)
        self.assertIn("no guardian contact is set up", trigger.spoken_reply(r))
        self.assertNotIn("Alerting your family", trigger.spoken_reply(r))
        # legacy dashboard keys still written
        self.assertEqual(self.conn.execute("SELECT value FROM settings WHERE key='sos_active'").fetchone()[0], "1")

    @unittest.skipIf(os.name == "nt", "POSIX file mode bits do not apply on Windows")
    def test_snapshot_saved_privately_once(self):
        self.configure(telegram_bot_token=TOKEN, telegram_chat_id="42")
        r = trigger.trigger(self.conn, self.db, "voice", "help", frame=self.frame(), private_base=self.private,
                            spawn=self.spawn)
        snap = os.path.join(self.private, "sos_snapshots", r["alert"]["snapshot_file"])
        self.assertTrue(os.path.isfile(snap))
        self.assertEqual(os.stat(snap).st_mode & 0o777, 0o600)
        self.assertEqual(self.spawned, [r["alert"]["id"]])
        self.assertIn("Sending an alert to your guardian", trigger.spoken_reply(r))

    def test_repeated_help_within_two_minutes_is_one_alert(self):
        self.configure(telegram_bot_token=TOKEN, telegram_chat_id="42")
        r1 = trigger.trigger(self.conn, self.db, "voice", "help", frame=self.frame(), private_base=self.private,
                             spawn=self.spawn, now=1000.0)
        self.conn.execute("UPDATE sos_alerts SET delivery_status='SENT'")
        self.conn.commit()
        r2 = trigger.trigger(self.conn, self.db, "voice", "help me", frame=self.frame(), private_base=self.private,
                             spawn=self.spawn, now=1060.0)
        self.assertFalse(r2["new"])
        self.assertEqual(r1["alert"]["id"], r2["alert"]["id"])
        self.assertEqual(self.spawned, [r1["alert"]["id"]])          # not sent twice
        self.assertIn("already active", trigger.spoken_reply(r2))
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM sos_alerts").fetchone()[0], 1)
        self.assertEqual(len(os.listdir(os.path.join(self.private, "sos_snapshots"))), 1)
        r3 = trigger.trigger(self.conn, self.db, "voice", "help", private_base=self.private,
                             spawn=self.spawn, now=1300.0)               # later: a new emergency
        self.assertTrue(r3["new"])

    def test_failed_delivery_is_retried_on_repeat(self):
        self.configure(telegram_bot_token=TOKEN, telegram_chat_id="42")
        r1 = trigger.trigger(self.conn, self.db, "voice", "help", private_base=self.private, spawn=self.spawn,
                             now=1000.0)
        store.finish_delivery(self.conn, r1["alert"]["id"], store.FAILED, {})
        trigger.trigger(self.conn, self.db, "voice", "help", private_base=self.private, spawn=self.spawn, now=1010.0)
        self.assertEqual(self.spawned, [r1["alert"]["id"], r1["alert"]["id"]])

    def test_dismiss_clears_legacy_flag(self):
        r = trigger.trigger(self.conn, self.db, "dashboard", "button", private_base=self.private, spawn=self.spawn)
        store.dismiss(self.conn, r["alert"]["id"])
        self.assertEqual(self.conn.execute("SELECT value FROM settings WHERE key='sos_active'").fetchone()[0], "0")
        self.assertEqual(store.history(self.conn)[0]["status"], store.DISMISSED)


class DeliveryTests(Base):
    def setUp(self):
        super().setUp()
        self.api = FakeAPI()
        self.addCleanup(self.api.close)

    def make_alert(self, frame=True):
        r = trigger.trigger(self.conn, self.db, "voice", "help me", room="Living Room",
                            frame=self.frame() if frame else None, private_base=self.private, spawn=self.spawn)
        return r["alert"]["id"]

    def test_telegram_with_snapshot(self):
        self.configure(telegram_bot_token=TOKEN, telegram_chat_id="42")
        aid = self.make_alert()
        status = dispatch.deliver(self.conn, aid, self.private, api_bases={"telegram": self.api.url},
                                  sleep=lambda s: None)
        self.assertEqual(status, store.SENT)
        call = self.api.calls[0]
        self.assertEqual(call["path"], f"/bot{TOKEN}/sendPhoto")
        self.assertIn(b"SENSE EMERGENCY ALERT", call["body"])
        self.assertIn(b"Room: Living Room", call["body"])
        self.assertIn(b"\xff\xd8", call["body"])                       # a JPEG is attached
        row = store.get(self.conn, aid)
        self.assertEqual(row["delivery_status"], store.SENT)
        self.assertIsNotNone(row["delivered_at"])
        info = json.loads(self.conn.execute("SELECT value FROM settings WHERE key='sos_delivery'").fetchone()[0])
        self.assertEqual((info["alert_id"], info["status"], info["source"]), (aid, "SENT", "voice"))
        self.assertEqual(trigger.delivery_reply(status), "Your guardian has been alerted.")

    def test_retries_then_succeeds(self):
        self.api.fail_times = 2
        self.configure(telegram_bot_token=TOKEN, telegram_chat_id="42")
        aid = self.make_alert(frame=False)
        waits = []
        status = dispatch.deliver(self.conn, aid, self.private, api_bases={"telegram": self.api.url},
                                  sleep=waits.append)
        self.assertEqual(status, store.SENT)
        self.assertEqual(len(self.api.calls), 3)
        self.assertEqual(waits, [3.0, 8.0])

    def test_failure_is_recorded_without_the_token(self):
        self.api.status = 400
        self.configure(telegram_bot_token=TOKEN, telegram_chat_id="42")
        aid = self.make_alert(frame=False)
        status = dispatch.deliver(self.conn, aid, self.private, api_bases={"telegram": self.api.url},
                                  sleep=lambda s: None)
        self.assertEqual(status, store.FAILED)
        detail = self.conn.execute("SELECT delivery_detail FROM sos_alerts WHERE id=?", (aid,)).fetchone()[0]
        self.assertIn("chat not found", detail)
        self.assertNotIn("SECRET-TOKEN", detail)
        self.assertIn("could not send", trigger.delivery_reply(status))

    def test_token_redacted_from_server_errors(self):
        self.api.fail_times = 5
        p = providers.TelegramProvider(TOKEN, "42", api_base=self.api.url)
        ok, msg = p.send("x")
        self.assertFalse(ok)
        self.assertNotIn("SECRET-TOKEN", msg)

    def test_no_connection(self):
        self.configure(telegram_bot_token=TOKEN, telegram_chat_id="42")
        aid = self.make_alert(frame=False)
        status = dispatch.deliver(self.conn, aid, self.private, api_bases={"telegram": "http://127.0.0.1:9"},
                                  sleep=lambda s: None)
        self.assertEqual(status, store.FAILED)
        self.assertIn("no connection", self.conn.execute("SELECT delivery_detail FROM sos_alerts").fetchone()[0])

    def test_sent_alert_is_never_sent_again(self):
        self.configure(telegram_bot_token=TOKEN, telegram_chat_id="42")
        aid = self.make_alert(frame=False)
        dispatch.deliver(self.conn, aid, self.private, api_bases={"telegram": self.api.url}, sleep=lambda s: None)
        again = dispatch.deliver(self.conn, aid, self.private, api_bases={"telegram": self.api.url},
                                 sleep=lambda s: None)
        self.assertIsNone(again)
        self.assertEqual(len(self.api.calls), 1)

    def test_sms_through_twilio(self):
        self.configure(twilio_account_sid="AC1", twilio_auth_token="tok", twilio_from="+10000000000",
                       twilio_to="+919999999999")
        aid = self.make_alert()
        status = dispatch.deliver(self.conn, aid, self.private, api_bases={"sms": self.api.url},
                                  sleep=lambda s: None)
        self.assertEqual(status, store.SENT)
        call = self.api.calls[0]
        self.assertEqual(call["path"], "/2010-04-01/Accounts/AC1/Messages.json")
        self.assertTrue(call["auth"].startswith("Basic "))
        self.assertIn(b"SENSE+EMERGENCY+ALERT", call["body"])

    def test_separate_process_end_to_end(self):
        """The real `python -m sos.dispatch` process, as the main loop starts it."""
        self.configure(telegram_bot_token=TOKEN, telegram_chat_id="42")
        aid = self.make_alert()
        self.conn.commit()
        env = dict(os.environ, SENSE_TELEGRAM_API_BASE=self.api.url)
        r = subprocess.run([sys.executable, "-m", "sos.dispatch", "--db", self.db, "--alert", str(aid),
                            "--private-dir", self.private], cwd=ROOT, env=env, capture_output=True, text=True,
                           timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertNotIn("SECRET", r.stdout + r.stderr)
        self.assertEqual(store.get(self.conn, aid)["delivery_status"], store.SENT)


class ConfigTests(Base):
    def test_env_wins_and_secrets_are_masked(self):
        self.configure(telegram_bot_token=TOKEN, telegram_chat_id="123456789")
        cfg = config.load(self.private, env={"SENSE_TELEGRAM_CHAT_ID": "987654321"})
        self.assertEqual(cfg["telegram_chat_id"], "987654321")
        m = config.masked(cfg)
        self.assertTrue(m["telegram"]["ready"])
        self.assertNotIn(TOKEN, json.dumps(m))
        self.assertEqual(m["telegram"]["chat_id"], "…4321")

    @unittest.skipIf(os.name == "nt", "POSIX file mode bits do not apply on Windows")
    def test_config_file_is_private(self):
        self.configure(telegram_bot_token=TOKEN)
        p = os.path.join(self.private, "sos_config.json")
        self.assertEqual(os.stat(p).st_mode & 0o777, 0o600)

    def test_message_text(self):
        t = message.build_text({"created_at": time.time(), "room": "Living Room", "source": "voice",
                                "detail": "Voice SOS: 'help me'"})
        for part in ("SENSE EMERGENCY ALERT", "An SOS has been triggered", "Room: Living Room", "Time: ",
                     "Emergency assistance required", "Please check on them immediately"):
            self.assertIn(part, t)


if __name__ == "__main__":
    unittest.main()
