"""The voice flow: "scan the QR code" -> read it -> hand it to the phone -> payment message."""
import sqlite3
import unittest

import numpy as np

import answers
from upi import confirm, store
from upi.helper import FIRST_HINT_S, SCAN_TIMEOUT_S, UPIHelper
from upi.scanner import QRScanner, Sighting
from upi.tests.test_scanner import qr_image, scene

URI = "upi://pay?pa=sharma@okaxis&pn=Sharma%20Stores&am=250&cu=INR"


class FakeScanner:
    def __init__(self):
        self.next = Sighting()
        self.calls = 0

    def look(self, frame):
        self.calls += 1
        return self.next


class Clock:
    def __init__(self, t=1_000_000.0):
        self.t = t

    def __call__(self):
        return self.t


class Base(unittest.TestCase):
    def setUp(self):
        self.conn = sqlite3.connect(":memory:")
        self.clock = Clock()
        self.scan = FakeScanner()
        self.h = UPIHelper(self.conn, scanner=self.scan, clock=self.clock)
        self.frame = np.zeros((10, 10, 3), np.uint8)

    def step(self, dt=0.3, can_speak=True):
        self.clock.t += dt
        self.h.feed(self.frame, self.clock.t)
        return self.h.poll(self.clock.t, can_speak)

    def run_until_message(self, limit=200, **kw):
        for _ in range(limit):
            m = self.step(**kw)
            if m:
                return m
        return None


class CommandTests(Base):
    def test_scan_phrases(self):
        for t in ("scan the QR code", "Scan the Q.R. code", "read this QR", "can you scan the cure code",
                  "who am I paying?", "I want to pay", "QR code padho", "qr scan karo", "payment karna hai",
                  "check the payment code", "Sense, scan the upi code", "क्यूआर कोड स्कैन करो"):
            self.assertEqual(self.h.match_command(t), "SCAN", t)

    def test_not_payment_phrases(self):
        for t in ("read this", "what do you see", "where is my phone", "help", "remind me to pay rent at 9 pm",
                  "is it done", "stop", "cancel", "repeat", "spell it", "find my wallet", "keep reading",
                  "what is this", "who is here", "next"):
            self.assertIsNone(self.h.match_command(t), t)

    def test_sos_is_never_taken(self):
        # SENSE checks is_sos_command() before UPI; make sure none of our phrases is an SOS.
        for t in ("scan the qr code", "who am i paying", "i want to pay", "send it to my phone",
                  "did my payment go through", "spell it", "cancel the payment"):
            self.assertFalse(answers.is_sos_command(t), t)

    def test_follow_ups_need_a_scan(self):
        self.assertIsNone(self.h.match_command("spell it"))
        self.assertIsNone(self.h.match_command("repeat the upi id"))
        self.assertEqual(self.h.handle("send it to my phone", self.clock.t),
                         "Scan the shop's QR code first. Say: scan the QR code.")
        self.assertIn("haven't had a payment message", self.h.handle("did my payment go through", self.clock.t))


