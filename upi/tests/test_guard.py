"""The UPI scam guard (upi/guard.py): each scam sign, the voice flow around it, and the history."""
import sqlite3
import unittest

import numpy as np

from upi import guard, link, store
from upi.helper import UPIHelper
from upi.scanner import Sighting

NOW = 1_000_000.0
MOM = {"id": 1, "label": "Mom", "vpa": "sunita.s@okaxis", "phone": "9876543210", "payee_name": "SUNITA SAXENA"}
SHOP = {"id": 2, "label": "Sharma Stores", "vpa": "sharmastores@okaxis", "phone": None, "payee_name": ""}
MILK = {"id": 3, "label": "Milkman", "vpa": None, "phone": "9123456780", "payee_name": ""}
TRUSTED = [MOM, SHOP, MILK]


def paid(vpa, name, amount, at):
    return {"at": at, "vpa": vpa, "name": name, "amount": amount}


TEA = [paid("ramesh.tea@ybl", "RAMESH TEA STALL", a, NOW - 86400 * (10 - i)) for i, a in
       enumerate(["20.00", "30.00", "20.00", "25.00"])]


def P(vpa, name="", amount="", note="", extra=None):
    return link.Payment(vpa=vpa, name=name, amount=amount, note=note, extra=list(extra or []))


def check(p, trusted=TRUSTED, history=TEA, **kw):
    return guard.check(p, trusted, history, NOW, **kw)


class LevelTests(unittest.TestCase):
    def test_trusted_is_known(self):
        v = check(P("sharmastores@okaxis", "Sharma Stores", "250.00"))
        self.assertEqual((v.level, v.codes, v.known_as), ("known", [], "Sharma Stores"))
        self.assertIn("from your trusted payees", guard.say(v)[1])

    def test_case_of_upi_id_does_not_matter(self):
        self.assertEqual(check(P("SharmaStores@OKAXIS", "Sharma Stores")).level, "known")

    def test_paid_before_is_known(self):
        v = check(P("ramesh.tea@ybl", "RAMESH TEA STALL", "20.00"))
        self.assertEqual((v.level, v.times_paid), ("known", 4))
        self.assertEqual(guard.say(v)[1], "You've paid Ramesh Tea Stall 4 times before.")

    def test_new_payee(self):
        v = check(P("gupta.kirana@ybl", "Gupta Kirana", "80.00"))
        self.assertEqual(v.level, "new")
        self.assertEqual(guard.say(v)[1], "You haven't paid this UPI ID before.")

    def test_phone_number_upi_id_of_contact(self):
        self.assertEqual(check(P("9123456780@ybl", "RAJU")).known_as, "Milkman")
        self.assertEqual(check(P("919876543210@paytm", "Sunita S")).level, "known")

    def test_nothing_known_yet(self):
        self.assertEqual(guard.check(P("a12@ybl", "Shop A", "10.00")).level, "new")


class LookalikeTests(unittest.TestCase):
    def assertDanger(self, vpa, name="Sharma Stores", code="lookalike"):
        v = check(P(vpa, name, "250.00"))
        self.assertEqual(v.level, "danger", (vpa, v.codes))
        self.assertIn(code, v.codes, vpa)
        return v

    def test_rn_for_m(self):
        v = self.assertDanger("sharrnastores@okaxis")
        self.assertIn("looks like Sharma Stores', sharmastores, at ok axis", v.reasons[0])

    def test_one_letter(self):
        for vpa in ("sharmastore@okaxis", "sharmastoers@okaxis", "sharmastorez@okaxis", "sharmastores1@okaxis",
                    "sharma.stores@okaxis", "sharma_stores@okaxis", "5harmastores@okaxis", "sharmast0res@okaxis",
                    "shar.mast0res@okaxis"):
            self.assertDanger(vpa)

    def test_two_letters_on_a_long_id(self):
        self.assertDanger("shramastroes@okaxis")

    def test_faked_bank_too(self):
        self.assertDanger("sharmastores@0kaxis")

    def test_same_name_other_bank_is_caution(self):
        v = check(P("sharmastores@ybl", "Sharma Stores", "250.00"))
        self.assertEqual((v.level, v.codes), ("caution", ["handle_changed"]))

    def test_different_shop_is_not_a_lookalike(self):
        for vpa in ("guptastores@okaxis", "verma.general@ybl", "ramesh.tea@paytm", "rahul@okaxis"):
            v = check(P(vpa, "Someone Else", "50.00"))
            self.assertNotIn("lookalike", v.codes, vpa)

    def test_phone_numbers_one_digit_apart_are_different_people(self):
        hist = [paid("9876543211@ybl", "ANIL", "100.00", NOW - 5000)]
        self.assertNotIn("lookalike", guard.check(P("9876543212@ybl", "Vijay", "100.00"), [], hist, NOW).codes)

    def test_short_ids(self):
        self.assertNotIn("lookalike", guard.check(P("ab1@ybl", "X"), [{"label": "A", "vpa": "ab2@ybl"}], [], NOW).codes)

    def test_lookalike_of_a_regular_shop(self):
        v = check(P("rarnesh.tea@ybl", "RAMESH TEA STALL", "20.00"))
        self.assertIn("lookalike", v.codes)


