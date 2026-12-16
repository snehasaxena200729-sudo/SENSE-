"""Tests for changes/ (change awareness).

    python -m pytest changes/tests
"""
import os
import sqlite3
import sys
import tempfile
import time
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)

import answers                                                     # noqa: E402
from changes import ChangeConfig, ChangeWatch, parse_since, since_words   # noqa: E402
from changes import rules                                          # noqa: E402
from whereabouts import WhereaboutsConfig, WhereaboutsTracker      # noqa: E402

W, H = 1280, 720
WCFG = WhereaboutsConfig()


def at(y, mo, d, h, mi=0):
    return time.mktime((y, mo, d, h, mi, 0, 0, 0, -1))


MORNING = at(2026, 12, 17, 8, 30)
EVENING = at(2026, 12, 17, 19, 0)


def obs(box, category, angle=0.0, zone="in front of you"):
    return {"box": box, "category": category, "world_angle": angle, "zone": zone,
            "x": (box[0] + box[2]) / 2, "y": (box[1] + box[3]) / 2, "dist_feet": None}


TABLE = (200, 300, 1000, 650)
BED = (100, 250, 1100, 700)
LAPTOP = (600, 380, 800, 450)


def phone_at(cx, bottom, w=60, h=40):
    return (cx - w / 2, bottom - h, cx + w / 2, bottom)


# ---------------------------------------------------------------------------
class TimeWordsTests(unittest.TestCase):
    def test_minutes(self):
        self.assertEqual(since_words(EVENING - 20 * 60, EVENING), "in the last 20 minutes")
        self.assertEqual(since_words(EVENING - 50, EVENING), "in the last 1 minute")

    def test_parts_of_today(self):
        self.assertEqual(since_words(MORNING, EVENING), "since this morning")
        self.assertEqual(since_words(at(2026, 12, 17, 14), EVENING), "since this afternoon")
        late = at(2026, 12, 17, 23, 30)
        self.assertEqual(since_words(at(2026, 12, 17, 18), late), "since this evening")
        self.assertEqual(since_words(at(2026, 12, 17, 1), MORNING), "since last night")

    def test_yesterday_and_older(self):
        self.assertEqual(since_words(at(2026, 12, 16, 22), MORNING), "since last night")
        self.assertEqual(since_words(at(2026, 12, 16, 10), MORNING), "since yesterday morning")
        self.assertEqual(since_words(at(2026, 12, 14, 10), MORNING), "since Monday")
        self.assertEqual(since_words(at(2026, 12, 1, 10), MORNING), "in the last 16 days")

    def test_parse_since(self):
        ts, words = parse_since("what changed since this morning?", EVENING)
        self.assertEqual((time.localtime(ts).tm_hour, words), (4, "since this morning"))
        self.assertEqual(parse_since("has anything moved since yesterday", EVENING)[1], "since yesterday")
        self.assertEqual(parse_since("what changed while I was away", EVENING)[0], EVENING - 86400)
        self.assertEqual(parse_since("did anything move this evening", MORNING)[1], "since yesterday evening")
        self.assertIsNone(parse_since("what changed", EVENING))


class IntentTests(unittest.TestCase):
    def test_change_questions(self):
        for q in ["what changed since this morning", "has anything moved?", "did anything move",
                  "what moved while I was away", "has anything been moved since yesterday",
                  "what changed while i was away"]:
            self.assertEqual(answers.classify_intent(q), "CHANGES", q)

    def test_not_stolen(self):
        self.assertEqual(answers.classify_intent("where is my phone"), "WHERE")
        self.assertEqual(answers.classify_intent("where was my phone before"), "PREVIOUS")
        self.assertEqual(answers.classify_intent("find my chair"), "FIND")

    def test_summary_with_since(self):
        evs = [{"name": "the chair", "type": "MOVED", "zone": "next to the table", "ts": 1}]
        self.assertEqual(answers.summarise_changes(evs, since="since this morning"),
                         "Since this morning, one thing changed: the chair was moved, now next to the table.")
        self.assertEqual(answers.summarise_changes([], since="since this morning"),
                         "Nothing has changed that I noticed since this morning.")
        self.assertEqual(answers.summarise_changes([]), "Nothing has changed that I noticed.")


