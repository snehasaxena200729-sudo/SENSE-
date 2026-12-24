"""Routine reminders (reminders/): parsing, speaking at the right time, done/snooze,
daily repeats, restarts, cancelling without deleting.

    python -m unittest reminders.tests.test_reminders
"""

import os
import sqlite3
import tempfile
import time
import unittest

from reminders import Reminders
from reminders import manager as M
from reminders.parse import parse, say_time

NOW = time.mktime((2026, 12, 16, 19, 40, 0, 0, 0, -1))      # Wed 16 Dec 2026, 7:40 PM local


def at(h, m=0, day=16):
    return time.mktime((2026, 12, day, h, m, 0, 0, 0, -1))


class Clock:
    def __init__(self, t=NOW):
        self.t = t

    def __call__(self):
        return self.t


class ParseTests(unittest.TestCase):
    def check(self, said, task, due, repeat="none"):
        r = parse(said, NOW)
        self.assertIsNotNone(r, said)
        self.assertEqual(r.task, task, said)
        self.assertEqual(r.due, due, f"{said}: {say_time(r.due, NOW) if r.due else None}")
        self.assertEqual(r.repeat, repeat, said)

    def test_english(self):
        self.check("remind me to take my medicine at 9 pm", "take your medicine", at(21))
        self.check("Remind me at 9:30 to call mom.", "call mom", at(21, 30))
        self.check("remind me in 10 minutes to drink water", "drink water", NOW + 600)
        self.check("remind me in half an hour to check the oven", "check the oven", NOW + 1800)
        self.check("remind me in an hour to stop working", "stop working", NOW + 3600)
        self.check("remind me in 2 hours to call the doctor", "call the doctor", NOW + 7200)
        self.check("remind me tomorrow at 7 to call papa", "call papa", at(7, day=17))
        self.check("remind me at nine p.m. to sleep", "sleep", at(21))
        self.check("set a reminder for 6:45 am to wake up", "wake up", at(6, 45, day=17))
        self.check("remind me at 21:15 to lock the door", "lock the door", at(21, 15))
        self.check("remind me to take medicine at 9 tonight", "take medicine", at(21))
        self.check("remind me at noon to eat lunch", "eat lunch", at(12, day=17))

    def test_every_day(self):
        self.check("remind me every day at 8 am to take my tablet", "take your tablet", at(8, day=17), "daily")
        self.check("remind me every evening at 6 to walk", "walk", at(18, day=17), "daily")
        self.check("roz subah 8 baje dawai ki yaad dilana", "dawai", at(8, day=17), "daily")

    def test_hinglish(self):
        self.check("9 baje dawai lene ki yaad dilana", "dawai lene", at(21))
        self.check("10 minute baad paani peene ki yaad dilao", "paani peene", NOW + 600)
        self.check("yaad dilana kal subah 7 baje mandir jaana", "mandir jaana", at(7, day=17))

    def test_hindi_script(self):
        self.check("मुझे 9 बजे दवाई की याद दिलाना", "दवाई", at(21))
        self.check("रोज़ सुबह 8 बजे दवाई लेने की याद दिलाना", "दवाई लेने", at(8, day=17), "daily")
        self.check("10 मिनट बाद पानी पीने की याद दिलाओ।", "पानी पीने", NOW + 600)
        self.check("कल सुबह ७ बजे मंदिर जाने की याद दिलाइए", "मंदिर जाने", at(7, day=17))
        self.assertIsNone(parse("मेरा फोन कहाँ है", NOW))

    def test_hindi_replies_more(self):
        from multilingual_tts import translate
        self.assertEqual(translate("Okay, I cancelled the reminder to दवाई.", "hindi"),
                         "ठीक है, मैंने दवाई वाला रिमाइंडर रद्द कर दिया।")
        self.assertIn("रोज़ रात 9 बजे", translate("Your guardian added a reminder: दवाई, every day at 9 PM.", "hindi"))
        self.assertIn("छूट गया", translate("You missed a reminder at 9 PM: दवाई. Say: what are my reminders.", "hindi"))

    def test_hindi_replies(self):
        from multilingual_tts import translate
        self.assertEqual(translate("Okay. I'll remind you to दवाई at 9 PM.", "hindi"),
                         "ठीक है। मैं आपको रात 9 बजे दवाई की याद दिलाऊँगी।")
        self.assertEqual(translate("Okay. Every day at 8 AM, I'll remind you to दवाई लेने.", "hindi"),
                         "ठीक है। रोज़ सुबह 8 बजे मैं आपको दवाई लेने की याद दिलाऊँगी।")
        self.assertEqual(translate("Reminder: दवाई. Say done to dismiss it, or snooze for 10 minutes.", "hindi"),
                         "याद दिला रही हूँ: दवाई। हो जाए तो 'हो गया' कहिए, या 10 मिनट के लिए 'बाद में' कहिए।")
        self.assertIn("10 मिनट बाद", translate("Okay, I'll remind you in 10 minutes.", "hindi"))
        self.assertIsNone(translate("You have 2 reminders: a, at 9 PM; b, at 10 PM.", "hindi"))  # English then

    def test_no_time_and_not_a_reminder(self):
        self.check("remind me to call mom", "call mom", None)
        self.check("remind me to look at a book", "look at a book", None)     # "at a" is not 1 o'clock
        for s in ("where is my phone", "what do you see", "help me", "take me to the kitchen"):
            self.assertIsNone(parse(s, NOW), s)

    def test_said_back(self):
        self.assertEqual(say_time(NOW + 600, NOW), "in 10 minutes")
        self.assertEqual(say_time(at(21), NOW), "at 9 PM")
        self.assertEqual(say_time(at(7, 5, day=17), NOW), "tomorrow at 7:05 AM")


