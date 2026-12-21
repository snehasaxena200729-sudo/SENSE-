"""Daily memory diary (diary/).

    python -m unittest discover -s diary/tests -t .
"""

import sqlite3
import time
import unittest

import multilingual_tts as M
from diary import Diary, collect, store, words as W
from diary.manager import _night_time
from guardian import store as gstore
from reminders import Reminders
from sos import store as sos_store
from upi import store as upi_store
from upi.confirm import Confirmation

DAY = time.mktime((2026, 12, 21, 0, 0, 0, 0, 0, -1))


def T(h, m=0, day=0):
    return time.mktime((2026, 12, 21 + day, h, m, 0, 0, 0, -1))


def make_db():
    conn = sqlite3.connect(":memory:")
    upi_store.migrate(conn)
    sos_store.migrate(conn)
    gstore.migrate(conn)
    conn.execute("CREATE TABLE face_profiles (id INTEGER PRIMARY KEY, name TEXT, embedding BLOB, created_at REAL)")
    conn.execute("CREATE TABLE events (id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL, name TEXT, event TEXT, zone TEXT, "
                 "world_angle REAL, session_id TEXT, dist_feet REAL, detail TEXT)")
    conn.commit()
    return conn


def face(conn, name, since=None):
    conn.execute("INSERT INTO face_profiles (name, embedding, created_at) VALUES (?, x'00', ?)",
                 (name, DAY - 86400 if since is None else since))


def seen(conn, name, ts, kind="APPEARED"):
    conn.execute("INSERT INTO events (ts, name, event) VALUES (?, ?, ?)", (ts, name.lower(), kind))


class Base(unittest.TestCase):
    def setUp(self):
        self.conn = make_db()
        self.rem = Reminders(self.conn)
        self.d = Diary(self.conn)
        self.addCleanup(self.conn.close)

    def say(self, text, ts):
        return self.d.handle(text, ts)

    def done_reminder(self, task, due, ack_after=60, daily=False):
        self.rem.handle(f"remind me {'every day ' if daily else ''}at {W.clock(due).lower()} to {task}", due - 3600)
        self.assertTrue(self.rem.tick(due))
        self.assertTrue(self.rem.handle("done", due + ack_after).startswith("Okay"))


class ReminderLogTests(Base):
    def test_done_daily_reminder_is_in_the_diary(self):
        self.done_reminder("take my medicine", T(9), daily=True)
        out = self.say("tell me about my day", T(18))
        self.assertIn("At 9:01 AM, you took your medicine.", out)

    def test_unanswered_reminder_is_not_called_taken(self):
        self.rem.handle("remind me at 9 pm to take my medicine", T(20))
        for k in range(4):
            self.rem.tick(T(21) + k * 301)
        out = self.say("how was my day", T(22))
        self.assertIn("At 9 PM, the reminder to take your medicine got no answer.", out)
        self.assertNotIn("you took", out)
        self.assertTrue(self.say("did I take my medicine?", T(22)).startswith("I have no record that you took"))

    def test_missed_while_off(self):
        self.rem.handle("remind me at 9 am to call mom", T(8))
        self.rem.startup(T(10))
        self.assertIn("At 9 AM, you missed the reminder to call mom, because I was off.",
                      self.say("tell me about today", T(12)))

    def test_snooze_then_done_is_one_entry(self):
        self.rem.handle("remind me at 9 am to drink water", T(8))
        self.rem.tick(T(9))
        self.rem.handle("snooze", T(9, 1))
        self.rem.tick(T(9, 11))
        self.rem.handle("done", T(9, 12))
        out = self.say("tell me about my day", T(12))
        self.assertEqual(out.count("drank water"), 1)

    def test_unknown_verb_is_not_made_up(self):
        self.done_reminder("dawai lena", T(9))
        self.assertIn("you marked done: dawai lena.", self.say("tell me about my day", T(12)))