class NameTests(unittest.TestCase):
    def test_impersonation_of_regular_shop(self):
        v = check(P("quickpay8812@ybl", "Ramesh Tea Stall", "20.00"))
        self.assertEqual((v.level, v.codes), ("danger", ["impersonation"]))

    def test_impersonation_of_trusted_shop_label(self):
        self.assertIn("impersonation", check(P("xyz.shop@paytm", "SHARMA GENERAL STORE")).codes)

    def test_impersonation_of_trusted_person(self):
        self.assertIn("impersonation", check(P("sunitas123@ybl", "Sunita Saxena")).codes)

    def test_shared_first_name_is_not_impersonation(self):
        self.assertEqual(check(P("ramesh.kumar@ybl", "Ramesh Kumar", "20.00")).codes, [])

    def test_generic_name_is_not_impersonation(self):
        self.assertEqual(check(P("other@ybl", "General Store", "20.00")).codes, [])

    def test_name_changed_on_known_id(self):
        v = check(P("ramesh.tea@ybl", "Vikram Traders", "20.00"))
        self.assertEqual((v.level, v.codes), ("caution", ["name_changed"]))
        self.assertIn("was Ramesh Tea Stall before", v.reasons[0])

    def test_bank_spelling_of_same_name_is_fine(self):
        for n in ("Sunita S", "SUNITA SAXENA", "Sunita Saxena ", "Saxena Sunita"):
            self.assertNotIn("name_changed", check(P("sunita.s@okaxis", n)).codes, n)

    def test_same_name(self):
        for a, b in [("SHARMA GENERAL STORE", "Sharma Stores"), ("Ramesh Kumar", "Ramesh Kumar Gupta"),
                     ("Sunita S", "Sunita Saxena"), ("M/S SHARMA STORES", "sharma stores")]:
            self.assertTrue(guard.same_name(a, b), (a, b))
        for a, b in [("Ramesh Tea", "Ramesh Kumar"), ("Gupta Stores", "Sharma Stores"), ("S Kumar", "Suresh Kumar"),
                     ("Store", "Store"), ("", "x")]:
            self.assertFalse(guard.same_name(a, b), (a, b))

    def test_mixed_script(self):
        v = check(P("abc.shop@ybl", "Ѕharma Ѕtores"))      # Cyrillic S
        self.assertIn("mixed_script", v.codes)
        self.assertEqual(v.level, "danger")

    def test_hindi_name_is_fine(self):
        self.assertNotIn("mixed_script", check(P("abc.shop@ybl", "शर्मा स्टोर्स")).codes)

    def test_no_name_unknown(self):
        v = check(P("x123@ybl", "", "40.00"))
        self.assertEqual((v.level, v.codes), ("caution", ["no_name"]))

    def test_no_name_known_is_fine(self):
        self.assertEqual(check(P("ramesh.tea@ybl", "", "20.00")).codes, [])


