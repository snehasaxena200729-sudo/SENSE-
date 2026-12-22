"""Tests for lostfound/: 'where did I leave my keys?' and 'take me to my phone'.

    python -m unittest lostfound.tests.test_lostfound
"""

import contextlib
import io
import sqlite3
import unittest

import mapping
from mapping.floorplan import FloorPlan

import lostfound
from lostfound import GO, THERE, YES, LostFound, Sighting, parse
from lostfound import guide as G
from lostfound.places import goal_for

PLAN = FloorPlan.load()


class Clock:
    def __init__(self):
        self.t = 1_800_000_000.0

    def __call__(self):
        return self.t


def quiet(fn, *a, **kw):
    with contextlib.redirect_stdout(io.StringIO()):
        return fn(*a, **kw)


class Phrases(unittest.TestCase):
    def test_go_item(self):
        for text, item in [
            ("take me to my phone", "my phone"), ("Take me to my phone.", "my phone"),
            ("guide me back to where I left my keys", "my keys"), ("lead me to where my bottle is", "my bottle"),
            ("how do i get to my remote", "my remote"), ("walk me to the cup", "the cup"),
            ("can you please take me to where you last saw my wallet", "my wallet"),
            ("take me to my keys please", "my keys"), ("help me get to my bag", "my bag"),
            ("bring me to the laptop", "the laptop"), ("take me back to where i put my glasses", "my glasses"),
        ]:
            self.assertEqual(parse(text), (GO, item), text)

    def test_there_and_yes(self):
        for text in ["take me there", "take me to it", "go there", "ok take me there", "show me the way",
                     "take me to where it is", "take me to where i left it", "wahan le chalo", "मुझे वहाँ ले चलो"]:
            self.assertEqual(parse(text), (THERE, None), text)
        for text in ["yes", "Yes please.", "haan", "okay", "sure", "go ahead"]:
            self.assertEqual(parse(text), (YES, None), text)

    def test_hinglish_and_hindi(self):
        self.assertEqual(parse("mere phone tak le chalo"), (GO, "my phone"))
        self.assertEqual(parse("मेरे फोन तक ले चलो"), (GO, "my phone"))
        self.assertEqual(parse("meri chabi ke paas le chalo"), (GO, "my keys"))
        self.assertEqual(parse("paani ki botal tak le chalo"), (GO, "water bottle"))

    def test_not_ours(self):
        for text in ["what time is it", "where is my phone", "find my phone", "read this", "kitchen le chalo",
                     "", "   ", "this is my bottle", "who is here", "remind me to take medicine at 9"]:
            self.assertIsNone(parse(text), text)


class Places(unittest.TestCase):
    def test_surface_in_room(self):
        self.assertEqual(goal_for(PLAN, "my room", "bed").name, "my bed")
        self.assertEqual(goal_for(PLAN, "parents' room", "bed").name, "parents' bed")
        self.assertEqual(goal_for(PLAN, "my room", "table").name, "my study table")
        self.assertEqual(goal_for(PLAN, "parents' room", "couch").name, "parents' sofa")
        self.assertEqual(goal_for(PLAN, "hall", "couch").name, "hall")      # hall sofa or the wooden sofa
        self.assertEqual(goal_for(PLAN, "kitchen", None, "refrigerator").name, "kitchen fridge")
        self.assertEqual(goal_for(PLAN, "kitchen", None, "sink").name, "kitchen sink")

    def test_no_guess(self):
        g = goal_for(PLAN, "hall", "table")        # corner, wooden and computer table
        self.assertEqual((g.kind, g.name), ("room", "hall"))
        self.assertEqual(goal_for(PLAN, "kitchen").kind, "room")
        self.assertIsNone(goal_for(PLAN, "garage"))
        self.assertIsNone(goal_for(PLAN, None))

    def test_aliases(self):
        self.assertEqual(goal_for(PLAN, "rasoi").name, "kitchen")
        self.assertEqual(goal_for(PLAN, "sneha's room", "bed").name, "my bed")
        self.assertEqual(goal_for(PLAN, "mummy papa room").name, "parents' room")

    def test_never_a_door(self):
        for room in PLAN.rooms.values():
            for s in (None, "table", "bed", "couch", "desk"):
                g = goal_for(PLAN, room["name"], s)
                self.assertNotIn("door", g.name)
                self.assertNotIn("gate", g.name)