class PeopleTests(Base):
    def test_visits_split_by_gap(self):
        face(self.conn, "Riya")
        seen(self.conn, "Riya", T(10))
        seen(self.conn, "Riya", T(10, 20), "RETURNED")
        seen(self.conn, "Riya", T(16))
        out = self.say("tell me about my day", T(18))
        self.assertIn("At 10 AM, Riya was here.", out)
        self.assertIn("At 4 PM, Riya was here.", out)
        self.assertNotIn("10:20", out)

    def test_household_member_on_and_off(self):
        face(self.conn, "Mom")
        for h in (8, 10, 12, 14, 16):
            seen(self.conn, "Mom", T(h))
        out = self.say("tell me about my day", T(18))
        self.assertIn("From 8 AM, Mom was here on and off.", out)
        self.assertEqual(out.count("Mom"), 1)

    def test_sightings_before_face_taught_are_ignored(self):
        face(self.conn, "Amit", since=T(12))
        seen(self.conn, "Amit", T(10))
        self.assertNotIn("Amit", self.say("tell me about my day", T(18)))

    def test_objects_are_not_visitors(self):
        seen(self.conn, "bottle", T(10))
        self.assertIn("nothing in your diary", self.say("tell me about my day", T(18)))

    def test_strangers_grouped_and_named_later(self):
        for ts, status, name in ((T(15), "PENDING", None), (T(15, 20), "PENDING", None),
                                 (T(17), "IDENTIFIED", "Priya")):
            self.conn.execute("INSERT INTO unknown_people (first_seen, last_seen, status, identified_name) "
                              "VALUES (?, ?, ?, ?)", (ts, ts, status, name))
        out = self.say("tell me about my day", T(19))
        self.assertIn("At 3 PM, 2 people I didn't recognise were here.", out)
        self.assertIn("At 5 PM, Priya was here.", out)


class MoneyTests(Base):
    def test_payments_and_total(self):
        upi_store.add_confirmation(self.conn, Confirmation("paid", "250.00", "Sharma Stores"), T(13))
        self.say("note that I paid the milkman 60 rupees", T(8))
        out = self.say("how much did I spend today", T(18))
        self.assertTrue(out.startswith("Altogether, you paid 310 rupees today."), out)
        self.assertIn("you paid 250 rupees to Sharma Stores", out)

    def test_received_refund_failed_request(self):
        for kind, amt, party, h in (("received", "500.00", "Amit", 10), ("refund", "99.50", None, 11),
                                    ("failed", "100.00", None, 12), ("request", "2000.00", "Lucky Prize", 13)):
            upi_store.add_confirmation(self.conn, Confirmation(kind, amt, party), T(h))
        out = self.say("tell me about my day", T(18))
        self.assertIn("you received 500 rupees from Amit.", out)
        self.assertIn("you got a refund of 99 rupees 50 paise.", out)
        self.assertIn("a payment of 100 rupees failed.", out)
        self.assertIn("Lucky Prize asked you for money, 2,000 rupees.", out)
        self.assertEqual(self.say("how much did I spend today", T(18)), "I have no payments in your diary for today.")

    def test_opened_without_message_is_not_paid(self):
        class P:
            name, vpa, amount = "Sharma Stores", "sharma@okaxis", "250.00"
        hid = upi_store.add_handoff(self.conn, P, "upi://pay?pa=sharma@okaxis", T(13))
        upi_store.mark_opened(self.conn, hid, T(13, 1))
        out = self.say("tell me about my day", T(18))
        self.assertIn("you opened a payment of 250 rupees to Sharma Stores on your phone, but I got no message", out)
        upi_store.add_confirmation(self.conn, Confirmation("paid", "250.00", "Sharma Stores"), T(13, 3))
        out = self.say("tell me about my day", T(18))
        self.assertNotIn("opened", out)
        self.assertIn("you paid 250 rupees to Sharma Stores", out)

    def test_note_spend_amounts(self):
        self.assertEqual(W.note_spend("paid the milkman 60 rupees"), 60.0)
        self.assertEqual(W.note_spend("gave ₹1,200 to the maid"), 1200.0)
        self.assertEqual(W.note_spend("doodhwale ko 60 rupaye diye"), 60.0)
        self.assertIsNone(W.note_spend("riya called about 60 rupees"))
        self.assertIsNone(W.note_spend("paid the bill"))