class ScamWordTests(unittest.TestCase):
    def test_words(self):
        for name, note in [("Refund Desk", ""), ("SBI KYC Update", ""), ("Customer Care", ""), ("Lucky Draw", ""),
                           ("Shop", "scan to receive money"), ("Rahul", "cashback"), ("Police Fine", ""),
                           ("A", "processing fee for loan"), ("Electricity Disconnection", ""), ("X", "OTP 123"),
                           ("Amazon prize winner", ""), ("Income Tax Dept", ""), ("KBC Lottery", ""),
                           ("Rahul", "work from home task job"), ("Help Line", ""), ("", "केवाईसी अपडेट")]:
            v = check(P("someone99@ybl", name, "10.00", note))
            self.assertIn("scam_words", v.codes, (name, note))
            self.assertEqual(v.level, "danger")

    def test_reason_fits_the_word(self):
        self.assertIn("never gives you money", check(P("a99@ybl", "Refund Desk")).reasons[0])
        self.assertIn("Police and government", check(P("a99@ybl", "Cyber Cell")).reasons[0])
        self.assertIn("Banks and customer care", check(P("a99@ybl", "KYC Desk")).reasons[0])

    def test_ordinary_names(self):
        for name in ("Food Court Cafe", "Wonder Bakery", "Winsome Textiles", "Fine Foods", "Care Pharmacy",
                     "Bhim Singh", "Sarkar Sweets", "Kotak Tea Stall", "Airtel Gallery", "Jio Point",
                     "Reliance Fresh", "Support Hardware"):
            v = check(P("shop.owner88@ybl", name, "50.00"))
            self.assertNotIn("scam_words", v.codes, name)
            self.assertNotIn("brand_personal", v.codes, name)


class BrandTests(unittest.TestCase):
    def test_bank_on_personal_id(self):
        for name, vpa in [("State Bank of India", "9988776655@ybl"), ("HDFC Bank", "rajesh.k@okaxis"),
                          ("RBI", "anil22@paytm"), ("Govt of India", "pmrelief@ybl"), ("IRCTC", "ticket.help@ybl")]:
            v = check(P(vpa, name))
            self.assertIn("brand_personal", v.codes, name)

    def test_bank_own_id(self):
        for name, vpa in [("SBI Card", "sbicard@sbi"), ("HDFC Bank", "hdfcbills@hdfcbank"),
                          ("IRCTC", "irctc@icici"), ("LIC of India", "licpremium@axisbank")]:
            self.assertNotIn("brand_personal", check(P(vpa, name)).codes, name)

    def test_signed_merchant_code(self):
        p = P("pay.merchant@icici", "SBI Life", extra=[("sign", "abc"), ("mid", "123")])
        self.assertNotIn("brand_personal", check(p).codes)


class WantedPayeeTests(unittest.TestCase):
    def test_right_person(self):
        self.assertEqual(check(P("sunita.s@okaxis", "SUNITA SAXENA"), wanted_payee=MOM).codes, [])
        self.assertEqual(check(P("9123456780@ybl", "Raju"), wanted_payee=MILK).codes, [])

    def test_wrong_person(self):
        v = check(P("rahul99@ybl", "Rahul"), wanted_payee=MOM)
        self.assertEqual((v.level, v.codes[0]), ("danger", "wanted_mismatch"))
        self.assertIn("You said Mom, but this code is not Mom's saved UPI ID. It pays Rahul.", v.reasons[0])

    def test_nothing_saved_to_compare(self):
        friend = {"label": "Riya", "vpa": None, "phone": None}
        self.assertNotIn("wanted_mismatch", check(P("rahul99@ybl", "Rahul"), wanted_payee=friend).codes)


class AmountTests(unittest.TestCase):
    def test_extra_zero(self):
        v = check(P("ramesh.tea@ybl", "RAMESH TEA STALL", "225.00"))
        self.assertEqual(v.codes, ["unusual_amount"])
        v = check(P("ramesh.tea@ybl", "RAMESH TEA STALL", "2250.00"))
        self.assertIn("about 23 rupees.", v.reasons[0])
        v = guard.check(P("a@ybl", "A", "2000.00"), [], [paid("a@ybl", "A", "200.00", NOW - 9e4)] * 3, NOW)
        self.assertIn("one zero more than usual", v.reasons[0])
        v = guard.check(P("a@ybl", "A", "20000.00"), [], [paid("a@ybl", "A", "200.00", NOW - 9e4)] * 3, NOW)
        self.assertIn("two zeros more than usual", v.reasons[0])

    def test_usual_amounts(self):
        for a in ("20.00", "30.00", "60.00", "90.00", "15.00"):
            self.assertNotIn("unusual_amount", check(P("ramesh.tea@ybl", "RAMESH TEA STALL", a)).codes, a)

    def test_said_amount_counts(self):
        v = check(P("ramesh.tea@ybl", "RAMESH TEA STALL"), amount="500.00")
        self.assertIn("unusual_amount", v.codes)

    def test_big_new(self):
        self.assertEqual(check(P("new.shop@ybl", "New Shop", "15000.00")).codes, ["big_new"])
        self.assertEqual(check(P("new.shop@ybl", "New Shop", "9999.00")).codes, [])

    def test_big_trusted_is_fine(self):
        self.assertEqual(check(P("sunita.s@okaxis", "Sunita Saxena", "20000.00")).codes, [])

    def test_over_limit(self):
        self.assertIn("over_limit", check(P("sunita.s@okaxis", "Sunita Saxena", "150000.00")).codes)

    def test_repeat(self):
        hist = TEA + [paid("ramesh.tea@ybl", "RAMESH TEA STALL", "20.00", NOW - 180)]
        v = guard.check(P("ramesh.tea@ybl", "RAMESH TEA STALL", "20.00"), TRUSTED, hist, NOW)
        self.assertEqual(v.codes, ["repeat"])
        self.assertIn("You paid Ramesh Tea Stall 20 rupees, the same amount, 3 minutes ago.", v.reasons[0])
        old = TEA + [paid("ramesh.tea@ybl", "RAMESH TEA STALL", "20.00", NOW - 3600)]
        self.assertEqual(guard.check(P("ramesh.tea@ybl", "RAMESH TEA STALL", "20.00"), TRUSTED, old, NOW).codes, [])