# ---------------------------------------------------------------------------
class PeriodTests(unittest.TestCase):
    def test_changes_in_period(self):
        from changes import changes_in_period
        evs = [{"ts": 1, "name": "bottle", "type": "GONE", "zone": "on your left"},
               {"ts": 2, "name": "cup", "type": "GONE", "zone": "on your left"},
               {"ts": 3, "name": "cup", "type": "RETURNED", "zone": "on your left"},          # back, same place
               {"ts": 4, "name": "chair", "type": "MOVED", "zone": "next to the table", "detail": "from x"},
               {"ts": 5, "name": "chair", "type": "OUT_OF_VIEW", "zone": "next to the table"},  # turned away
               {"ts": 6, "name": "phone", "type": "APPEARED", "zone": "on your right"},
               {"ts": 7, "name": "remote", "type": "GONE", "zone": "ahead"},
               {"ts": 8, "name": "remote", "type": "RETURNED", "zone": "on the couch", "detail": "from ahead"}]
        out = [(e["name"], e["type"]) for e in changes_in_period(evs)]
        self.assertEqual(out, [("bottle", "GONE"), ("chair", "MOVED"), ("remote", "MOVED")])


class HindiQuestionTests(unittest.TestCase):
    """'subah se kya badla?' reaches the same answer as 'what changed since this morning?'"""

    def test_questions(self):
        import multilingual_commands as m
        cases = {"subah se kya badla": "what changed since this morning",
                 "कल से क्या बदला": "what changed since yesterday",
                 "kal raat se kuch hila?": "what changed since last night",
                 "आज क्या बदला": "what changed today",
                 "kya kuch khiska": "what changed",
                 "क्या बदला": "what changed"}
        for said, english in cases.items():
            self.assertEqual(m.normalise(said).text, english, said)
            self.assertEqual(answers.classify_intent(english), "CHANGES")
        self.assertEqual(parse_since("what changed since last night", EVENING)[1], "since last night")
        # "where did my phone get moved to?" is still a where-question
        self.assertEqual(m.normalise("mera phone kahan hataya").text, "where is my phone")


class RuleTests(unittest.TestCase):
    def test_surface(self):
        self.assertEqual(rules.surface_change({"surface": "table"}, {"surface": "bed"}), ("table", "bed"))
        self.assertIsNone(rules.surface_change({"surface": "table"}, {"surface": None}))
        self.assertIsNone(rules.surface_change({"surface": None}, {"surface": "bed"}))

    def test_left_landmark_needs_it_in_view_and_apart(self):
        old = {"landmark": "bed", "landmark_category": "bed"}
        chair = (1150, 300, 1270, 650)
        self.assertTrue(rules.left_landmark(old, chair, {"bed": ("bed", (0, 250, 500, 700))}, W, WCFG))
        self.assertFalse(rules.left_landmark(old, chair, {}, W, WCFG))                      # out of view
        renamed = {"brown bed": ("bed", (0, 250, 500, 700))}          # same bed, new colour name
        self.assertTrue(rules.left_landmark(old, chair, renamed, W, WCFG))
        two = dict(renamed, **{"white bed": ("bed", (600, 250, 900, 700))})
        self.assertFalse(rules.left_landmark(old, chair, two, W, WCFG))   # which bed? say nothing
        self.assertFalse(rules.left_landmark(old, chair, {"bed": ("bed", (900, 250, 1140, 700))}, W, WCFG))
        movable = {"landmark": "cup", "landmark_category": "cup"}
        self.assertFalse(rules.left_landmark(movable, chair, {"cup": ("cup", (0, 600, 50, 650))}, W, WCFG))

    def test_ambiguous(self):
        frame = {"chair": ("chair", (0, 0, 1, 1)), "chair 2": ("chair", (2, 0, 3, 1))}
        self.assertTrue(rules.ambiguous("chair", "chair", frame, False))
        self.assertFalse(rules.ambiguous("my chair", "chair", frame, True))

    def test_room(self):
        cfg = ChangeConfig()
        prev = {"room_id": 1, "room_name": "kitchen"}
        cur = {"id": 2, "name": "my room"}
        self.assertTrue(rules.room_change(prev, cur, "phone", False, cfg))
        self.assertFalse(rules.room_change(prev, cur, "chair", False, cfg))   # many chairs in a home
        self.assertTrue(rules.room_change(prev, cur, "bottle", True, cfg))    # your own bottle
        self.assertFalse(rules.room_change(prev, {"id": 1, "name": "kitchen"}, "phone", False, cfg))


