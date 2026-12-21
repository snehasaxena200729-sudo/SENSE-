"""Whatever a QR code or a forwarded message holds, nothing here raises, and the phone only
ever gets a clean upi://pay link."""
import random
import string
import unittest
import urllib.parse

from upi import confirm, link

ALPHABET = string.printable + "₹@%&=?/:;é漢\u202e\x00"
PIECES = ["upi://pay?", "upi://collect?", "pa=", "pn=", "am=", "&", "%", "%2", "%26", "sharma@okaxis", "@", "₹",
          "Rs.", "debited", "credited", "to", "from", "VPA", "000201", "5904ABCD", "2620", "javascript:", "\n",
          "failed", "requested", "UPI/P2M/1234567/", "https://", "INR", "250.00", "-", ";", " "]


def junk(rng):
    out = []
    for _ in range(rng.randint(0, 30)):
        out.append(rng.choice(PIECES) if rng.random() < 0.6 else
                   "".join(rng.choice(ALPHABET) for _ in range(rng.randint(1, 8))))
    return "".join(out)


class FuzzTests(unittest.TestCase):
    def test_payloads(self):
        rng = random.Random(7)
        for _ in range(5000):
            t = junk(rng)
            r = link.parse_payload(t)
            if isinstance(r, link.Payment):
                self.assertRegex(r.vpa, link.VPA_RE)
                uri = link.to_upi_uri(r)
                self.assertTrue(uri.startswith("upi://pay?pa="), uri)
                self.assertFalse(any(ch in uri for ch in "<>\"' \n\x00"), uri)
                q = urllib.parse.parse_qs(urllib.parse.urlsplit(uri).query)
                self.assertTrue(set(q) <= {"pa", "pn", "am", "cu", "tn", "mc", "tr"} | set(
                    k for k, _ in r.extra), q.keys())
                link.describe(r)
            else:
                self.assertTrue(r.text)

    def test_messages(self):
        rng = random.Random(11)
        for _ in range(5000):
            c = confirm.parse_message(junk(rng))
            if c is not None:
                self.assertIn(c.kind, ("paid", "received", "refund", "failed", "request"))
                self.assertTrue(confirm.speak(c, link.Payment(vpa="a1@ybl", name="Shop", amount="10.00")))


if __name__ == "__main__":
    unittest.main()
