"""Bank SMS and UPI app notifications, read aloud."""
import unittest

from upi import confirm as C
from upi.link import Payment

SHOP = Payment(vpa="sharma@okaxis", name="Sharma Stores", amount="250.00")


class ParseTests(unittest.TestCase):
    def check(self, text, kind, amount, party):
        c = C.parse_message(text)
        self.assertIsNotNone(c, text)
        self.assertEqual((c.kind, c.amount, c.party), (kind, amount, party), text)

    def test_paid_messages(self):
        self.check("Rs.250.00 debited from A/c XX1234 on 20-12-26 to VPA sharma@okaxis (UPI Ref No 435612345678). "
                   "Not you? Call 1800111109 -SBI", "paid", "250.00", "sharma@okaxis")
        self.check("Sent Rs.250.00\nFrom HDFC Bank A/C *1234\nTo SHARMA STORES\nOn 20/12/26\nRef 435612345678\n"
                   "Not You?\nCall 18002586161/SMS BLOCK UPI to 7308080808", "paid", "250.00", "Sharma Stores")
        self.check("Dear Customer, Acct XX123 debited for Rs 250.00 on 20-Dec-26; SHARMA STORES credited. "
                   "UPI:435612345678. Call 18002662 for dispute. SMS BLOCK 123 to 9215676766", "paid", "250.00",
                   "Sharma Stores")
        self.check("INR 1,250.50 debited from A/c no. XX1234 on 20-12-2026 to sharma@okaxis UPI Ref 1234",
                   "paid", "1250.50", "sharma@okaxis")
        self.check("₹250 paid to Sharma Stores", "paid", "250.00", "Sharma Stores")
        self.check("You paid ₹250 to Sharma Stores", "paid", "250.00", "Sharma Stores")
        self.check("Paid ₹40 to Ramesh Tea Stall. Your Paytm balance is ₹120", "paid", "40.00", "Ramesh Tea Stall")
        self.check("Payment of Rs 99 to Swiggy successful.", "paid", "99.00", "Swiggy")

    def test_more_bank_formats(self):
        self.check("INR 120.00 debited\nA/c no. XX1234\n20-12-26, 14:22:10\nUPI/P2M/435611111111/RAMESH TEA STALL\n"
                   "Not you? SMS BLOCKUPI Cust ID to 919951860002 Axis Bank", "paid", "120.00", "Ramesh Tea Stall")
        self.check("A/c *1234 Debited for Rs:120.00 on 20-12-2026 14:22:10 by Mob Bk ref no 435611111111 "
                   "Avl Bal Rs:5000.00.If not you, Call 1800180222 -Punjab National Bank", "paid", "120.00", "")
        self.check("Rs.120.00 Dr. to A/c ...1234 thru UPI/435611111111 towards RAMESH. Bal Rs.5000.00 -BOB",
                   "paid", "120.00", "Ramesh")
        self.check("Rs.500.00 Cr. to A/c ...1234 thru UPI/435611111111/SITA DEVI/Payment. Bal Rs.5000",
                   "received", "500.00", "Sita Devi")
        self.check("Sent Rs.120.00 from Kotak Bank AC X1234 to ramesh@okhdfcbank on 20-12-26.UPI Ref 4356",
                   "paid", "120.00", "ramesh@okhdfcbank")

    def test_dotted_vpa(self):
        self.check("Rs 75 debited to VPA sharma.stores@okaxis. Ref 1", "paid", "75.00", "sharma.stores@okaxis")

    def test_received(self):
        self.check("Rs.500.00 credited to A/c XX1234 by VPA ram@ybl on 20-12-26 (UPI Ref 1234)",
                   "received", "500.00", "ram@ybl")
        self.check("₹500 received from Ram Kumar", "received", "500.00", "Ram Kumar")
        self.check("Your a/c XX12 is credited with INR 500.00 on 20-12-26 from SURESH. UPI Ref 1",
                   "received", "500.00", "Suresh")

    def test_failed_refund_request(self):
        self.check("Your UPI transaction of Rs 250 to sharma@okaxis has failed.", "failed", "250.00", "sharma@okaxis")
        self.check("Payment of ₹250 to Sharma Stores declined", "failed", "250.00", "Sharma Stores")
        self.check("Rs 250 refund credited to your A/c from Sharma Stores", "refund", "250.00", "Sharma Stores")
        self.check("scam@ybl has requested money from you on Google Pay. Pay Rs 5,000", "request", "5000.00",
                   "scam@ybl")
        self.check("Collect request of Rs 2000 from Lucky Draw. Approve in your app", "request", "2000.00",
                   "Lucky Draw")

    def test_ignored(self):
        for t in ("Your OTP for payment of Rs 250 is 123456", "Hello, how are you?", "", "Rs 250", None,
                  "Your one-time password is 1234 for Rs 50 debit"):
            self.assertIsNone(C.parse_message(t), t)

    def test_account_numbers_are_never_the_party(self):
        c = C.parse_message("Rs 300 debited from your A/c XX1234 to A/c XX9876 on 20-12")
        self.assertEqual((c.kind, c.party), ("paid", ""))