class PayAmountTests(Base):
    """Field test 21 Dec: "Pay 100 rupees" (heard as "rubles") went to the LLM, not the scanner."""

    def test_pay_with_amount_starts_a_scan(self):
        from upi.helper import wanted_amount
        for t, want in (("Pay 100 rubles.", "100.00"), ("pay 100 rupees", "100.00"), ("Pay Rs. 250", "250.00"),
                        ("pay ₹500", "500.00"), ("pay two hundred and fifty rupees", "250.00"),
                        ("pay hundred", "100.00"), ("100 rupaye bhejo", "100.00"),
                        ("paanch sau rupaye de do", "500.00"), ("pay the shop 1,200 rupees", "1200.00"),
                        ("I want to pay 50 rupees", "50.00"), ("100 रुपये भेजो", "100.00"), ("pay 100", "100.00")):
            self.assertEqual(self.h.match_command(t), "SCAN", t)
            self.assertEqual(wanted_amount(t), want, t)
        self.assertEqual(self.h.match_command("pay"), "SCAN")
        for t in ("pay attention", "pay my respects", "pay the electricity bill", "give me 10 rupees",
                  "is this a 100 rupee note", "how much is this note"):
            self.assertIsNone(self.h.match_command(t), t)

    def test_amount_filled_in_when_the_code_has_none(self):
        store.new_phone_token(self.conn)
        r = self.h.handle("Pay 100 rubles.", self.clock.t)
        self.assertTrue(r.startswith("Okay, 100 rupees. Hold the QR code"), r)
        self.scan.next = Sighting(text="upi://pay?pa=sharma@okaxis&pn=Sharma%20Stores&cu=INR", found=True)
        m = self.run_until_message()
        self.assertIn("I've filled in 100 rupees for you.", m.text)
        h = store.ready_handoff(self.conn, self.clock.t)
        self.assertEqual(h["amount"], "100.00")
        self.assertIn("am=100.00", h["uri"])

    def test_amount_matches_the_code(self):
        self.h.handle("pay 250 rupees", self.clock.t)
        self.scan.next = Sighting(text=URI, found=True)
        self.assertIn("That matches the 250 rupees you said.", self.run_until_message().text)

    def test_amount_differs_from_the_code(self):
        self.h.handle("pay 100 rupees", self.clock.t)
        self.scan.next = Sighting(text=URI, found=True)
        t = self.run_until_message().text
        self.assertIn("Careful: you said 100 rupees, but this code asks for 250 rupees.", t)

    def test_signed_code_is_not_changed(self):
        store.new_phone_token(self.conn)
        self.h.handle("pay 100 rupees", self.clock.t)
        self.scan.next = Sighting(text="upi://pay?pa=shop@okaxis&pn=Shop&cu=INR&sign=abc123&orgid=000000",
                                  found=True)
        self.assertIn("Type 100 rupees in your UPI app.", self.run_until_message().text)
        self.assertNotIn("am=", store.ready_handoff(self.conn, self.clock.t)["uri"])

    def test_plain_scan_says_nothing_about_an_amount(self):
        self.h.handle("pay 100 rupees", self.clock.t)
        self.h.handle("stop scanning", self.clock.t)
        self.h.handle("scan the qr code", self.clock.t)
        self.scan.next = Sighting(text=URI, found=True)
        self.assertNotIn("you said", self.run_until_message().text)


