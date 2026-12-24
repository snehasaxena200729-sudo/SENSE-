"""Spoken amounts (upi/amounts.py). The 10,000-case version is tools/stress_upi_pay.py."""
import unittest

from upi import amounts as A


class SaidAmountTests(unittest.TestCase):
    def test_ways_to_say_an_amount(self):
        for said, want in (("pay two fifty rupees", "250.00"), ("dhai sau rupaye bhejo", "250.00"),
                           ("pay 1.5 lakh", "150000.00"), ("pay 10 rupees 50 paise", "10.50"),
                           ("pay 1,250 rupees", "1250.00"), ("ढाई सौ रुपये भेजो", "250.00")):
            self.assertEqual(A.said_amount(said), want, said)

    def test_a_muddled_amount_is_never_guessed(self):
        for said in ("pay fifty fifty rupees", "pay 5 00 rupees"):
            self.assertEqual(A.said_amount(said), A.UNCLEAR, said)

    def test_no_amount(self):
        self.assertIsNone(A.said_amount("pay sharma"))


if __name__ == "__main__":
    unittest.main()