class OrderTests(unittest.TestCase):
    def test_danger_first(self):
        v = check(P("x99@ybl", "", "150000.00", note="refund"))
        self.assertEqual(v.codes[0], "scam_words")
        self.assertEqual(v.level, "danger")
        before, after = guard.say(v)
        self.assertTrue(before.startswith("Warning. This code could be a scam."))
        self.assertIn("send it anyway", before)
        self.assertEqual(after, "")
        self.assertIn("Don't pay unless you're sure", guard.say(v, has_phone=False)[0])

    def test_find_label(self):
        self.assertEqual(guard.find_label("pay mom 500", TRUSTED)["label"], "Mom")
        self.assertEqual(guard.find_label("Pay Sharma Stores", TRUSTED)["label"], "Sharma Stores")
        self.assertIsNone(guard.find_label("pay momentum", TRUSTED))
        self.assertIsNone(guard.find_label("pay 100 rupees", TRUSTED))


# ------------------------------------------------------------------ voice flow
class FakeScanner:
    def __init__(self):
        self.next = Sighting()

    def look(self, frame):
        return self.next


class FlowTests(unittest.TestCase):
    def setUp(self):
        self.conn = sqlite3.connect(":memory:")
        self.t = NOW
        self.scan = FakeScanner()
        self.h = UPIHelper(self.conn, scanner=self.scan, clock=lambda: self.t)
        store.add_trusted(self.conn, "Mom", vpa="sunita.s@okaxis", payee_name="SUNITA SAXENA", now=NOW)
        store.add_trusted(self.conn, "Sharma Stores", vpa="sharmastores@okaxis", now=NOW)
        store.new_phone_token(self.conn)
        store.phone_seen(self.conn, NOW)

    def read(self, cmd, uri):
        self.assertEqual(self.h.match_command(cmd), "SCAN", cmd)
        self.h.handle(cmd, self.t)
        self.scan.next = Sighting(text=uri, found=True)
        self.t += 1
        self.h.feed(np.zeros((4, 4, 3), np.uint8), self.t)
        m = self.h.poll(self.t)
        store.phone_seen(self.conn, self.t)
        return m.text

    def test_trusted_payee_sent(self):
        t = self.read("scan the qr code", "upi://pay?pa=sharmastores@okaxis&pn=Sharma%20Stores&am=250")
        self.assertIn("This is Sharma Stores' UPI ID, from your trusted payees.", t)
        self.assertIn("I've sent it to your phone", t)
        self.assertEqual(store.phone_handoff(self.conn, self.t)["warning"], "")

    def test_lookalike_held_then_sent_anyway(self):
        t = self.read("scan the qr code", "upi://pay?pa=sharrnastores@okaxis&pn=Sharma%20Stores&am=250")
        self.assertTrue(t.startswith("Warning. This code could be a scam."), t)
        self.assertNotIn("I've sent it to your phone", t)
        self.assertIsNone(store.phone_handoff(self.conn, self.t))
        self.assertIn("held this payment back", self.h.handle("send it to my phone", self.t))
        self.assertIn("could be a scam", self.h.handle("why did you warn me", self.t))
        self.assertIn("could be a scam", self.h.handle("is this safe", self.t))
        self.assertEqual(self.h.match_command("send it anyway"), "SEND_ANYWAY")
        self.assertIn("I've sent it to your phone", self.h.handle("send it anyway", self.t))
        h = store.phone_handoff(self.conn, self.t)
        self.assertTrue(h["warning"].startswith("Possible scam."), h)

    def test_caution_is_sent_with_warning(self):
        t = self.read("scan the qr code", "upi://pay?pa=nobody12@ybl&am=40")
        self.assertIn("Careful. This code has no name", t)
        self.assertIn("I've sent it to your phone", t)
        self.assertTrue(store.phone_handoff(self.conn, self.t)["warning"].startswith("Check first."))

    def test_pay_named_person(self):
        self.assertIn("Okay, 500 rupees to Mom.", self.h.handle("pay mom 500", self.t))
        t = self.read("pay mom 500", "upi://pay?pa=sunita.s@okaxis&pn=SUNITA%20SAXENA")
        self.assertIn("I've filled in 500 rupees for you.", t)
        self.assertIn("This is Mom's UPI ID", t)
        t = self.read("pay mom", "upi://pay?pa=rahul99@ybl&pn=Rahul")
        self.assertIn("You said Mom, but this code is not Mom's saved UPI ID", t)

    def test_pay_named_without_saved_id(self):
        store.add_trusted(self.conn, "Riya", phone="9000000001", now=NOW)
        t = self.read("pay riya 200 rupees", "upi://pay?pa=riya.k@ybl&pn=Riya%20K")
        self.assertIn("You said Riya", t)

    def test_trust_by_voice(self):
        self.read("scan the qr code", "upi://pay?pa=gupta.kirana@ybl&pn=GUPTA%20KIRANA&am=80")
        self.assertEqual(self.h.match_command("trust this shop"), "TRUST")
        self.assertIn("Gupta Kirana is now a trusted payee", self.h.handle("trust this shop", self.t))
        self.assertIn("Gupta Kirana", self.h.handle("who do i trust", self.t))
        t = self.read("scan the qr code", "upi://pay?pa=gupta.kirana@ybl&pn=GUPTA%20KIRANA&am=80")
        self.assertIn("This is Gupta Kirana's UPI ID", t)
        self.assertIn("taken it off", self.h.handle("forget this shop", self.t))

    def test_trust_with_a_name(self):
        self.read("scan the qr code", "upi://pay?pa=9123456780@ybl&am=30")
        self.assertIn("Milkman is now a trusted payee", self.h.handle("save this payee as milkman", self.t))
        self.assertEqual(store.list_trusted(self.conn)[0]["label"], "Milkman")

    def test_trust_without_a_name(self):
        self.read("scan the qr code", "upi://pay?pa=9123456780@ybl&am=30")
        self.assertIn("This code has no name", self.h.handle("trust this shop", self.t))

    def test_history_from_opened_and_message(self):
        self.read("scan the qr code", "upi://pay?pa=gupta.kirana@ybl&pn=GUPTA%20KIRANA&am=80")
        hid = store.ready_handoff(self.conn, self.t)["id"]
        store.mark_opened(self.conn, hid, self.t)
        self.t += 2
        self.h.poll(self.t)
        self.assertEqual(len(store.paid_history(self.conn)), 1)
        from upi import confirm
        store.add_confirmation(self.conn, confirm.parse_message("You paid ₹80 to GUPTA KIRANA"), self.t)
        self.t += 2
        self.h.poll(self.t)
        rows = store.paid_history(self.conn)
        self.assertEqual((len(rows), rows[0]["source"]), (1, "message"))      # one payment, counted once
        self.t += 60
        t = self.read("scan the qr code", "upi://pay?pa=gupta.kirana@ybl&pn=GUPTA%20KIRANA&am=80")
        self.assertIn("Make sure you're not paying twice", t)

    def test_message_without_scan_by_upi_id(self):
        from upi import confirm
        c = confirm.parse_message("Rs.120 debited from A/c XX12 to VPA shop.a@ybl on 20-12-26")
        store.add_confirmation(self.conn, c, self.t)
        self.t += 2
        self.h.poll(self.t)
        self.assertEqual(store.paid_history(self.conn)[0]["vpa"], "shop.a@ybl")

    def test_commands_need_a_payment(self):
        h = UPIHelper(sqlite3.connect(":memory:"), scanner=FakeScanner())
        for t in ("trust this shop", "send it anyway", "why did you warn me", "is this safe", "forget this shop"):
            self.assertIsNone(h.match_command(t), t)
        self.assertEqual(h.match_command("who do i trust"), "LIST_TRUSTED")
        self.assertIsNone(h.match_command("pay mom"))      # no trusted Mom here
        self.assertIsNone(h.match_command("pay attention"))

    def test_guard_commands_only_soon_after_a_scan(self):
        self.read("scan the qr code", "upi://pay?pa=gupta.kirana@ybl&pn=GUPTA%20KIRANA&am=80")
        self.assertEqual(self.h.match_command("trust this shop"), "TRUST")
        self.t += store.HANDOFF_TTL_S + 1
        for t in ("trust this shop", "send it anyway", "is this safe", "forget this shop"):
            self.assertIsNone(self.h.match_command(t), t)
        self.assertIsNone(self.h.match_command("remember this one"))

    def test_no_phone_danger(self):
        store.remove_phone(self.conn)
        t = self.read("scan the qr code", "upi://pay?pa=x99@ybl&pn=KYC%20Update&am=10")
        self.assertIn("Don't pay unless you're sure", t)
        self.assertFalse(self.h.held)


