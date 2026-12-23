"""The user's phone page for UPI payments, through the real HTTP server.

    python -m pytest portal/tests/test_upi_phone.py
"""
import http.client
import io
import json
import sqlite3
import sys
import time
import unittest

from portal.tests.test_portal import PortalBase
from upi import link, store


class PhonePageTests(PortalBase):
    def guardian(self):
        c = self.client()
        self.assertEqual(c.login()[0], 200)
        return c

    def new_link(self):
        st, data, _ = self.guardian().req("POST", "/api/upi/phone/new", {})
        self.assertEqual(st, 200, data)
        self.assertTrue(data["linked"])
        if data["qr"] is not None:
            import base64
            import cv2
            import numpy as np
            png = base64.b64decode(data["qr"].split(",", 1)[1])
            img = cv2.imdecode(np.frombuffer(png, np.uint8), cv2.IMREAD_GRAYSCALE)
            self.assertEqual(cv2.QRCodeDetector().detectAndDecode(img)[0], data["links"][0])
        url = data["links"][0]
        return url[url.index("/pay/"):]

    def raw(self, method, path, body=b"", ctype=None, headers=None):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        hdr = dict(headers or {})
        if ctype:
            hdr["Content-Type"] = ctype
        c.request(method, path, body=body or None, headers=hdr)
        r = c.getresponse()
        data = r.read()
        c.close()
        try:
            return r.status, json.loads(data)
        except ValueError:
            return r.status, data

    def put_payment(self, uri="upi://pay?pa=sharma@okaxis&pn=Sharma%20Stores&am=250"):
        conn = sqlite3.connect(self.db)
        store.migrate(conn)
        p = link.parse_payload(uri)
        hid = store.add_handoff(conn, p, link.to_upi_uri(p), time.time())
        conn.close()
        return hid

    def setUp(self):
        self.httpd.RequestHandlerClass.limiter.fails.clear()   # the lockout test must not lock the others out

    def test_guardian_routes_need_sign_in(self):
        c = self.client()
        self.assertEqual(c.req("GET", "/api/upi/phone")[0], 401)
        self.assertEqual(c.req("POST", "/api/upi/phone/new", {})[0], 401)
        self.assertEqual(c.req("POST", "/api/upi/phone/remove", {})[0], 401)

    def test_page_needs_the_right_secret(self):
        base = self.new_link()
        st, body = self.raw("GET", base)
        self.assertEqual(st, 200)
        self.assertIn(b"SENSE Pay", body)
        self.assertEqual(self.raw("GET", "/pay/" + "x" * 32)[0], 404)
        self.assertEqual(self.raw("GET", "/pay/" + "x" * 32 + "/pending")[0], 404)
        self.assertEqual(self.raw("GET", "/pay/short")[0], 404)
        self.assertEqual(self.raw("GET", base + "/../../api/settings")[0] in (401, 404), True)

    def test_new_link_replaces_old(self):
        old = self.new_link()
        new = self.new_link()
        self.assertEqual(self.raw("GET", old + "/pending")[0], 404)
        self.assertEqual(self.raw("GET", new + "/pending")[0], 200)

    def test_pending_opened_and_status(self):
        base = self.new_link()
        st, d = self.raw("GET", base + "/pending")
        self.assertEqual((st, d["payment"]), (200, None))
        hid = self.put_payment()
        st, d = self.raw("GET", base + "/pending")
        p = d["payment"]
        self.assertEqual((p["id"], p["name"], p["vpa"], p["amount"], p["amount_words"]),
                         (hid, "Sharma Stores", "sharma@okaxis", "250.00", "250 rupees"))
        self.assertTrue(p["uri"].startswith("upi://pay?pa=sharma%40okaxis"))
        self.assertEqual([a["name"] for a in p["apps"]], ["Google Pay", "PhonePe", "Paytm"])
        g = self.guardian().req("GET", "/api/upi/phone")[1]
        self.assertTrue(g["online"])
        st, d = self.raw("POST", base + "/opened", json.dumps({"id": hid}).encode(), "application/json")
        self.assertEqual((st, d["ok"]), (200, True))
        p = self.raw("GET", base + "/pending")[1]["payment"]      # still shown, in case the app didn't open
        self.assertEqual((p["id"], p["opened"]), (hid, True))
        # cancel
        self.put_payment()
        self.assertEqual(self.raw("POST", base + "/cancel", b"{}", "application/json")[0], 200)
        self.assertIsNone(self.raw("GET", base + "/pending")[1]["payment"])

    def test_pending_shows_guard_warning(self):
        base = self.new_link()
        conn = sqlite3.connect(self.db)
        p = link.parse_payload("upi://pay?pa=x99@ybl&pn=KYC%20Update&am=10")
        store.add_handoff(conn, p, link.to_upi_uri(p), time.time(), "Possible scam. The code says kyc.")
        conn.close()
        self.assertEqual(self.raw("GET", base + "/pending")[1]["payment"]["warning"], "Possible scam. The code says kyc.")
        self.assertEqual(self.put_payment() > 0, True)
        self.assertEqual(self.raw("GET", base + "/pending")[1]["payment"]["warning"], "")

    def test_trusted_payees(self):
        self.assertEqual(self.client().req("GET", "/api/upi/trusted")[0], 401)
        self.assertEqual(self.client().req("POST", "/api/upi/trusted", {"label": "X", "vpa": "x1@ybl"})[0], 401)
        g = self.guardian()
        st, d, _ = g.req("GET", "/api/upi/trusted")
        self.assertEqual((st, d["trusted"]), (200, []))
        st, d, _ = g.req("POST", "/api/upi/trusted", {"label": "Mom", "vpa": "Sunita.S@okaxis", "payee_name": "Sunita Saxena"})
        self.assertEqual(st, 200, d)
        st, d, _ = g.req("POST", "/api/upi/trusted", {"label": "Milkman", "phone": "+91 91234 56780"})
        self.assertEqual(st, 200, d)
        rows = {r["label"]: r for r in d["trusted"]}
        self.assertEqual(rows["Mom"]["vpa"], "sunita.s@okaxis")
        self.assertEqual(rows["Milkman"]["phone"], "•••••6780")          # the number is never sent back whole
        for bad in ({"label": "", "vpa": "a1@ybl"}, {"label": "X"}, {"label": "X", "vpa": "<script>"}):
            st, d, _ = g.req("POST", "/api/upi/trusted", bad)
            self.assertEqual(st, 400, bad)
        st, d, _ = g.req("POST", "/api/upi/trusted/remove", {"id": rows["Mom"]["id"]})
        self.assertEqual([r["label"] for r in d["trusted"]], ["Milkman"])

    def test_cross_site_post_blocked(self):
        base = self.new_link()
        st, _ = self.raw("POST", base + "/cancel", b"{}", "application/json",
                         headers={"Origin": "http://evil.example"})
        self.assertEqual(st, 403)

    def test_payment_messages_json_text_and_form(self):
        base = self.new_link()
        st, d = self.raw("POST", base + "/message", json.dumps({"text": "₹250 paid to Sharma Stores"}).encode(),
                         "application/json")
        self.assertEqual((st, d["understood"], d["kind"], d["amount"]), (200, True, "paid", "250.00"))
        st, d = self.raw("POST", base + "/message", "Rs.500.00 credited to A/c XX1234 by VPA ram@ybl".encode(),
                         "text/plain; charset=utf-8")
        self.assertEqual((st, d["kind"]), (200, "received"))
        st, d = self.raw("POST", base + "/message", b"msg=Payment+of+Rs+20+failed&from=BANK",
                         "application/x-www-form-urlencoded")
        self.assertEqual((st, d["kind"]), (200, "failed"))
        st, d = self.raw("POST", base + "/message", json.dumps({"text": "Your OTP is 1234 for Rs 5"}).encode(),
                         "application/json")
        self.assertEqual((st, d["understood"]), (200, False))
        self.assertEqual(self.raw("POST", base + "/message", b"{}", "application/json")[0], 400)
        self.assertEqual(self.raw("POST", base + "/message", b"x" * 70000, "text/plain")[0], 413)
        self.assertEqual(self.raw("POST", base + "/message", b"<x/>", "application/xml")[0], 415)
        conn = sqlite3.connect(self.db)
        rows = conn.execute("SELECT kind, amount, party FROM upi_confirmations ORDER BY id").fetchall()
        cols = [r[1] for r in conn.execute("PRAGMA table_info(upi_confirmations)")]
        conn.close()
        self.assertIn(("paid", "250.00", "Sharma Stores"), rows)
        self.assertNotIn("text", cols)            # the SMS itself is never stored

    def test_unlink(self):
        base = self.new_link()
        self.put_payment()
        st, d, _ = self.guardian().req("POST", "/api/upi/phone/remove", {})
        self.assertFalse(d["linked"])
        self.assertEqual(self.raw("GET", base + "/pending")[0], 404)

    def test_secret_not_in_logs(self):
        base = self.new_link()
        err, sys.stderr = sys.stderr, io.StringIO()
        try:
            self.raw("GET", base + "/pending")
            time.sleep(0.2)
            log = sys.stderr.getvalue()
        finally:
            sys.stderr = err
        self.assertNotIn(base.split("/")[2], log)
        self.assertIn("/pay/<secret>", log)

    def test_wrong_secrets_lock_out(self):
        for _ in range(12):
            st, _ = self.raw("GET", "/pay/" + "y" * 30 + "/pending")
        self.assertEqual(st, 429)


if __name__ == "__main__":
    unittest.main()