class ManagerTests(unittest.TestCase):
    def setUp(self):
        self.clock = Clock()
        self.conn = sqlite3.connect(":memory:")
        self.r = Reminders(self.conn, clock=self.clock)

    def ring_all(self, until, step=1.0, can_speak=True):
        said = []
        while self.clock.t < until:
            self.clock.t += step
            s = self.r.tick(self.clock.t, can_speak)
            if s:
                said.append((self.clock.t, s))
        return said

    def test_rings_on_time_then_again_until_done(self):
        self.assertIn("9 PM", self.r.handle("remind me to take my medicine at 9 pm"))
        said = self.ring_all(at(20, 59) + 50)
        self.assertEqual(said, [])
        said = self.ring_all(at(21) + 5)
        self.assertEqual(len(said), 1)
        self.assertEqual(said[0][1], "Reminder: take your medicine. Say done to dismiss it, or snooze for 10 minutes.")
        self.assertGreaterEqual(said[0][0], at(21))
        said = self.ring_all(self.clock.t + 301)
        self.assertEqual([s for _, s in said], ["Reminder: take your medicine. Say done, or snooze."])
        self.assertEqual(self.r.handle("done"), "Okay.")
        self.assertEqual(self.ring_all(self.clock.t + 3600), [])
        self.assertEqual(self.r.handle("what are my reminders"), "You have no reminders.")

    def test_stops_after_three_rings(self):
        self.r.handle("remind me in 1 minute to stand up")
        said = self.ring_all(NOW + 3600)
        self.assertEqual(len(said), 3)
        self.assertEqual(self.r.active(), [])

    def test_waits_for_silence_never_dropped(self):
        self.r.handle("remind me in 1 minute to stand up")
        self.assertEqual(self.ring_all(NOW + 600, can_speak=False), [])
        self.assertEqual(len(self.ring_all(self.clock.t + 2)), 1)          # said as soon as it may

    def test_snooze(self):
        self.r.handle("remind me in 1 minute to stand up")
        self.ring_all(NOW + 61)
        self.assertEqual(self.r.handle("snooze"), "Okay, I'll remind you in 10 minutes.")
        self.assertEqual(self.ring_all(self.clock.t + 590), [])
        self.assertEqual(len(self.ring_all(self.clock.t + 15)), 1)
        self.assertIn("in 5 minutes", self.r.handle("remind me again in 5 minutes"))

    def test_daily_comes_back_tomorrow(self):
        self.assertIn("Every day at 8 AM", self.r.handle("remind me every day at 8 am to take my tablet"))
        self.clock.t = at(8, 0, day=17) - 5
        said = self.ring_all(self.clock.t + 10)
        self.assertEqual(len(said), 1)
        self.assertIn("tomorrow 8 AM", self.r.handle("got it"))
        row = self.r.active()[0]
        self.assertEqual(row["due"], at(8, day=18))
        self.assertEqual(row["rings"], 0)

    def test_asks_when(self):
        self.assertIn("When should I remind you to call mom", self.r.handle("remind me to call mom"))
        self.assertEqual(self.r.handle("at 9 pm"), "Okay. I'll remind you to call mom at 9 PM.")
        self.assertIn("When should", self.r.handle("remind me to call mom"))
        self.assertIsNone(self.r.handle("where is my phone"))               # not a time: goes on as usual
        self.assertIsNone(self.r.handle("at 9 pm"))                          # the question is over

    def test_asks_what(self):
        # field test 17 Dec: "set reminder", then "my medicine" was answered as "where is ..."
        self.assertIn("What should I remind you about", self.r.handle("set reminder", requests_only=True))
        self.assertEqual(self.r.handle("my medicine", requests_only=True),
                         "When should I remind you to take your medicine? Say for example: at 9 PM, or in 10 minutes.")
        self.assertEqual(self.r.handle("at 9 pm"), "Okay. I'll remind you to take your medicine at 9 PM.")
        self.r.handle("set reminder", requests_only=True)
        self.assertEqual(self.r.handle("take my medicine at 9 pm", requests_only=True),
                         "Okay. I'll remind you to take your medicine at 9 PM.")
        self.r.handle("set reminder", requests_only=True)
        self.assertEqual(self.r.handle("never mind", requests_only=True), "Okay, no reminder.")
        self.assertIsNone(self.r.handle("where is my phone", requests_only=True))   # the question is over
        self.r.handle("set reminder", requests_only=True)
        self.clock.t += 120
        self.assertIsNone(self.r.handle("where is my phone", requests_only=True))   # too late: a normal question

    def test_dismiss_and_snooze_words(self):
        # Sneha (17 Dec): "snooze and dismiss reminder should also be there"
        self.r.handle("remind me in 1 minute to take water")
        said = self.ring_all(NOW + 61)
        self.assertIn("snooze", said[-1][1])
        self.assertEqual(self.r.handle("snooze reminder"), "Okay, I'll remind you in 10 minutes.")
        said = self.ring_all(self.clock.t + 601)
        self.assertIn("take water", said[-1][1])
        self.assertEqual(self.r.handle("snooze for 20 minutes"), "Okay, I'll remind you in 20 minutes.")
        self.ring_all(self.clock.t + 1201)
        self.assertEqual(self.r.handle("dismiss reminder"), "Okay.")
        self.assertEqual(self.r.active(), [])

    def test_where_is_my_reminder_lists(self):
        # field test 17 Dec: "Where is my reminder?" became "remind you to where is your"
        self.r.handle("remind me to take water in 2 minutes")
        for said in ("where is my reminder?", "when is my reminder", "what time is my reminder"):
            self.assertEqual(self.r.handle(said, requests_only=True), "You have 1 reminder: take water, in 2 minutes.")

    def test_cancel_keeps_the_row(self):
        self.r.handle("remind me to take my medicine at 9 pm")
        self.r.handle("remind me to call mom at 10 pm")
        self.assertIn("Which reminder", self.r.handle("cancel the reminder"))
        self.assertEqual(self.r.handle("cancel the mom reminder"), "Okay, I cancelled the reminder to call mom.")
        self.assertIn("1 reminder", self.r.handle("what are my reminders"))
        self.assertEqual(self.r.handle("cancel reminder"), "Okay, I cancelled the reminder to take your medicine.")
        n = self.conn.execute("SELECT COUNT(*) FROM reminders").fetchone()[0]
        self.assertEqual(n, 2)                                               # nothing deleted
        self.r.handle("remind me in 5 minutes to a")
        self.r.handle("remind me in 6 minutes to b")
        self.assertIn("all 2", self.r.handle("cancel all reminders"))

    def test_ack_only_while_ringing(self):
        self.r.handle("remind me in 1 minute to stand up")
        self.assertIsNone(self.r.handle("done"))                             # nothing is ringing
        self.assertIsNone(self.r.handle("okay"))
        self.ring_all(NOW + 61)
        self.assertEqual(self.r.handle("okay"), "Okay.")
        self.clock.t += 2000
        self.assertIsNone(self.r.handle("okay"))

    def test_done_in_hindi(self):
        self.r.handle("मुझे 1 मिनट बाद दवाई की याद दिलाना")
        self.ring_all(NOW + 61)
        self.assertEqual(self.r.handle("हो गया"), "Okay.")

    def test_requests_only_mode(self):
        self.assertEqual(self.r.handle("what are my reminders", requests_only=True), "You have no reminders.")
        self.assertEqual(self.r.handle("मेरे रिमाइंडर", requests_only=True), "You have no reminders.")
        self.assertIsNone(self.r.handle("done", requests_only=True))
        self.assertIsNone(self.r.handle("okay", requests_only=True))
        self.assertIn("9 PM", self.r.handle("9 baje dawai ki yaad dilana", requests_only=True))

    def test_restart_says_recently_missed(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "db.sqlite")
            r1 = Reminders(sqlite3.connect(path), clock=self.clock)
            r1.handle("remind me to take my medicine at 9 pm")
            r1.handle("remind me every day at 8 pm to drink water")       # 8 PM tomorrow (now 7:40 PM... today)
            r1.handle("remind me in 10 minutes to stretch")
            r1.conn.close()
            later = Clock(at(21, 30))                                          # SENSE was off from 7:40 to 9:30
            r2 = Reminders(sqlite3.connect(path), clock=later)
            try:
                s = r2.startup()
                self.assertIn("You missed a reminder at 9 PM: take your medicine", s)
                self.assertIn("2 more", s)
                daily = [x for x in r2.active() if x["repeat"] == "daily"]
                self.assertEqual(daily[0]["due"], at(20, day=17))
                self.assertEqual(len(r2.active()), 1)
            finally:
                r2.conn.close()
            much_later = Clock(at(23, 59, day=17) + 86400 * 3)
            r3 = Reminders(sqlite3.connect(path), clock=much_later)
            try:
                self.assertIsNone(r3.startup())                                   # old ones: only marked
            finally:
                r3.conn.close()

    def test_create_never_raises(self):
        class Broken:
            def execute(self, *a):
                raise sqlite3.OperationalError("disk I/O error")
        d = M.create(Broken())
        self.assertIsNone(d.handle("remind me at 9 pm to x"))
        self.assertIsNone(d.tick())
        self.assertIsNone(d.startup())


if __name__ == "__main__":
    unittest.main()