class SpeakTests(unittest.TestCase):
    def test_match(self):
        c = C.parse_message("₹250 paid to Sharma Stores")
        self.assertEqual(C.speak(c, SHOP), "250 rupees paid to Sharma Stores. That matches the code you scanned.")
        c = C.parse_message("Rs.250.00 debited from A/c XX1234 to VPA sharma@okaxis UPI Ref 1")
        self.assertEqual(C.speak(c, SHOP), "250 rupees paid to sharma, at ok axis. That matches the code you scanned.")

    def test_amount_mismatch(self):
        c = C.parse_message("₹2,500 paid to Sharma Stores")
        self.assertIn("Careful: the code you scanned said 250 rupees, this message says 2,500 rupees.", C.speak(c, SHOP))

    def test_party_mismatch(self):
        c = C.parse_message("Rs 250 debited to VPA other@ybl")
        self.assertIn("the code you scanned was for Sharma Stores", C.speak(c, SHOP))

    def test_bank_short_name_is_not_called_wrong(self):
        shop = Payment(vpa="q123@ybl", name="Sharma General Stores", amount="")
        c = C.parse_message("Sent Rs.80.00 From HDFC Bank A/C *1234 To SHARMA GEN On 20/12/26")
        self.assertEqual(C.speak(c, shop), "80 rupees paid to Sharma Gen. That matches the code you scanned.")
        c = C.parse_message("Sent Rs.80.00 From HDFC Bank A/C *1234 To RK TRADERS On 20/12/26")
        self.assertEqual(C.speak(c, shop), "80 rupees paid to Rk Traders.")   # banks shorten names: not "wrong"
        c = C.parse_message("Sent Rs.80.00 From HDFC Bank A/C *1234 To SHARMA On 20/12/26")
        self.assertIn("matches", C.speak(c, shop))

    def test_no_scan(self):
        c = C.parse_message("₹250 paid to Sharma Stores")
        self.assertEqual(C.speak(c), "250 rupees paid to Sharma Stores.")

    def test_request_and_failed(self):
        c = C.parse_message("scam@ybl has requested money from you. Pay Rs 5000")
        s = C.speak(c)
        self.assertTrue(s.startswith("Careful. This is a request for 5,000 rupees from scam, at Y B L, PhonePe"))
        self.assertIn("money leaves your account", s)
        self.assertIn("failed", C.speak(C.parse_message("Payment of Rs 20 failed")))


class TenThousandCaseFindings(ParseTests):
    """Mistakes tools/stress_upi_pay.py found on 24 Dec."""

    def test_sbi_message_without_a_currency(self):
        self.check("Dear UPI user A/C X1234 debited by 250.0 on date 24Dec26 trf to SHARMA STORES Refno 435612345678",
                   "paid", "250.00", "Sharma Stores")

    def test_pending_is_not_paid(self):
        self.check("Your UPI payment of Rs 250 to Sharma Stores is pending", "pending", "250.00", "Sharma Stores")

    def test_a_payment_that_is_still_to_come_is_not_paid(self):
        self.assertIsNone(C.parse_message("Rs 250 will be debited on 25-12-26 for Netflix"))

    def test_someone_paid_you(self):
        self.check("Ram paid you Rs 250", "received", "250.00", "Ram")

    def test_not_debited_is_failed(self):
        self.check("Rs 250 not debited. Transaction failed", "failed", "250.00", "")


if __name__ == "__main__":
    unittest.main()