class SosAndNotesTests(Base):
    def test_sos(self):
        a, _ = sos_store.create(self.conn, "voice", "help", None, T(15, 10))
        self.conn.execute("UPDATE sos_alerts SET delivery_status = 'SENT' WHERE id = ?", (a["id"],))
        self.assertIn("At 3:10 PM, you asked for help, and your guardian was told.",
                      self.say("tell me about my day", T(18)))

    def test_note_voice_and_ask(self):
        self.assertEqual(self.say("add to my diary", T(10)),
                         "What should I write in your diary? Say for example: I paid the milkman 60 rupees.")
        self.assertEqual(self.say("Riya called from Pune", T(10, 1)), "Okay, I wrote it in your diary: riya called from pune.")
        self.assertIn("At 10:01 AM, you noted: riya called from pune.", self.say("my diary", T(12)))

    def test_ask_note_then_command_is_not_a_note(self):
        self.say("make a note", T(10))
        self.assertIsNone(self.say("where is my phone", T(10, 1)))
        self.assertEqual(store.notes(self.conn, DAY, DAY + 86400), [])

    def test_hinglish_note(self):
        out = self.say("diary mein likho ki maine doodhwale ko 60 rupaye diye", T(9))
        self.assertTrue(out.startswith("Okay, I wrote it in your diary: maine doodhwale"), out)
        self.assertEqual(self.d.spending(T(12)), "At 9 AM, you noted: maine doodhwale ko 60 rupaye diye.")

    def test_delete_notes(self):
        self.say("note that the plumber came", T(9))
        self.say("note that I paid 50 rupees for vegetables", T(10))
        self.assertEqual(self.say("delete my diary notes", T(11)), "Okay, I deleted today's 2 diary notes.")
        self.assertEqual(self.say("clear my diary", T(11)), "There are no diary notes today.")

    def test_guardian_note(self):
        self.d.add_note("Physiotherapy at 11, went well", T(12))
        self.assertIn("your guardian noted: Physiotherapy at 11, went well.", self.say("tell me about my day", T(13)))

    def test_note_cleaning(self):
        self.assertEqual(store.clean_note("  paid. 60 rupees!  \x00"), "paid, 60 rupees")
        self.assertEqual(store.clean_note("x" * 500), "x" * store.NOTE_MAX)
        self.assertEqual(store.clean_note(" . ! "), "")


class ReadingTests(Base):
    def test_chunks_and_more(self):
        for i in range(10):
            self.say(f"note that thing number {i}", T(8, i))
        out = self.say("tell me about my day", T(12))
        self.assertEqual(out.count("you noted"), 6)
        self.assertTrue(out.endswith("There are 4 more. Say: tell me more."))
        more = self.say("tell me more", T(12, 1))
        self.assertEqual(more.count("you noted"), 4)
        self.assertTrue(more.endswith("That's all."))
        self.assertIsNone(self.say("tell me more", T(12, 2)))

    def test_more_expires(self):
        for i in range(10):
            self.say(f"note that thing number {i}", T(8, i))
        self.say("tell me about my day", T(12))
        self.assertIsNone(self.say("tell me more", T(12, 10)))

    def test_yesterday(self):
        self.say("note that the gas man came", T(10, day=-1))
        self.assertIn("Here is yesterday. At 10 AM, you noted: the gas man came.", self.say("what happened yesterday", T(9)))
        self.assertIn("Here is yesterday.", self.say("kal kya hua tha", T(9)))
        self.assertTrue(self.say("aaj kya kya hua", T(9)).startswith("I have nothing in your diary for today"))

    def test_medicine_later_today(self):
        self.rem.handle("remind me at 9 pm to take my medicine", T(10))
        self.assertEqual(self.say("did i take my medicine", T(12)),
                         "Not yet. Your reminder to take your medicine is at 9 PM.")

    def test_medicine_hindi_question(self):
        self.done_reminder("take my bp tablet", T(9))
        self.assertTrue(self.say("kya maine aaj dawai li", T(12)).startswith("Yes. At 9:01 AM, you took your bp tablet."))
        self.assertTrue(self.say("क्या मैंने दवाई ली", T(12)).startswith("Yes."))

    def test_not_diary(self):
        for t in ("what happened", "what changed", "who was here today", "where is my phone", "what did you see",
                  "remind me to take my medicine at 9 pm", "pay 100 rupees", "how much is this note",
                  "did my payment go through", "what did i do with my keys", "read this", "help me", "done",
                  "this is my diary", "where is my diary", "more", "tell me more", "next", "find my diary"):
            self.assertIsNone(self.say(t, T(12)), t)