class RoomFreshness(unittest.TestCase):
    def test_room_tag_must_belong_to_last_sighting(self):
        self.assertEqual(G.room_for(1000, {"room_name": "kitchen", "seen_at": 1000}), "kitchen")
        self.assertEqual(G.room_for(1050, {"room_name": "kitchen", "seen_at": 1000}), "kitchen")
        self.assertIsNone(G.room_for(2000, {"room_name": "kitchen", "seen_at": 1000}))
        self.assertIsNone(G.room_for(1000, None))
        self.assertIsNone(G.room_for(None, {"room_name": "kitchen", "seen_at": 1000}))

    def test_anchor_must_be_fresh(self):
        rec = {"name": "my phone", "last_seen": 5000, "status": "OUT_OF_VIEW"}
        old = {"seen_at": 1000, "surface": "bed"}
        s = lostfound.make_sighting(rec, "your phone", {"room_name": "my room", "seen_at": 5000}, old, "on the bed")
        self.assertEqual(s.room, "my room")
        self.assertIsNone(s.surface)
        self.assertIsNone(s.place_words)
        new = {"seen_at": 4990, "surface": "bed"}
        s = lostfound.make_sighting(rec, "your phone", {"room_name": "my room", "seen_at": 5000}, new, "on the bed")
        self.assertEqual((s.surface, s.place_words), ("bed", "on the bed"))


