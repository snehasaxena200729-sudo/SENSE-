"""What a payment QR code says, and how SENSE says it.   python -m pytest upi/tests"""
import unittest
import urllib.parse

from upi import link as L


def emv(fields):
    return "".join(f"{t}{len(v):02d}{v}" for t, v in fields)


class UpiUriTests(unittest.TestCase):
    def test_full_link(self):
        p = L.parse_payload("upi://pay?pa=sharma@okaxis&pn=Sharma%20Stores&am=250&cu=INR&tn=Groceries")
        self.assertIsInstance(p, L.Payment)
        self.assertEqual((p.vpa, p.name, p.amount, p.note), ("sharma@okaxis", "Sharma Stores", "250.00", "Groceries"))
        self.assertEqual(p.warnings, [])

    def test_plus_and_case(self):
        p = L.parse_payload("UPI://PAY?PA=Ram.Kumar@ybl&PN=Ram+Kumar")
        self.assertEqual((p.vpa, p.name, p.amount), ("Ram.Kumar@ybl", "Ram Kumar", ""))

    def test_percent_in_name_is_kept(self):
        p = L.parse_payload("upi://pay?pa=a1@ybl&pn=100%25%20Pure")
        self.assertEqual(p.name, "100% Pure")

    def test_no_amount_and_bad_amounts(self):
        for am in ("", "abc", "-5", "0", "0.00", "1e5", "12.345"):
            p = L.parse_payload(f"upi://pay?pa=shop@paytm&am={am}")
            self.assertEqual(p.amount, "", am)
        self.assertIn("not a valid number", " ".join(L.parse_payload("upi://pay?pa=shop@paytm&am=abc").warnings))
        self.assertEqual(L.parse_payload("upi://pay?pa=shop@paytm&am=1,250.5").amount, "1250.50")

    def test_bad_vpa(self):
        for pa in ("", "noatsign", "@ybl", "x@1bank", "a b@ybl", "javascript:alert(1)@x"):
            r = L.parse_payload(f"upi://pay?pa={urllib.parse.quote(pa)}&pn=X")
            self.assertIsInstance(r, L.NotPayment, pa)

    def test_collect_is_a_warning(self):
        r = L.parse_payload("upi://collect?pa=scam@ybl&am=5000")
        self.assertIsInstance(r, L.NotPayment)
        self.assertEqual(r.kind, "collect")
        self.assertIn("never gives you money", r.text)

    def test_foreign_currency(self):
        p = L.parse_payload("upi://pay?pa=shop@okicici&am=10&cu=USD")
        self.assertIn("USD", p.warnings[0])

    def test_control_chars_and_long_name(self):
        p = L.parse_payload("upi://pay?pa=shop@okicici&pn=" + urllib.parse.quote("Evil\n\x07Shop" + "x" * 200))
        self.assertNotIn("\n", p.name)
        self.assertLessEqual(len(p.name), L.MAX_NAME)

    def test_rebuilt_link_holds_only_checked_fields(self):
        p = L.parse_payload("upi://pay?pa=sharma@okaxis&pn=Sharma%20%26%20Sons&am=250&url=https://evil.example"
                            "&tn=a%26b%3Dc&mc=5411&tr=INV-1%3Cscript")
        uri = L.to_upi_uri(p)
        self.assertTrue(uri.startswith("upi://pay?pa=sharma%40okaxis&"))
        q = urllib.parse.parse_qs(urllib.parse.urlsplit(uri).query)
        self.assertEqual(q["pn"], ["Sharma & Sons"])
        self.assertEqual(q["tn"], ["a&b=c"])
        self.assertEqual(q["tr"], ["INV-1script"])
        self.assertEqual(q["cu"], ["INR"])
        self.assertNotIn("url", q)
        self.assertNotIn("evil", uri)

    def test_signed_merchant_code_keeps_its_fields(self):
        uri = ("upi://pay?pa=shop.1@okhdfcbank&pn=SHOP&mc=5411&mode=02&purpose=00&orgid=159761&am=250"
               "&sign=MEUCIQDf6v8%2Bt3n2%2FKq1%3D&url=https://evil.example&mid=M1;rm%20-rf")
        p = L.parse_payload(uri)
        q = urllib.parse.parse_qs(urllib.parse.urlsplit(L.to_upi_uri(p)).query)
        self.assertEqual(q["sign"], ["MEUCIQDf6v8+t3n2/Kq1="])
        self.assertEqual((q["mode"], q["purpose"], q["orgid"]), (["02"], ["00"], ["159761"]))
        self.assertEqual(q["am"], ["250"])            # as written: a signature covers it
        self.assertEqual(p.amount, "250.00")
        self.assertNotIn("url", q)
        self.assertNotIn("mid", q)                     # odd characters: dropped

    def test_capital_names_are_said_as_words(self):
        p = L.parse_payload("upi://pay?pa=a1@ybl&pn=SHARMA%20GENERAL%20STORE")
        self.assertIn("Pay to Sharma General Store.", L.describe(p))
        self.assertEqual(p.name, "SHARMA GENERAL STORE")    # the phone gets it as written

    def test_round_trip(self):
        p = L.parse_payload("upi://pay?pa=sharma@okaxis&pn=Sharma%20Stores&am=99.5")
        p2 = L.parse_payload(L.to_upi_uri(p))
        self.assertEqual((p2.vpa, p2.name, p2.amount), (p.vpa, p.name, p.amount))

    def test_iphone_app_links(self):
        uri = L.to_upi_uri(L.Payment(vpa="a1@ybl", name="A", amount="10.00"))
        apps = dict(L.app_links(uri))
        self.assertEqual(apps["Google Pay"], "tez://upi/pay?" + uri.split("?", 1)[1])
        self.assertTrue(apps["PhonePe"].startswith("phonepe://pay?pa=a1%40ybl"))
        self.assertEqual(L.app_links("https://x"), [])