class NightlyTests(Base):
    def setUp(self):
        super().setUp()
        self.say("note that the plumber came", T(10))

    def test_said_once_at_the_time(self):
        self.assertEqual(self.say("tell me about my day every night at 9", T(12)),
                         "Okay. Every night at 9 PM, I'll tell you about your day.")
        self.assertIsNone(self.d.tick(T(20, 59)))
        out = self.d.tick(T(21))
        self.assertTrue(out.startswith("Good evening. Here is your day."), out)
        self.d._checked = -1e9
        self.assertIsNone(self.d.tick(T(21, 5)))

    def test_waits_for_silence_and_not_quiet(self):
        self.d.set_nightly(True, 21 * 60)
        self.assertIsNone(self.d.tick(T(21), can_speak=False))
        self.assertIsNone(self.d.tick(T(21), quiet=True))
        self.assertTrue(self.d.tick(T(21, 1)))

    def test_skipped_when_asked_just_before(self):
        self.d.set_nightly(True, 21 * 60)
        self.say("tell me about my day", T(20, 30))
        self.assertIsNone(self.d.tick(T(21)))

    def test_off_and_times(self):
        self.d.set_nightly(True, 21 * 60)
        self.assertEqual(self.say("stop reading my diary at night", T(12)), "Okay, I won't read your diary at night.")
        self.assertFalse(self.d.nightly()[0])
        self.assertIsNone(self.d.tick(T(21)))
        self.assertTrue(self.say("tell me about my day every night at 7 am", T(12)).startswith("I can read your diary"))
        self.assertEqual(self.say("read my diary every night", T(12)),
                         "Okay. Every night at 9 PM, I'll tell you about your day.")

    def test_night_time_parse(self):
        self.assertEqual(_night_time("every night at 9"), 21 * 60)
        self.assertEqual(_night_time("every night at 10:30 pm"), 22 * 60 + 30)
        self.assertEqual(_night_time("every night at nine"), 21 * 60)
        self.assertEqual(_night_time("roz raat 8 baje diary sunana"), 20 * 60)
        self.assertEqual(_night_time("every night at 9 am"), -1)
        self.assertIsNone(_night_time("every night"))

    def test_not_said_late_or_empty(self):
        self.d.set_nightly(True, 18 * 60)
        self.assertIsNone(self.d.tick(T(22)))          # more than 3 hours late
        c2 = make_db()
        self.addCleanup(c2.close)
        d2 = Diary(c2)
        d2.set_nightly(True, 21 * 60)
        self.assertIsNone(d2.tick(T(21)))              # nothing to say