# ---------------------------------------------------------------------------
class EndToEndTests(unittest.TestCase):
    """The real WhereaboutsTracker + ChangeWatch on one SQLite file, two runs."""

    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.conn = sqlite3.connect(os.path.join(self.dir, "mem.db"))
        self.said, self.logged, self.careful = [], [], []
        self.start_run("run1")

    def tearDown(self):
        self.conn.close()

    def start_run(self, session, room=None):
        self.tr = WhereaboutsTracker(self.conn, session)
        self.watch = ChangeWatch(session, log_event=lambda *a: self.logged.append(a),
                                 announce=lambda name, text, careful=False: (self.said.append(text),
                                                                             self.careful.append(careful)))
        self.tr.on_place = self.watch.on_anchor
        self.tr.room_fn = (lambda: room) if room is not None else None

    def feed(self, scene, t, n=6, step=0.5):
        for i in range(n):
            self.tr.observe(scene, t + i * step, W, H, True)

    def test_phone_moved_from_table_to_bed_overnight(self):
        self.feed({"Phone": obs(phone_at(500, 445), "phone"), "Table": obs(TABLE, "table")}, MORNING)
        self.start_run("run2")
        self.feed({"Phone": obs(phone_at(600, 520), "phone"), "Bed": obs(BED, "bed")}, EVENING)
        self.assertEqual(self.said, ["The phone has been moved since this morning: "
                                     "it was on the table, now it is on the bed."])
        ts, name, kind, zone, _, session, _, detail = self.logged[0]
        self.assertEqual((name, kind, zone, session, detail),
                         ("phone", "MOVED", "on the bed", "run2", "from on the table"))

    def test_first_look_sees_too_little(self):
        """After a restart the bed is detected a moment after the phone: the
        first, emptier look must not wipe out the place from before."""
        self.feed({"Phone": obs(phone_at(500, 445), "phone"), "Table": obs(TABLE, "table")}, MORNING)
        self.start_run("run2")
        self.feed({"Phone": obs(phone_at(600, 520), "phone")}, EVENING)            # bed not detected yet
        self.assertEqual(self.said, [])
        self.feed({"Phone": obs(phone_at(600, 520), "phone"), "Bed": obs(BED, "bed")}, EVENING + 4)
        self.assertEqual(len(self.said), 1)
        self.assertIn("it was on the table, now it is on the bed", self.said[0])

    def test_first_look_confirms_place(self):
        """Seen where it was: the 'before' place is let go, so a later move
        that SENSE watches is not reported as 'since this morning'."""
        scene = {"Phone": obs(phone_at(500, 445), "phone"), "Table": obs(TABLE, "table")}
        self.feed(scene, MORNING)
        self.start_run("run2")
        self.feed(scene, EVENING)
        self.feed({"Phone": obs(phone_at(600, 520), "phone", angle=40), "Bed": obs(BED, "bed")}, EVENING + 10)
        self.assertEqual(self.said, [])

    def test_moved_along_the_same_table(self):
        """The demo move: same table, but no longer next to the plant (still in view)."""
        plant = (520, 330, 620, 480)
        self.feed({"Phone": obs(phone_at(480, 470), "phone"), "Table": obs(TABLE, "table"),
                   "Plant": obs(plant, "plant")}, MORNING)
        self.assertEqual(self.tr.store.get("phone")["landmark"], "plant")
        self.start_run("run2")
        self.feed({"Phone": obs(phone_at(950, 470), "phone", zone="on your right"),
                   "Table": obs(TABLE, "table"), "Plant": obs(plant, "plant")}, EVENING)
        self.assertEqual(self.said, ["The phone has been moved since this morning: it was next to the plant, "
                                     "now it is on the table, on your right."])

    def test_your_phone_after_restart_looks_like_yours(self):
        """After a restart personal/ only says 'looks like yours'. The watch
        compares with YOUR phone's place, and says so without claiming it."""
        self.feed({"My Phone": obs(phone_at(500, 445), "phone"), "Table": obs(TABLE, "table")}, MORNING)
        self.start_run("run2")
        self.watch.anchor_of = self.tr.store.get
        self.watch.looks_like = lambda tid: {"my phone"} if tid == 7 else set()
        moved = obs(phone_at(600, 520), "phone")
        moved["tid"] = 7
        self.feed({"Blue Phone": moved, "Bed": obs(BED, "bed")}, EVENING)
        self.assertEqual(self.said, ["This morning, your phone was on the table. A phone that looks like yours "
                                     "is now on the bed. If it is yours, say: this is my phone."])
        self.assertEqual(self.logged, [])            # not a confirmed move: not in "what changed?"

    def test_looks_like_yours_but_yours_is_in_view(self):
        self.feed({"My Phone": obs(phone_at(500, 445), "phone"), "Table": obs(TABLE, "table")}, MORNING)
        self.start_run("run2")
        self.watch.anchor_of = self.tr.store.get
        self.watch.looks_like = lambda tid: {"my phone"}
        moved = obs(phone_at(600, 520), "phone")
        moved["tid"] = 7
        self.feed({"Blue Phone": moved, "My Phone": obs(phone_at(900, 520), "phone"), "Bed": obs(BED, "bed")}, EVENING)
        # your own phone (recognised, also on the bed now) is reported; the look-alike is not
        self.assertFalse(any("looks like yours" in t for t in self.said), self.said)

    def test_looks_like_two_of_yours_says_nothing(self):
        self.feed({"My Phone": obs(phone_at(500, 445), "phone"), "Table": obs(TABLE, "table")}, MORNING)
        self.start_run("run2")
        self.watch.anchor_of = self.tr.store.get
        self.watch.looks_like = lambda tid: {"my phone", "my old phone"}
        moved = obs(phone_at(600, 520), "phone")
        moved["tid"] = 7
        self.feed({"Blue Phone": moved, "Bed": obs(BED, "bed")}, EVENING)
        self.assertEqual(self.said, [])

    def chair_scene(self, chair_box, bed_box=None, table_box=None, extra=None):
        scene = {"Chair": obs(chair_box, "chair")}
        if bed_box:
            scene["Bed"] = obs(bed_box, "bed")
        if table_box:
            scene["Table"] = obs(table_box, "table")
        scene.update(extra or {})
        return scene

    def test_chair_moved_away_from_bed(self):
        bed = (500, 250, 1100, 700)
        self.feed(self.chair_scene((300, 330, 480, 690), bed_box=bed), MORNING)
        self.assertEqual(self.tr.store.get("chair")["landmark"], "bed")
        self.assertIsNone(self.tr.store.get("chair")["surface"])      # furniture: never "on" anything
        self.start_run("run2")
        self.feed(self.chair_scene((40, 330, 180, 690), bed_box=(800, 250, 1270, 700),
                                   table_box=(180, 380, 420, 690)), EVENING)
        self.assertEqual(len(self.said), 1)
        self.assertEqual(self.careful, [True])        # an obstacle in a new place: said even in quiet mode
        self.assertTrue(self.said[0].startswith("Careful, the chair has been moved since this morning: "
                                                "it was next to the bed, now it is to the left of the table."), self.said[0])

    def test_chair_still_next_to_bed_says_nothing(self):
        bed = (500, 250, 1100, 700)
        self.feed(self.chair_scene((300, 330, 480, 690), bed_box=bed), MORNING)
        self.start_run("run2")
        # seen from the other side: now RIGHT of the bed. Still next to it: no news.
        self.feed(self.chair_scene((820, 330, 1000, 690), bed_box=(200, 250, 800, 700)), EVENING)
        self.assertEqual(self.said, [])

    def test_landmark_out_of_view_says_nothing(self):
        self.feed(self.chair_scene((300, 330, 480, 690), bed_box=(500, 250, 1100, 700)), MORNING)
        self.start_run("run2")
        self.feed(self.chair_scene((300, 330, 480, 690), table_box=(500, 380, 900, 690)), EVENING)
        self.assertEqual(self.said, [])

    def test_two_chairs_is_ambiguous(self):
        self.feed(self.chair_scene((300, 330, 480, 690), bed_box=(500, 250, 1100, 700)), MORNING)
        self.start_run("run2")
        other = {"Chair 2": obs((1120, 330, 1270, 690), "chair")}
        self.feed(self.chair_scene((40, 330, 180, 690), bed_box=(500, 250, 1000, 700), extra=other), EVENING)
        self.assertEqual(self.said, [])

    def test_moved_while_watching_is_left_to_events(self):
        """Same run, a few seconds later: events.py already said 'was moved'."""
        self.feed({"Phone": obs(phone_at(500, 445), "phone"), "Table": obs(TABLE, "table")}, MORNING)
        self.feed({"Phone": obs(phone_at(600, 520), "phone", angle=40), "Bed": obs(BED, "bed")}, MORNING + 10)
        self.assertEqual(self.said, [])
        self.assertEqual(self.tr.store.get("phone")["surface"], "bed")

    def test_same_run_after_a_while(self):
        self.feed({"Phone": obs(phone_at(500, 445), "phone"), "Table": obs(TABLE, "table")}, EVENING - 1500)
        self.feed({"Phone": obs(phone_at(600, 520), "phone"), "Bed": obs(BED, "bed")}, EVENING)
        self.assertEqual(self.said, ["The phone was moved in the last 25 minutes: "
                                     "it was on the table, now it is on the bed."])

    def test_unchanged_says_nothing(self):
        scene = {"Phone": obs(phone_at(500, 445), "phone"), "Table": obs(TABLE, "table")}
        self.feed(scene, MORNING)
        self.start_run("run2")
        self.feed(scene, EVENING)
        self.assertEqual(self.said, [])

    def test_other_room_is_not_compared_by_anchor(self):
        """'the chair' in the kitchen and 'the chair' in the bedroom: two chairs."""
        self.start_run("run1", room=1)
        self.feed(self.chair_scene((300, 330, 480, 690), bed_box=(500, 250, 1100, 700)), MORNING)
        self.start_run("run2", room=2)
        self.feed(self.chair_scene((40, 330, 180, 690), bed_box=(800, 250, 1270, 700)), EVENING)
        self.assertEqual(self.said, [])

    def see_room(self, name, category, rooms, t0, prev, step=1.0):
        """Like sense_master: each second, on_room with the stored room, then the
        stored room is overwritten with the current one. rooms: list of (id, name)."""
        said = []
        for k, (rid, rname) in enumerate(rooms):
            t = t0 + k * step
            out = self.watch.on_room(name, category, prev, {"id": rid, "name": rname}, t)
            if out:
                said.append(out)
            prev = {"room_id": rid, "room_name": rname, "seen_at": t, "session_id": "run2"}
        return said

    def test_room_change(self):
        prev = {"room_id": 1, "room_name": "kitchen", "seen_at": MORNING, "session_id": "run1"}
        said = self.see_room("my bottle", "bottle", [(2, "my room")] * 10, EVENING, prev)
        self.assertEqual(said, ["Your bottle has been moved since this morning: "
                                "it was in the kitchen, now it is here in your room."])
        self.assertEqual(self.logged[-1][3], "in your room")
        self.assertEqual(self.logged[-1][7], "from in the kitchen")
        # said once, not again
        self.assertEqual(self.see_room("my bottle", "bottle", [(2, "my room")] * 10, EVENING + 20,
                                       dict(prev, session_id="run1")), [])

    def test_room_wrong_first_guess_says_nothing(self):
        """Right after a start the room guess is 'kitchen' for a moment, then
        settles on the bedroom where the laptop always was."""
        prev = {"room_id": 2, "room_name": "bedroom", "seen_at": MORNING, "session_id": "run1"}
        said = self.see_room("laptop", "laptop", [(1, "kitchen")] * 3 + [(2, "bedroom")] * 12, EVENING, prev)
        self.assertEqual(said, [])

    def test_room_carried_within_a_run_says_nothing(self):
        self.start_run("run2")
        prev = {"room_id": 1, "room_name": "kitchen", "seen_at": EVENING - 300, "session_id": "run2"}
        self.assertEqual(self.see_room("my phone", "phone", [(2, "my room")] * 12, EVENING, prev), [])

    def test_room_generic_chair_is_another_chair(self):
        prev = {"room_id": 1, "room_name": "kitchen", "seen_at": MORNING, "session_id": "run1"}
        self.assertEqual(self.see_room("chair", "chair", [(2, "my room")] * 12, EVENING, prev), [])

    def test_numbered_names_are_not_spoken(self):
        self.feed({"Phone 2": obs(phone_at(500, 445), "phone"), "Table": obs(TABLE, "table")}, MORNING)
        self.start_run("run2")
        self.feed({"Phone 2": obs(phone_at(600, 520), "phone"), "Bed": obs(BED, "bed")}, EVENING)
        self.assertTrue(self.said and self.said[0].startswith("The phone has been moved"), self.said)

    def test_no_new_place_still_logs_a_zone(self):
        bed = (500, 250, 1100, 700)
        self.feed(self.chair_scene((300, 330, 480, 690), bed_box=bed), MORNING)
        self.start_run("run2")
        chair = obs((40, 330, 180, 690), "chair", zone=None)
        self.feed({"Chair": chair, "Bed": obs(bed, "bed")}, EVENING)
        self.assertEqual(self.logged[0][3], "somewhere else")      # "Now it is somewhere else."

    def test_errors_never_escape(self):
        self.assertIsNone(self.watch.on_room("phone", "phone", {"room_id": 1}, None, EVENING))
        self.assertIsNone(self.watch.on_anchor("phone", "phone", {"seen_at": "x"}, {}, None, {}, W, EVENING))