class StoreTests(unittest.TestCase):
    def setUp(self):
        self.conn = sqlite3.connect(":memory:")
        store.migrate(self.conn)

    def test_add_update_remove(self):
        a = store.add_trusted(self.conn, "Mom", vpa="Sunita.S@okaxis", now=NOW)
        b = store.add_trusted(self.conn, "Mummy", vpa="sunita.s@okaxis", now=NOW)
        self.assertEqual(a, b)
        self.assertEqual(store.list_trusted(self.conn)[0]["label"], "Mummy")
        self.assertEqual(store.remove_trusted(self.conn, tid=a), 1)
        self.assertEqual(store.list_trusted(self.conn), [])

    def test_bad_input(self):
        for kw in ({"label": "", "vpa": "a@ybl"}, {"label": "X"}, {"label": "X", "vpa": "not an id"},
                   {"label": "X", "phone": "12345"}):
            with self.assertRaises(ValueError, msg=kw):
                store.add_trusted(self.conn, kw.pop("label"), **kw)

    def test_phone_digits(self):
        self.assertEqual(store.phone_digits("+91 98765-43210"), "9876543210")
        self.assertEqual(store.phone_digits("123"), "")

    def test_old_history_pruned(self):
        store.record_paid(self.conn, "a@ybl", "A", "10.00", NOW - store.PAID_KEEP_S - 10, "message")
        store.record_paid(self.conn, "b@ybl", "B", "10.00", NOW, "message")
        self.assertEqual([r["vpa"] for r in store.paid_history(self.conn)], ["b@ybl"])

    def test_old_db_gets_warning_column(self):
        conn = sqlite3.connect(":memory:")
        conn.execute("CREATE TABLE upi_handoffs (id INTEGER PRIMARY KEY AUTOINCREMENT, created REAL NOT NULL, "
                     "uri TEXT NOT NULL, name TEXT, vpa TEXT NOT NULL, amount TEXT, state TEXT NOT NULL DEFAULT "
                     "'ready', opened_at REAL)")
        store.migrate(conn)
        store.migrate(conn)
        p = link.parse_payload("upi://pay?pa=a1@ybl")
        store.add_handoff(conn, p, link.to_upi_uri(p), NOW, "Check first.")
        self.assertEqual(store.phone_handoff(conn, NOW)["warning"], "Check first.")


class DisguisedNames(unittest.TestCase):
    """Tricks tools/stress_upi_guard.py and a hand search found on 24 Dec."""

    def test_disguised_scam_words(self):
        for name in ("REFUND_DEPT", "KYC123", "R3fund", "C A S H B A C K", "ＲＥＦＵＮＤ"):
            self.assertEqual(check(P("anil77@ybl", name, "500.00")).level, "danger", name)

    def test_ordinary_shops_are_not_accused(self):
        for name in ("Prize Bakery", "Police Canteen"):
            self.assertNotEqual(check(P("canteen77@ybl", name, "50.00")).level, "danger", name)

    def test_a_longer_copy_of_a_trusted_id(self):
        self.assertEqual(check(P("sharmastoresofficial@okaxis", "Sharma Stores", "250.00")).level, "danger")


if __name__ == "__main__":
    unittest.main()