class FlowTests(Base):
    def test_read_without_phone(self):
        r = self.h.handle("scan the qr code", self.clock.t)
        self.assertIn("Hold the QR code", r)
        self.assertTrue(self.h.scanning)
        self.scan.next = Sighting(text=URI, found=True)
        m = self.run_until_message()
        self.assertTrue(m.is_answer)
        self.assertTrue(m.text.startswith("UPI payment code. Pay to Sharma Stores. UPI ID: sharma, at ok axis. "
                                          "Amount: 250 rupees."))
        self.assertIn("open your UPI app and choose pay to UPI ID", m.text)
        self.assertIn("before you enter your PIN", m.text)
        self.assertFalse(self.h.scanning)
        n = self.scan.calls
        self.step(); self.step()
        self.assertEqual(self.scan.calls, n)          # stops looking once read
        self.assertEqual(self.h.handle("spell it", self.clock.t),
                         "The UPI ID is: S, H, A, R, M, A, at, O, K, A, X, I, S.")
        self.assertIn("Pay to Sharma Stores", self.h.handle("repeat the upi id", self.clock.t))
        self.assertIsNone(store.ready_handoff(self.conn, self.clock.t))

    def test_read_with_phone_online(self):
        token = store.new_phone_token(self.conn)
        self.assertTrue(store.phone_token_ok(self.conn, token))
        store.phone_seen(self.conn, self.clock.t)
        self.h.handle("scan the qr code", self.clock.t)
        self.scan.next = Sighting(text=URI, found=True)
        m = self.run_until_message()
        self.assertIn("I've sent it to your phone. On the SENSE page, double-tap Pay", m.text)
        h = store.ready_handoff(self.conn, self.clock.t)
        self.assertEqual((h["vpa"], h["name"], h["amount"]), ("sharma@okaxis", "Sharma Stores", "250.00"))
        self.assertTrue(h["uri"].startswith("upi://pay?pa=sharma%40okaxis"))
        # the phone opens it -> SENSE says so once
        store.mark_opened(self.conn, h["id"], self.clock.t)
        m = self.run_until_message()
        self.assertEqual(m.text, "Your UPI app is opening on your phone. Check the name your UPI app shows "
                                 "before you enter your PIN.")
        self.assertIsNone(self.run_until_message(limit=10))
        # the bank SMS arrives through the phone page
        store.add_confirmation(self.conn, confirm.parse_message("Sent Rs.250.00 From HDFC Bank A/C *1234 To "
                                                                "SHARMA STORES On 20/12/26 Ref 4356"), self.clock.t)
        m = self.run_until_message()
        self.assertEqual(m.text, "250 rupees paid to Sharma Stores. That matches the code you scanned.")
        self.assertIsNone(self.run_until_message(limit=10))           # said once
        self.assertIn("250 rupees paid", self.h.handle("did my payment go through", self.clock.t))

    def test_phone_linked_but_page_closed(self):
        store.new_phone_token(self.conn)
        self.h.handle("scan the qr code", self.clock.t)
        self.scan.next = Sighting(text=URI, found=True)
        self.assertIn("Open the SENSE pay page on your phone in the next 5 minutes", self.run_until_message().text)

    def test_send_again_and_cancel(self):
        store.new_phone_token(self.conn)
        self.h.handle("scan the qr code", self.clock.t)
        self.scan.next = Sighting(text=URI, found=True)
        self.run_until_message()
        first = store.ready_handoff(self.conn, self.clock.t)["id"]
        self.assertIn("sent it to your phone", self.h.handle("send it to my phone", self.clock.t))
        second = store.ready_handoff(self.conn, self.clock.t)["id"]
        self.assertNotEqual(first, second)
        self.assertEqual(store.handoff_state(self.conn, first)[0], "replaced")
        self.assertEqual(self.h.handle("cancel the payment", self.clock.t),
                         "Okay, I've taken the payment off your phone.")
        self.assertIsNone(store.ready_handoff(self.conn, self.clock.t))

    def test_handoff_expires(self):
        store.new_phone_token(self.conn)
        self.h.handle("scan the qr code", self.clock.t)
        self.scan.next = Sighting(text=URI, found=True)
        self.run_until_message()
        self.clock.t += store.HANDOFF_TTL_S + 1
        self.assertIsNone(store.ready_handoff(self.conn, self.clock.t))
        self.assertIn("Scan the shop's QR code first", self.h.handle("send it to my phone", self.clock.t))

    def test_not_a_payment_code(self):
        self.h.handle("scan the qr code", self.clock.t)
        self.scan.next = Sighting(text="https://menu.example.com", found=True)
        m = self.run_until_message()
        self.assertIn("website link", m.text)
        self.assertIsNone(self.h.payment)
        self.scan.next = Sighting(text="upi://collect?pa=x1@ybl&am=900", found=True)
        self.h.handle("scan the qr code", self.clock.t)
        self.assertIn("never gives you money", self.run_until_message().text)

    def test_hints_and_timeout(self):
        self.h.handle("scan the qr code", self.clock.t)
        m = self.run_until_message()                       # nothing in view
        self.assertIn("I don't see a QR code yet", m.text)
        self.scan.next = Sighting(found=True, hint="Bring it closer, slowly.")
        m = self.run_until_message()
        self.assertEqual(m.text, "Bring it closer, slowly.")
        msgs = [self.step() for _ in range(int(SCAN_TIMEOUT_S / 0.3) + 5)]
        said = [x.text for x in msgs if x]
        self.assertTrue(all(t == "Bring it closer, slowly." for t in said[:-1]))
        self.assertIn("couldn't read it", said[-1])
        self.assertLessEqual(len(said), SCAN_TIMEOUT_S / 4 + 2)       # not chatty
        self.assertFalse(self.h.scanning)

    def test_timeout_nothing_seen(self):
        self.h.handle("scan the qr code", self.clock.t)
        said = [m.text for m in (self.step() for _ in range(int(SCAN_TIMEOUT_S / 0.3) + 5)) if m]
        self.assertEqual(len(said), 2)
        self.assertIn("couldn't find a QR code", said[-1])

    def test_waits_while_sense_is_talking(self):
        self.h.handle("scan the qr code", self.clock.t)
        self.scan.next = Sighting(text=URI, found=True)
        for _ in range(5):
            self.assertIsNone(self.step(can_speak=False))
        self.assertIn("Sharma Stores", self.step().text)

    def test_stale_hint_dropped_when_read(self):
        self.h.handle("scan the qr code", self.clock.t)
        self.clock.t += FIRST_HINT_S + 1
        self.h.poll(self.clock.t, can_speak=False)        # a hint is queued, SENSE busy
        self.scan.next = Sighting(text=URI, found=True)
        self.step(can_speak=False)
        self.assertIn("Sharma Stores", self.step().text)

    def test_scan_remembered_after_restart(self):
        token = store.new_phone_token(self.conn)
        self.h.handle("scan the qr code", self.clock.t)
        self.scan.next = Sighting(text=URI, found=True)
        self.run_until_message()
        h2 = UPIHelper(self.conn, scanner=FakeScanner(), clock=self.clock)      # SENSE restarted
        store.add_confirmation(self.conn, confirm.parse_message("₹2,500 paid to Sharma Stores"), self.clock.t)
        self.clock.t += 2
        m = h2.poll(self.clock.t)
        self.assertIn("the code you scanned said 250 rupees", m.text)
        self.assertTrue(token)

    def test_old_messages_not_said(self):
        store.add_confirmation(self.conn, confirm.Confirmation("paid", "10.00", "X"), self.clock.t - 3600)
        self.assertIsNone(self.run_until_message(limit=10))

    def test_request_warning_spoken(self):
        store.add_confirmation(self.conn, confirm.parse_message("lucky@ybl has requested money from you. Pay Rs 5000"),
                               self.clock.t)
        m = self.run_until_message()
        self.assertIn("This is a request for 5,000 rupees", m.text)

    def test_scanner_error_is_harmless(self):
        class Boom:
            def look(self, frame):
                raise RuntimeError("bad frame")
        h = UPIHelper(self.conn, scanner=Boom(), clock=self.clock)
        h.handle("scan the qr code", self.clock.t)
        h.feed(self.frame, self.clock.t + 1)
        self.assertTrue(h.scanning)