class Walks(unittest.TestCase):
    def setUp(self):
        self.clock = Clock()
        self.home = mapping.HomeMap(sqlite3.connect(":memory:"), "s", clock=self.clock, plan=PLAN)
        self.lf = LostFound(self.home, clock=self.clock)

    def sighting(self, **kw):
        base = dict(name="my phone", spoken="your phone", seen_at=self.clock() - 7200, status="OUT_OF_VIEW",
                    room="kitchen", place_words="on the table", surface="table")
        base.update(kw)
        return Sighting(**base)

    def test_take_me_to_my_phone_walks_and_hands_over(self):
        s = self.sighting()
        r = quiet(self.lf.handle, "take me to my phone", self.clock(), 0.0, lambda w: s)
        self.assertTrue(r.startswith("Your phone was in the kitchen, on the table, 2 hours ago."), r)
        self.assertIn("I'll take you to the kitchen slab.", r)
        self.assertIn("Where are you now?", r)
        quiet(self.home.guide, "at the main gate", self.clock(), 0.0)
        for _ in range(6):
            if not self.home.nav.busy:
                break
            quiet(self.home.guide, "next", self.clock(), 0.0)
        self.assertFalse(self.home.nav.busy)
        self.assertEqual(self.home.nav.arrived, "kitchen slab")
        self.clock.t += 1
        self.assertEqual(quiet(self.lf.poll, self.clock()), "my phone")
        self.assertEqual(self.home.current_room(self.clock())["name"], "kitchen")
        self.assertIsNone(self.lf.poll(self.clock()))           # only once

    def test_offer_then_take_me_there(self):
        s = self.sighting(room="my room", surface="bed", place_words="on the bed")
        self.assertIn("take me there", self.lf.offer(s, "kitchen", self.clock()))
        self.clock.t += 20
        r = quiet(self.lf.handle, "take me there", self.clock(), 0.0, lambda w: s, cur_room="kitchen")
        self.assertIn("I'll take you to your bed.", r)
        self.assertIn("You seem to be in the kitchen. Where in it?", r)

    def test_offer_expires(self):
        s = self.sighting()
        self.lf.offer(s, None, self.clock())
        self.clock.t += G.YES_S + 1
        self.assertIsNone(quiet(self.lf.handle, "yes", self.clock(), 0.0, lambda w: s))
        self.lf.offer(s, None, self.clock())
        self.clock.t += G.OFFER_S + 1
        self.assertIsNone(quiet(self.lf.handle, "take me there", self.clock(), 0.0, lambda w: s))
        self.assertFalse(self.home.nav.busy)

    def test_no_offer_no_there(self):
        self.assertIsNone(self.lf.handle("take me there", self.clock(), 0.0, lambda w: None))
        self.assertIsNone(self.lf.handle("yes", self.clock(), 0.0, lambda w: None))

    def test_leaves_other_answers_alone(self):
        s = self.sighting()
        self.assertIsNone(self.lf.handle("take me to my phone", self.clock(), 0.0, lambda w: lostfound.VISIBLE))
        self.assertIsNone(self.lf.handle("take me to my phone", self.clock(), 0.0, lambda w: None))
        self.assertIsNone(self.lf.handle("take me to my phone", self.clock(), 0.0, lambda w: self.sighting(room=None)))
        self.assertIsNone(self.lf.handle("take me to the kitchen", self.clock(), 0.0, lambda w: s))
        self.assertIsNone(self.lf.handle("what time is it", self.clock(), 0.0, lambda w: s))
        self.assertFalse(self.home.nav.busy)

    def test_same_room(self):
        here = self.sighting(has_direction=True)
        self.assertIsNone(self.lf.handle("take me to my phone", self.clock(), 0.0, lambda w: here,
                                         cur_room="kitchen"))
        self.assertEqual(self.lf.offer(here, "kitchen", self.clock()), "")
        # after a restart there is no direction: walk to the place in this room
        restarted = self.sighting(has_direction=False)
        r = quiet(self.lf.handle, "take me to my phone", self.clock(), 0.0, lambda w: restarted, cur_room="kitchen")
        self.assertIn("kitchen slab", r)
        # ...but never to the room you are already in
        room_only = self.sighting(has_direction=False, surface=None, place_words=None)
        self.assertIsNone(self.lf.handle("take me to my phone", self.clock(), 0.0, lambda w: room_only,
                                         cur_room="rasoi"))

    def test_stop_means_no_camera_search(self):
        s = self.sighting()
        quiet(self.lf.handle, "take me to my phone", self.clock(), 0.0, lambda w: s)
        quiet(self.home.guide, "stop", self.clock(), 0.0)
        self.assertIsNone(self.lf.poll(self.clock()))

    def test_another_destination_cancels(self):
        s = self.sighting()
        quiet(self.lf.handle, "take me to my phone", self.clock(), 0.0, lambda w: s)
        quiet(self.home.guide, "stop", self.clock(), 0.0)
        quiet(self.home.handle, "take me to the stove from the main gate", self.clock())
        self.assertIsNone(self.lf.poll(self.clock()))
        self.assertIsNone(self.lf.active)

    def test_busy_directions_get_words_first(self):
        s = self.sighting()
        quiet(self.home.handle, "take me to the stove from the main gate", self.clock())
        self.assertIsNone(self.lf.handle("take me to my phone", self.clock(), 0.0, lambda w: s))

    def test_honesty(self):
        gone = self.sighting(status="GONE")
        r = quiet(self.lf.handle, "take me to my phone", self.clock(), 0.0, lambda w: gone)
        self.assertIn("It disappeared while I was watching, so it may have been moved.", r)
        self.home.nav.reset()
        keys = self.sighting(name="my keys", spoken="your keys", seen_at=self.clock() - 20 * 3600, status="VISIBLE")
        r = quiet(self.lf.handle, "take me to my keys", self.clock(), 0.0, lambda w: keys)
        self.assertTrue(r.startswith("Your keys were in the kitchen"), r)
        self.assertIn("That was a while ago, so they may have moved.", r)

    def test_forget(self):
        s = self.sighting()
        self.lf.offer(s, None, self.clock())
        self.lf.forget("My Phone")
        self.assertIsNone(self.lf.handle("take me there", self.clock(), 0.0, lambda w: s))

    def test_errors_never_escape(self):
        def boom(_):
            raise RuntimeError("database gone")
        self.assertIsNone(quiet(self.lf.handle, "take me to my phone", self.clock(), 0.0, boom))
        lf = LostFound(object())                   # no home map at all
        self.assertIsNone(lf.handle("take me to my phone", 0.0, 0.0, lambda w: self.sighting()))
        self.assertIsNone(lf.poll(0.0))
        self.assertEqual(lf.offer(self.sighting(), None, 0.0), "")


class Stress(unittest.TestCase):
    def test_short_stress_run(self):
        import os
        import sys
        sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "tools"))
        import stress_lostfound
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(stress_lostfound.main(["400", "--seed", "3"]), 0)


if __name__ == "__main__":
    unittest.main()