class HindiTests(unittest.TestCase):
    """multilingual_tts.py says the change sentence in Hindi / Hinglish."""

    def test_chair(self):
        import multilingual_tts as m
        text = ("Careful, the chair has been moved since this morning: "
                "it was next to the bed, now it is to the left of the table.")
        self.assertEqual(m.translate(text, m.HINDI),
                         "सावधान, आज सुबह से कुर्सी अपनी जगह से हटाई गई है: "
                         "पहले वह बिस्तर के पास थी, अब मेज़ की बाईं ओर है।")
        self.assertEqual(m.translate(text, m.HINGLISH),
                         "Saavdhaan, aaj subah se kursi apni jagah se hatayi gayi hai: "
                         "pehle woh bistar ke paas thi, ab table ke baayin taraf hai.")

    def test_room_and_gender(self):
        import multilingual_tts as m
        self.assertEqual(m.translate("The phone was moved in the last 25 minutes: it was on the table, "
                                     "now it is here in your room.", m.HINDI),
                         "पिछले 25 मिनट में फोन अपनी जगह से हटाया गया है: पहले वह मेज़ पर था, "
                         "अब यहाँ आपके कमरे में है।")

    def test_what_changed_answer(self):
        import multilingual_tts as m
        evs = [{"name": "the chair", "type": "MOVED", "zone": "to the left of the table", "ts": 2},
               {"name": "the white cup", "type": "GONE", "zone": "on your left", "ts": 1}]
        text = answers.summarise_changes(evs, since="since this morning")
        self.assertEqual(m.translate(text, m.HINDI),
                         "आज सुबह से 2 बदलाव हुए: कुर्सी हटाई गई, अब मेज़ की बाईं ओर; सफ़ेद कप गायब हो गया।")
        self.assertEqual(m.translate(answers.summarise_changes(evs[:1]), m.HINGLISH),
                         "Ek badlaav hua: kursi hatayi gayi, ab table ke baayin taraf.")
        self.assertEqual(m.translate(answers.summarise_changes([], since="since yesterday"), m.HINDI),
                         "कल से मैंने कोई बदलाव नहीं देखा।")

    def test_colour_names(self):
        import multilingual_tts as m
        self.assertEqual(m.translate("I can see your blue bottle on your left.", m.HINDI),
                         "आपकी नीली बोतल आपकी बाईं ओर है।")
        self.assertEqual(m._noun("the black chair 2", m.HINGLISH), ("kaali kursi", "f"))

    def test_looks_like_yours(self):
        import multilingual_tts as m
        text = ("This morning, your phone was next to the green plant. A phone that looks like yours "
                "is now on the table, on your right. If it is yours, say: this is my phone.")
        self.assertEqual(m.translate(text, m.HINDI),
                         "आज सुबह आपका फोन हरे पौधे के पास था। आपके फोन जैसा एक फोन अब मेज़ पर, "
                         "आपकी दाईं ओर है। अगर यह आपका फोन है, तो बोलिए: this is my phone।")

    def test_unknown_part_stays_english(self):
        import multilingual_tts as m
        self.assertIsNone(m.translate("The blue widget has been moved since Monday.", m.HINDI))
        self.assertIsNone(m.translate("The phone has been moved since this morning: "
                                      "it was on the shelf, now it is on the bed.", m.HINDI))


if __name__ == "__main__":
    unittest.main()