class HindiTests(Base):
    def test_whole_day_translates(self):
        face(self.conn, "Riya")
        seen(self.conn, "Riya", T(16))
        self.done_reminder("take my medicine", T(9))
        self.done_reminder("call mom", T(18))
        upi_store.add_confirmation(self.conn, Confirmation("paid", "250.00", "Sharma Stores"), T(13))
        self.say("note that I paid 60 rupees for milk", T(8))
        out = self.say("tell me about my day", T(20))
        hi = M.translate(out, "hindi")
        self.assertIsNotNone(hi, out)
        self.assertIn("आपने दवाई ली", hi)
        self.assertIn("sharma stores को 250 रुपये दिए", hi)
        self.assertIn("कुल 310 रुपये", hi)

    def test_fixed_replies_translate(self):
        for t in ("I have nothing in your diary for today yet. I write down reminders you finish, people I recognise, "
                  "payments, and notes you ask me to keep.",
                  "Okay, I won't read your diary at night.", "What should I write in your diary? Say for example: "
                  "I paid the milkman 60 rupees.", "There are 4 more. Say: tell me more.", "That's all."):
            self.assertIsNotNone(M.translate(t, "hindi"), t)


class DashboardTests(Base):
    def test_api(self):
        from portal import api
        api.migrate(self.conn)
        self.say("note that the plumber came", T(10))
        ctx = api.Ctx(self.conn, ":memory:", query={"day": "today"}, now=T(12))
        out = api.diary_get(ctx)
        self.assertEqual(out["label"], "Today")
        self.assertEqual(out["entries"][0]["group"], "note")
        nid = out["entries"][0]["note_id"]
        ctx.body = {"text": "Doctor visit went fine"}
        out = api.diary_note_add(ctx)
        self.assertEqual(len(out["entries"]), 2)
        out = api.diary_note_delete(ctx, nid)
        self.assertEqual(len(out["entries"]), 1)
        ctx.body = {"on": True, "time": "21:30"}
        self.assertEqual(api.diary_nightly_set(ctx)["nightly"], {"on": True, "time": "21:30"})
        ctx.body = {"on": True, "time": "09:00"}
        with self.assertRaises(api.ApiError):
            api.diary_nightly_set(ctx)
        for bad in ("2027-01-01", "nonsense", "2026-02-30x"):
            with self.assertRaises(api.ApiError):
                api.diary_get(api.Ctx(self.conn, ":memory:", query={"day": bad}, now=T(12)))
        self.assertEqual(api.diary_get(api.Ctx(self.conn, ":memory:", query={"day": "2026-12-20"}, now=T(12)))["offset"], -1)
        ctx.body = {"text": "   "}
        with self.assertRaises(api.ApiError):
            api.diary_note_add(ctx)


class SourcesTests(unittest.TestCase):
    def test_empty_database(self):
        conn = sqlite3.connect(":memory:")
        self.addCleanup(conn.close)
        d = Diary(conn)
        self.assertTrue(d.handle("tell me about my day", T(12)).startswith("I have nothing"))
        self.assertEqual(collect.gather(conn, DAY, DAY + 86400), [])

    def test_broken_source_does_not_hide_the_rest(self):
        conn = make_db()
        self.addCleanup(conn.close)
        d = Diary(conn)
        conn.execute("DROP TABLE upi_confirmations")
        conn.execute("CREATE TABLE upi_confirmations (nonsense TEXT)")
        d.handle("note that the plumber came", T(10))
        self.assertIn("plumber", d.handle("tell me about my day", T(12)))


if __name__ == "__main__":
    unittest.main()


class RoutingTests(unittest.TestCase):
    def test_diary_after_sos_and_reminders_before_upi(self):
        import os
        root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        src = open(os.path.join(root, "sense_master.py"), encoding="utf-8").read()
        body = src[src.index("def answer_voice_query"):]
        diary_at = body.index("day_diary.handle(user_text")
        self.assertLess(body.index("routine.handle(user_text, current_time, requests_only=True)"), diary_at)
        self.assertLess(diary_at, body.index("upi_help.handle(user_text"))
        guard = body.rindex("if not answers.is_sos_command(user_text)", 0, diary_at)
        self.assertLess(diary_at - guard, 200)
        self.assertIn("day_diary.tick(", src)
