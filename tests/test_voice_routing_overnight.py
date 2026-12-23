"""Voice routing bugs found in the overnight check (20 Dec 2026).

    "I forget where my phone is"   was FORGET: it deleted the phone's memory and history
    "help me to find my phone"     was an SOS (only "help me find" was excluded)
    "I need help finding my keys"  was an SOS
    "where is my room key"         was "what do you see" (the word "room")
    "stop"                         was "where is stop?"
    "did anyone come today?"       was "I did not catch which item"
    "mere saamne kya hai"          (what is in front of me) asked again
    "chup raho"                    (be quiet) was not read as Hinglish
    "kitne baje hain"              (what time is it) became "how many people"
"""

import unittest
import unittest.mock

import answers
import multilingual_commands as mc


class ForgetOnlyWhenAsked(unittest.TestCase):
    def test_orders_to_forget(self):
        for t in ("forget sneha", "forget my bottle", "Please forget my keys", "can you forget my phone",
                  "okay forget my cup", "sense, forget my glasses"):
            self.assertEqual(answers.classify_intent(t), "FORGET", t)

    def test_not_an_order_to_forget(self):
        for t in ("i forget where my phone is", "i keep forgetting my keys", "don't forget my bottle",
                  "i always forget my glasses", "forget it", "where did i forget my bag"):
            self.assertNotEqual(answers.classify_intent(t), "FORGET", t)


class SOSWording(unittest.TestCase):
    def test_requests_for_help_with_a_task_are_not_sos(self):
        for t in ("help me to find my phone", "help me to get to the kitchen", "i need help finding my keys",
                  "i need help to find my bottle", "i need help reading this", "i need help with finding my bag"):
            self.assertFalse(answers.is_sos_command(t), t)

    def test_real_calls_for_help_still_sos(self):
        for t in ("i need help", "I need help!", "i need help now", "i need help please", "help me",
                  "please help me", "emergency", "i am in danger", "sos", "i need help, i fell"):
            self.assertTrue(answers.is_sos_command(t), t)


class OtherIntents(unittest.TestCase):
    def test_where_questions_about_things_named_room(self):
        for t in ("where is my room key", "where is the broom", "where's the bathroom mirror"):
            self.assertEqual(answers.classify_intent(t), "WHERE", t)
        for t in ("what's in this room", "describe the room", "which rooms do you know", "what is around me"):
            self.assertEqual(answers.classify_intent(t), "OVERVIEW", t)

    def test_stop_alone_ends_guidance(self):
        for t in ("stop", "Stop.", "stop it", "okay stop", "stop now"):
            self.assertEqual(answers.classify_intent(t), "STOP_FIND", t)
        self.assertEqual(answers.classify_intent("stop talking"), "QUIET")

    def test_found_my_item_ends_guidance(self):
        self.assertEqual(answers.classify_intent("i found my keys"), "STOP_FIND")

    def test_did_anyone_come(self):
        for t in ("did anyone come today", "did anybody come", "who visited today", "did anyone visit"):
            self.assertEqual(answers.classify_intent(t), "WHO", t)


class HindiGaps(unittest.TestCase):
    def check(self, text, english):
        r = mc.normalise(text)
        self.assertEqual((r.status, r.text), (mc.TRANSLATED, english), text)

    def test_in_front_of_me(self):
        self.check("mere saamne kya hai", "what do you see")
        self.check("सामने क्या है", "what do you see")

    def test_be_quiet(self):
        self.check("chup raho", "be quiet")

    def test_time(self):
        self.check("kitne baje hain", "what time is it")
        self.check("समय क्या है", "what time is it")

    def test_how_many_still_works(self):
        self.check("kitne log hain", "how many people")
        self.check("kitni kursi hain", "how many chairs")


if __name__ == "__main__":
    unittest.main()


class FoundByTheWideStressRun(unittest.TestCase):
    """tools/stress_wide.py (21 Dec 2026): about 5,000 generated cases across SENSE."""

    def setUp(self):
        import sqlite3
        from upi.helper import UPIHelper
        self.upi = UPIHelper(conn=sqlite3.connect(":memory:"))

    def test_words_containing_cure_are_not_a_qr_code(self):
        for t in ("check if the door is secure", "check that the lock is secure", "check my manicure",
                  "read me the procurement letter", "i need to pay attention"):
            self.assertIsNone(self.upi.match_command(t), t)

    def test_qr_scans_still_start(self):
        for t in ("scan the qr code", "scan the QR", "read this q r code", "check this payment code",
                  "who am i paying", "i want to pay", "help me pay", "qr code padho", "scan the cure code"):
            self.assertEqual(self.upi.match_command(t), "SCAN", t)

    def test_help_me_pay_is_not_an_sos(self):
        for t in ("help me pay", "help me pay the shop", "help me scan the qr code"):
            self.assertFalse(answers.is_sos_command(t), t)

    def test_the_whole_wide_run_passes(self):
        import io
        import sys
        from contextlib import redirect_stdout
        sys.path.insert(0, "tools")
        import stress_wide
        out = io.StringIO()
        with redirect_stdout(out), unittest.mock.patch("sys.argv", ["stress_wide.py"]):
            code = stress_wide.main()
        self.assertEqual(code, 0, out.getvalue())