class OtherCodesTests(unittest.TestCase):
    def test_bharat_qr(self):
        merchant = emv([("00", "A000000677010111"), ("01", "sharma@okaxis")])
        text = emv([("00", "01"), ("01", "12"), ("26", merchant), ("52", "5411"), ("53", "356"),
                    ("54", "250.00"), ("58", "IN"), ("59", "SHARMA STORES"), ("60", "DELHI")]) + "6304ABCD"
        p = L.parse_payload(text)
        self.assertIsInstance(p, L.Payment)
        self.assertEqual((p.vpa, p.name, p.amount, p.source), ("sharma@okaxis", "SHARMA STORES", "250.00", "bharatqr"))

    def test_bharat_qr_card_only(self):
        text = emv([("00", "01"), ("01", "11"), ("02", "4111111111111111"), ("59", "SHOP")]) + "6304ABCD"
        r = L.parse_payload(text)
        self.assertIsInstance(r, L.NotPayment)
        self.assertIn("UPI ID", r.text)

    def test_website(self):
        r = L.parse_payload("https://www.example.com/menu")
        self.assertEqual(r.kind, "website")
        self.assertIn("example dot com", r.text)
        self.assertIn("won't open", r.text)

    def test_plain_vpa_and_text(self):
        self.assertEqual(L.parse_payload("shop123@ybl").vpa, "shop123@ybl")
        r = L.parse_payload("WIFI:S:Home;P:secret;;")
        self.assertEqual(r.kind, "text")
        self.assertEqual(L.parse_payload("").kind, "invalid")


class SpeechTests(unittest.TestCase):
    def test_rupees(self):
        self.assertEqual(L.rupees("250.00"), "250 rupees")
        self.assertEqual(L.rupees("1.00"), "1 rupee")
        self.assertEqual(L.rupees("99.50"), "99 rupees 50 paise")
        self.assertEqual(L.rupees("0.50"), "50 paise")
        self.assertEqual(L.rupees("12500.00"), "12,500 rupees")
        self.assertEqual(L.rupees(""), "")

    def test_spoken_vpa(self):
        self.assertEqual(L.spoken_vpa("sharma.stores@okaxis"), "sharma dot stores, at ok axis")
        self.assertEqual(L.spoken_vpa("9876543210@ybl"), "98765 43210, at Y B L, PhonePe")
        self.assertEqual(L.spoken_vpa("shop@newbank"), "shop, at newbank")

    def test_spelled(self):
        self.assertEqual(L.spelled_vpa("ab.1@ok"), "A, B, dot, 1, at, O, K")

    def test_describe(self):
        p = L.parse_payload("upi://pay?pa=sharma@okaxis&pn=Sharma%20Stores&am=250")
        self.assertEqual(L.describe(p), "UPI payment code. Pay to Sharma Stores. UPI ID: sharma, at ok axis. "
                                        "Amount: 250 rupees.")
        p = L.parse_payload("upi://pay?pa=sharma@okaxis")
        self.assertIn("no shop name", L.describe(p))
        self.assertIn("type it in your UPI app", L.describe(p))


class TenThousandCaseFindings(unittest.TestCase):
    """Mistakes tools/stress_upi_pay.py found on 24 Dec."""

    def test_dollars_are_not_sent_as_rupees(self):
        p = L.parse_payload("upi://pay?pa=shop@okicici&am=100&cu=USD")
        self.assertEqual(p.amount, "")
        self.assertNotIn("am=", L.to_upi_uri(p))

    def test_two_payees_are_refused(self):
        self.assertIsInstance(L.parse_payload("upi://pay?pa=shop@okaxis&pa=thief@ybl"), L.NotPayment)

    def test_two_amounts_leave_the_amount_empty(self):
        self.assertEqual(L.parse_payload("upi://pay?pa=shop@okaxis&am=10&am=2000").amount, "")

    def test_wifi_password_is_never_read_out(self):
        self.assertNotIn("secret123", L.parse_payload("WIFI:S:Home;T:WPA;P:secret123;;").text)


if __name__ == "__main__":
    unittest.main()