class RealScannerFlow(unittest.TestCase):
    def test_end_to_end_with_a_picture(self):
        conn = sqlite3.connect(":memory:")
        clock = Clock()
        h = UPIHelper(conn, scanner=QRScanner(), clock=clock)
        h.handle("scan the qr code", clock.t)
        frame = scene(qr_image(URI))
        for _ in range(5):
            clock.t += 0.3
            h.feed(frame, clock.t)
            m = h.poll(clock.t)
            if m:
                break
        self.assertIn("Pay to Sharma Stores", m.text)


if __name__ == "__main__":
    unittest.main()


class WiringTests(unittest.TestCase):
    """sense_master.py: UPI commands come after the SOS check and before the Hindi 'didn't understand'."""
    def test_order_in_sense_master(self):
        import os
        root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        src = open(os.path.join(root, "sense_master.py"), encoding="utf-8").read()
        body = src[src.index("def answer_voice_query"):]
        body = body[:body.index("\ndef ")]
        upi_at = body.index("upi_help.handle(")
        guard = body.rindex("answers.is_sos_command(user_text)", 0, upi_at)
        self.assertLess(upi_at - guard, 200)
        self.assertLess(upi_at, body.index("multilingual_commands.AMBIGUOUS:\n"))
        self.assertIn("upi_help.feed(raw_frame", src)
