"""Floor plan and "take me to the kitchen" directions (mapping/floorplan.py, navigate.py).

    python -m unittest mapping.tests.test_navigation
"""

import copy
import json
import os
import sqlite3
import tempfile
import unittest

import mapping
from mapping.floorplan import DEFAULT_PATH, FloorPlan, PlanError, _main as plan_main
from mapping.navigate import Navigator


def load_data():
    with open(DEFAULT_PATH, encoding="utf-8") as f:
        return json.load(f)


class Clock:
    def __init__(self, t=1_000_000.0):
        self.t = t

    def __call__(self):
        return self.t


class PlanTests(unittest.TestCase):
    def setUp(self):
        self.plan = FloorPlan.load()

    def test_sneha_plan_loads_and_every_room_reaches_every_room(self):
        self.assertEqual(set(self.plan.rooms), {"hall", "kitchen", "my room", "parents' room"})
        for a in self.plan.rooms.values():
            for b in self.plan.rooms.values():
                r = self.plan.route(a.get("door") or a["stand"], b["stand"])
                self.assertGreaterEqual(r.total_steps, 0)

    def test_check_command(self):
        import contextlib
        import io
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(plan_main(["check"]), 0)
            self.assertEqual(plan_main(["nonsense"]), 2)
        self.assertIn("main gate", load_data()["places"])
        self.assertIn("OK: ", out.getvalue())

    def test_main_gate_to_kitchen_is_about_twelve_steps(self):
        # Sneha: "approx 11 12 steps from main door to kitchen door"
        gate = self.plan.find("main gate")
        r = self.plan.route(gate.stand, "kitchen_door", start_facing=0)
        self.assertEqual(r.total_steps, 11)
        self.assertEqual([l.dir for l in r.legs], [0, 45])     # straight on to the pillar, then half right

    def test_pillar_to_kitchen_is_half_right(self):
        # Sneha: "from the pillar kitchen is 45 degree right and then 7 8 steps straight"
        p = self.plan.find("pillar")
        r = self.plan.route(p.stand, "kitchen_door", start_facing=p.facing)
        self.assertEqual([(l.dir, l.steps) for l in r.legs], [(45, 7)])

    def test_sketch_distances(self):
        p = self.plan
        self.assertEqual(p.route("kitchen_door", "kitchen_9", 90).total_steps, 9)    # door -> sink
        self.assertEqual(p.route("myroom_door", "myroom_10", 90).total_steps, 10)    # door -> mother's cupboard
        self.assertEqual(p.route("parents_door", "parents_6", 90).total_steps, 6)    # door -> study table
        self.assertEqual(p.route("parents_6", "parents_12", 180).total_steps, 6)     # table -> washroom door

    def test_rooms_of_spots(self):
        self.assertEqual(self.plan.room_of("kitchen_5"), "kitchen")
        self.assertEqual(self.plan.room_of("myroom_wash"), "my room")
        self.assertEqual(self.plan.room_of("gate"), "hall")
        self.assertEqual(self.plan.room_of("kitchen_door"), "hall")          # standing in the doorway

    def test_names(self):
        f = self.plan.find
        self.assertEqual(f("the kitchen").name, "kitchen")
        self.assertEqual(f("rasoi").name, "kitchen")
        self.assertEqual(f("Sneha's room").name, "my room")
        self.assertEqual(f("parents room").name, "parents' room")
        self.assertEqual(f("mummy papa room").name, "parents' room")
        self.assertEqual(f("main door").name, "main gate")
        self.assertEqual(f("the temple").name, "mandir")
        self.assertEqual(f("gas stove").name, "stove")
        self.assertEqual(f("kitchn").name, "kitchen")                         # misheard
        self.assertEqual(f("washroom").kind, "ambiguous")
        self.assertEqual(f("bedroom").options, ("my room", "parents' room"))
        self.assertIsNone(f("garage"))

    def test_object_words_stay_with_find(self):
        exclude = {"bed", "door", "phone", "chair", "table", "tv", "couch", "sofa"}  # "where is the sofa" (manager adds sofa)
        for w in ("bed", "door", "phone", "chair", "table", "tv", "couch", "my phone", "sink", "fridge", "sofa"):
            self.assertIsNone(self.plan.find(w, exclude=exclude), w)

    def test_pick(self):
        opts = ("my washroom", "parents' washroom")
        pick = self.plan.pick
        self.assertEqual(pick(opts, "mine"), "my washroom")
        self.assertEqual(pick(opts, "my one"), "my washroom")
        self.assertEqual(pick(opts, "my parents"), "parents' washroom")
        self.assertEqual(pick(opts, "mummy papa wala"), "parents' washroom")
        self.assertEqual(pick(opts, "the second one"), "parents' washroom")
        self.assertIsNone(pick(opts, "banana"))

    def test_bad_plans_are_refused(self):
        good = load_data()
        bad = copy.deepcopy(good)
        bad["walks"][0][1] = "north-ish"
        self.assertRaises(PlanError, FloorPlan, bad)
        bad = copy.deepcopy(good)
        bad["walks"][0][2] = 0
        self.assertRaises(PlanError, FloorPlan, bad)
        bad = copy.deepcopy(good)
        bad["walks"].append(["island_a", "up", 2, "island_b"])
        self.assertRaises(PlanError, FloorPlan, bad)
        bad = copy.deepcopy(good)
        bad["places"]["stove"]["stand"] = "nowhere"
        self.assertRaises(PlanError, FloorPlan, bad)
        bad = copy.deepcopy(good)
        bad["ambiguous"]["bedroom"] = ["my room", "the moon"]
        self.assertRaises(PlanError, FloorPlan, bad)

    def test_plan_file_from_environment(self):
        d = tempfile.mkdtemp()
        path = os.path.join(d, "plan.json")
        data = load_data()
        data["walks"][0][2] = 5
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f)
        old = os.environ.get("SENSE_HOME_PLAN")
        os.environ["SENSE_HOME_PLAN"] = path
        try:
            self.assertEqual(FloorPlan.load().route("gate", "hall_pillar", 0).total_steps, 5)
        finally:
            if old is None:
                os.environ.pop("SENSE_HOME_PLAN")
            else:
                os.environ["SENSE_HOME_PLAN"] = old


class NavigatorTests(unittest.TestCase):
    def setUp(self):
        self.plan = FloorPlan.load()
        self.nav = Navigator(self.plan)

    def go(self, goal, start=None, current_room=None, heading=0.0, now=0.0):
        return self.nav.go(self.plan.find(goal), self.plan.find(start) if start else None,
                           heading, now, current_room=current_room)

    def ready(self, heading=0.0, now=0.0):
        return self.nav.control("ready", heading, now)

    def feed(self, samples):
        """[(time, heading)] -> cues spoken"""
        out = []
        for t, h in samples:
            c = self.nav.observe(h, t)
            if c:
                out.append(c)
        return out

    def test_gate_to_kitchen(self):
        first = self.go("kitchen", "main gate")
        self.assertEqual(first, "Okay, the kitchen, about 12 steps away. Stand with your back to the main gate. "
                                "Then say ready.")
        self.assertEqual(self.feed([(0.5, 90), (2.0, 90), (3.0, 90)]), [])   # getting into place: no cues
        first = self.ready()
        self.assertEqual(first, "Okay. Walk straight about 4 steps, to the pillar. "
                                "Then turn halfway to your right.")
        # the camera often under-reads a turn: 30 of the 45 degrees, held, is enough
        cues = self.feed([(0.5, 0), (2.0, 0), (4.0, 30), (4.3, 31), (4.6, 32)])
        self.assertEqual(len(cues), 1)
        self.assertEqual(cues[0], "Good. Now walk about 7 steps, through the kitchen door. "
                                  "Then turn halfway to your right.")
        cues = self.feed([(5.0, 30), (6.0, 30), (8.0, 62), (8.3, 62), (8.6, 62)])
        self.assertEqual(cues, ["Good. Now walk 1 step. That is the kitchen. Then say I'm here."])
        self.assertEqual(self.nav.control("how many steps left", 62, 9), "1 step left to the kitchen.")
        self.assertEqual(self.nav.control("I'm here", 62, 9), "You have arrived in the kitchen.")
        self.assertFalse(self.nav.busy)

    def test_okay_before_a_next_word(self):
        # field test 17 Dec: "Okay, start." fell out of the directions to the question code
        self.go("kitchen", "main gate")
        self.assertIn("Walk straight", self.nav.control("Okay, start.", 0.0, 0.0))
        self.assertIsNone(self.nav.control("okay where is my phone", 0.0, 1.0))   # still passed on

    def test_a_wobble_is_not_a_turn(self):
        self.go("kitchen", "main gate")
        self.ready()
        self.assertEqual(self.feed([(2.0, 40), (2.3, 5), (2.6, 42), (2.9, 5), (3.2, 20), (3.5, 20)]), [])
        self.assertEqual(self.nav.i, 1)

    def test_no_turn_taken_in_the_first_second(self):
        self.go("kitchen", "main gate", heading=0.0, now=5.0)
        self.ready(0.0, 10.0)
        self.assertEqual(self.feed([(10.1, 45), (10.3, 45), (10.45, 45)]), [])
        self.assertEqual(len(self.feed([(10.6, 45), (11.1, 45)])), 1)

    def test_wrong_way_warned_once(self):
        self.go("kitchen", "main gate")
        self.ready()
        cues = self.feed([(2.0, -90), (2.4, -90), (2.8, -90), (3.5, -90), (4.0, -90)])
        self.assertEqual(cues, ["Other way. Turn right."])
        self.assertEqual(len(self.feed([(5.0, 90), (5.7, 90)])), 1)        # then the right way works

    def test_first_turn_then_opposite_turn(self):
        # from the doorway of my room, facing out: straight, left, left ... ; a start
        # that begins with a turn must see that turn before the next one counts
        first = self.go("hall sofa", "mandir")                # facing the mandir: turn right first
        self.assertIn("Stand facing the mandir.", first)
        self.assertEqual(self.ready(), "Okay. Turn right. Then walk about 3 steps. Then turn left.")
        step = self.nav.steps[1]
        self.assertEqual(step.targets, [90.0, 0.0])
        self.assertEqual(self.feed([(2.0, 0), (2.7, 0), (3.4, 0)]), [])    # not turned yet: nothing
        self.feed([(4.0, 90), (4.7, 90)])                                   # the first turn
        self.assertEqual(self.nav.i, 1)
        cues = self.feed([(6.0, 0), (6.7, 0)])                              # then the left turn
        self.assertEqual(len(cues), 1)
        self.assertEqual(self.nav.i, 2)

    def test_a_missed_first_turn_does_not_block(self):
        self.go("parents' sofa", "hall sofa")                 # turn left, walk 9, then turn right
        self.assertTrue(self.ready().startswith("Okay. Turn left."))
        self.assertEqual(self.nav.steps[1].targets, [-90.0, 0.0])          # back to the start heading: must wait
        self.go("main gate", "my bed")                        # turn left, walk, then turn around
        self.ready()
        targets = self.nav.steps[1].targets
        if abs(targets[-1]) > 45:                                          # the final turn alone counts
            self.assertEqual(len(self.feed([(3.0, targets[-1]), (3.7, targets[-1])])), 1)

    def test_misheard_ready_and_garbage(self):
        """Mac, 18 Dec: 'ready' came back misspelled or as a long made-up sentence."""
        for heard in ("Reddy.", "ready ready", "I am redy", "Yeah.", "Already."):
            with self.subTest(heard=heard):
                self.go("kitchen", "main gate")
                self.assertIn("Walk straight", self.nav.control(heard, 0, 1))
                self.nav.reset()
        self.go("kitchen", "main gate")
        self.assertIsNone(self.nav.control("where is the red bottle", 0, 1))
        for heard in ("not ready", "wait", "red", "then...", "Good idea.", "hmm"):
            with self.subTest(heard=heard):     # stays in the directions, does not move on
                self.assertEqual(self.nav.control(heard, 0, 1),
                                 "I'm still giving directions. Say next, repeat, or stop.")
        for heard in ("read this", "who is here", "be quiet", "what time is it", "this is Sneha"):
            with self.subTest(heard=heard):     # real commands still go through
                self.assertIsNone(self.nav.control(heard, 0, 1))
        garbage = ("Ahhhhh, he is at a easy spot like this. It's the red man from a pedal guard "
                   "handle for wearing-off space all rear...")
        self.assertEqual(self.nav.control(garbage, 0, 1), "Sorry, I didn't catch that. Say ready, repeat, or stop.")
        self.assertTrue(self.nav.busy)
        self.assertIn("Walk straight", self.nav.control("ready", 0, 2))

    def test_repeat_next_stop(self):
        first = self.go("stove", "main gate")
        self.assertEqual(self.nav.control("repeat", 0, 1), self.nav.steps[0].text)
        self.assertIn(self.nav.control("say that again", 0, 1), first)
        self.assertIn("Okay. Walk straight", self.nav.control("I'm ready", 0, 2))
        nxt = self.nav.control("next", 0, 2)
        self.assertIn("Good. Now walk about 7 steps, through the kitchen door", nxt)
        last = self.nav.control("next", 0, 2)
        self.assertIn("The stove will be on your right", last)
        self.assertIn("kitchen cupboard is on your left", last)
        self.assertEqual(self.nav.control("stop", 0, 3), "Okay, I stopped the directions to the stove.")
        self.assertFalse(self.nav.busy)
        self.assertIsNone(self.nav.control("next", 0, 4))                   # idle: not ours

    def test_unrelated_words_pass_through_while_guiding(self):
        self.go("kitchen", "main gate")
        for t in ("what is in front of me", "where is my phone", "read this", "who is here"):
            self.assertIsNone(self.nav.control(t, 0, 1), t)
        self.assertTrue(self.nav.busy)

    def test_which_one(self):
        self.assertEqual(self.go("washroom"), "Which washroom: your washroom or your parents' washroom?")
        reply = self.nav.control("my parents one", 0, 1)
        self.assertIn("parents' washroom", reply)
        self.assertIn("Where are you now?", reply)
        reply = self.nav.control("I'm at the main gate", 0, 2)
        self.assertIn("Okay, your parents' washroom", reply)
        self.assertEqual(self.nav.state, "guiding")

    def test_which_one_gives_up_after_two_misses(self):
        self.go("bedroom")
        self.assertIn("Please say", self.nav.control("banana", 0, 1))
        self.assertIsNone(self.nav.control("banana", 0, 2))
        self.assertFalse(self.nav.busy)

    def test_where_are_you(self):
        self.assertIn("Where are you now?", self.go("kitchen"))
        self.assertIn("Where are you now?", self.go("kitchen", current_room="hall"))   # where in the hall?
        self.assertIn("Sorry, which place", self.nav.control("the moon", 0, 1))
        self.assertIn("stopped the directions", self.nav.control("mars", 0, 2))
        self.assertFalse(self.nav.busy)
        self.go("kitchen")
        self.assertIn("Where in the hall", self.nav.control("in the hall", 0, 1))
        self.assertIn("1 step away", self.nav.control("near the mandir", 0, 2))   # beside the kitchen door

    def test_where_answer_is_forgiving(self):
        # Sneha's Mac: "take me to the kitchen" -> "where are you now?" -> "balcony door"
        for answer in ("balcony door", "Balcony, door.", "the balkony door", "balcony", "Bulkony dor",
                       "I'm at the balcony door", "बालकनी", "बालकनी के दरवाज़े पर", "balcony ke darwaze par"):
            with self.subTest(answer):
                self.go("kitchen")
                reply = self.nav.control(answer, 0, 1)
                self.assertIsNotNone(reply)
                self.assertIn("Stand facing the balcony door", reply)
        for answer, place in (("mandeer", "Stand facing the mandir"), ("मंदिर के पास", "Stand facing the mandir"),
                              ("the piller", "Stand next to the pillar, with it on your right")):
            self.go("kitchen")
            self.assertIn(place, self.nav.control(answer, 0, 1))
        self.go("kitchen")
        self.assertIn("Sorry, which place", self.nav.control("door", 0, 1))      # too vague to guess

    def test_from_the_room_you_are_in(self):
        first = self.go("kitchen", current_room="my room")
        self.assertIn("You seem to be in your room. Where in it?", first)
        first = self.nav.control("the door", 0, 1)
        self.assertIn("Go to the door of your room and stand in the doorway, facing out of the room.", first)
        self.go("stove", current_room="kitchen")
        first = self.nav.control("door", 0, 1)
        self.assertIn("facing into the room", first)
        self.assertIn("Walk straight about 5 steps", self.ready())

    def test_already_there(self):
        self.assertEqual(self.go("kitchen", current_room="kitchen"), "You are already in the kitchen.")
        self.assertEqual(self.go("mandir", "mandir"), "You are already at the mandir. It is in front of you.")
        self.assertFalse(self.nav.busy)

    def test_arrival_seen_by_camera(self):
        self.go("kitchen", "main gate")
        self.ready()
        self.assertIsNone(self.nav.observe(0, 1, room_seen="kitchen"))     # not on the last leg yet
        self.nav.control("next", 90, 1)
        self.nav.control("next", 90, 1)
        self.assertEqual(self.nav.observe(90, 2, room_seen="Kitchen"), "Yes, this looks like the kitchen. You have arrived.")
        self.assertFalse(self.nav.busy)

    def test_quiet_end_after_five_idle_minutes(self):
        self.go("kitchen", "main gate", now=0)
        self.assertIsNone(self.nav.observe(0, 301))
        self.assertFalse(self.nav.busy)


class HomeMapNavigationTests(unittest.TestCase):
    def setUp(self):
        self.clock = Clock()
        self.home = mapping.HomeMap(sqlite3.connect(":memory:"), "run1", clock=self.clock)

    def say(self, text, known=(), heading=0.0):
        return self.home.handle(text, self.clock(), known_names=set(known), heading=heading)

    def test_plan_is_loaded(self):
        self.assertIsNotNone(self.home.nav)

    def test_take_me_to_kitchen_from_gate(self):
        reply = self.say("Take me to the kitchen from the main gate.")
        self.assertIn("about 12 steps", reply)      # 11 to the kitchen door, 1 more inside
        self.assertIn("Walk straight", self.home.guide("ready", self.clock(), 0.0))
        self.clock.t += 2
        cue = None
        for k in range(4):
            self.clock.t += 0.4
            cue = cue or self.home.observe(None, None, None, 45.0, False, self.clock(), can_speak=True)
        self.assertIn("Now walk about 7 steps, through the kitchen door", cue)
        self.home.guide("next", self.clock(), 90.0)
        self.assertEqual(self.home.guide("I'm here", self.clock(), 90.0), "You have arrived in the kitchen.")

    def test_cue_waits_until_sense_may_speak(self):
        self.say("take me to the kitchen from the main gate")
        self.home.guide("ready", self.clock(), 0.0)
        self.clock.t += 2
        for _ in range(4):
            self.clock.t += 0.4
            self.assertIsNone(self.home.observe(None, None, None, 45.0, False, self.clock(), can_speak=False))
        self.clock.t += 20                                      # a long alert: the cue is kept
        self.assertIn("Now walk", self.home.observe(None, None, None, 45.0, False, self.clock(), can_speak=True))

    def test_other_wordings(self):
        for text in ("guide me to the mandir", "how do I get to my room", "I want to go to the kitchen",
                     "navigate to the parents room", "take me to the stove", "lead me to the main door"):
            self.home.nav.reset()
            self.assertIsNotNone(self.say(text), text)

    def test_existing_commands_untouched(self):
        for text in ("take me to my phone", "take me to the door", "take me to the bed", "take me to the chair",
                     "where is my phone", "what is in front of me", "next", "repeat", "stop"):
            self.assertIsNone(self.say(text), text)
        self.assertIsNone(self.say("take me to the mandir", known={"mandir"}))   # a thing named mandir wins
        self.assertIsNone(self.home.guide("next", self.clock()))                  # idle

    def test_rooms_not_in_plan_keep_phase0_reply(self):
        self.assertIn("I don't know the garage yet", self.say("take me to the garage"))

    def test_guide_is_quiet_while_teaching(self):
        self.say("This room is the study")
        self.assertIsNotNone(self.home.teach)
        self.assertIsNone(self.home.guide("stop", self.clock()))

    def test_current_room_starts_from_its_door(self):
        self.say("This room is the kitchen")          # registers + starts teaching
        self.say("cancel")
        reply = self.say("take me to my room")
        self.assertIn("seem to be in the kitchen", reply)   # you may not be at the door: ask
        reply = self.say("at the door")
        self.assertIn("door of the kitchen", reply)

    def test_current_room_resolves_bed(self):
        n = Navigator(FloorPlan.load())
        self.assertIn("Where in it", n.go(FloorPlan.load().find("kitchen"), current_room="my room"))
        self.assertIn("Stand facing your bed", n.control("i am on the bed"))

    def test_no_plan_file_means_phase0(self):
        old = os.environ.get("SENSE_HOME_PLAN")
        os.environ["SENSE_HOME_PLAN"] = "/nonexistent/plan.json"
        try:
            home = mapping.HomeMap(sqlite3.connect(":memory:"), "r", clock=self.clock)
        finally:
            if old is None:
                os.environ.pop("SENSE_HOME_PLAN")
            else:
                os.environ["SENSE_HOME_PLAN"] = old
        self.assertIsNone(home.nav)
        self.assertIn("I don't know the kitchen yet", home.handle("take me to the kitchen", self.clock()))


class AnyStartTests(unittest.TestCase):
    """Sneha, 16 Dec: 'I am in the room on the bed' gave no directions."""

    def setUp(self):
        self.plan = FloorPlan.load()

    def ask(self, answer, goal="kitchen", then=None):
        n = Navigator(self.plan)
        n.go(self.plan.find(goal))
        out = n.control(answer)
        if then is not None:
            out = n.control(then)
        return n, out

    def test_bed_asks_which_then_starts(self):
        n, out = self.ask("bed")
        self.assertIn("Which bed", out)
        n2, out2 = self.ask("bed", then="mine")
        self.assertEqual(n2.state, "guiding")
        self.assertIn("your bed", out2)

    def test_room_on_bed_sentence(self):
        for said in ("i am in room bed", "i'm in the room on the bed"):
            n, out = self.ask(said)
            self.assertIn("Which bed", out, said)
            n, out = self.ask(said, then="my parents bed")
            self.assertIn("parents' bed", out)

    def test_room_word_resolves_the_place(self):
        cases = {"in parents room on the bed": "parents' bed", "on the bed in my room": "your bed",
                 "i am in the hall on the sofa": "hall sofa", "sitting on the sofa in parents room": "parents' sofa"}
        for said, want in cases.items():
            n, out = self.ask(said)
            self.assertEqual(n.state, "guiding", said)
            self.assertIn(want, out, said)

    def test_in_my_room_starts_at_its_door(self):
        n, out = self.ask("in my room")
        self.assertEqual(n.state, "guiding")
        self.assertIn("door of your room", out)

    def test_every_place_and_room_works_as_a_start_for_every_goal(self):
        names = [r["name"] for r in self.plan.rooms.values() if r.get("door")] + \
                [p["name"] for p in self.plan.places.values()]
        goals = [r["name"] for r in self.plan.rooms.values()] + [p["name"] for p in self.plan.places.values()]
        for start in names:
            for goal in goals:
                if start == goal:
                    continue
                n = Navigator(self.plan)
                n.go(self.plan.find(goal))
                out = n.control(start)
                self.assertTrue(out, (start, goal))
                if "already" in out:
                    continue
                self.assertEqual(n.state, "guiding", (start, goal, out))

    def test_ready_in_devanagari(self):
        n, _ = self.ask("main gate")
        self.assertEqual(n.i, 0)
        n.control("रेडी", 0.0, 10.0)
        self.assertGreater(n.i, 0)
        from mapping.navigate import clean
        self.assertEqual(clean("यहाँ"), "")          # "here" in Hindi is not "haan"


class DriftTests(unittest.TestCase):
    """The camera heading drifts while you walk between turns (re-measured while steady)."""

    def test_overshoot_then_short_turn_is_noticed(self):
        from mapping.navigate import Step
        n = Navigator(FloorPlan.load())
        n.state, n.goal = "guiding", FloorPlan.load().find("kitchen")
        n.steps = [Step("turn right, walk, turn 45 left", [90.0, 45.0]), Step("end", [], arrive=True)]
        n.remaining = [5, 0]
        n._start_step(0.0, 0.0)
        t, said = 0.0, None
        for _ in range(8):                         # turned right, but it reads 113
            t += 0.3
            n.observe(113.0, t)
        self.assertEqual(n.target_i, 1)
        for _ in range(10):                        # walking straight: heading steady at 113
            t += 0.3
            n.observe(113.0, t)
        for _ in range(6):                         # turns 45 left: reads 68 (only -22 from 90)
            t += 0.3
            said = n.observe(68.0, t) or said
        self.assertEqual(n.i, 1, said)

    def test_partial_turn_is_not_absorbed(self):
        from mapping.navigate import Step
        n = Navigator(FloorPlan.load())
        n.state, n.goal = "guiding", FloorPlan.load().find("kitchen")
        n.steps = [Step("turn 90 left", [-90.0]), Step("end", [], arrive=True)]
        n.remaining = [5, 0]
        n._start_step(0.0, 0.0)
        t = 0.0
        for _ in range(20):                        # turned 20 left and stopped
            t += 0.3
            n.observe(-20.0, t)
        self.assertEqual(n.ref, 0.0)               # still measured from where you started
        for _ in range(5):
            t += 0.3
            n.observe(-60.0, t)
        self.assertEqual(n.i, 1)


if __name__ == "__main__":
    unittest.main()


class FinishingATurnTests(unittest.TestCase):
    """Sneha's test (18 Dec): a turn counts at half of it, and the rest of that same
    turn was read as the wrong way for the next one ("Other way. Turn left.")."""

    def nav(self, steps):
        n = Navigator(FloorPlan.load())
        n.state, n.goal = "guiding", FloorPlan.load().find("kitchen")
        n.steps, n.remaining = steps, [5] * len(steps)
        n._start_step(0.0, 0.0)
        return n

    def ramp(self, n, headings, t):
        said = []
        for h in headings:
            t += 0.25
            c = n.observe(h, t)
            if c:
                said.append(c)
        return said, t

    def test_rest_of_a_right_turn_is_not_the_wrong_way_for_a_left(self):
        from mapping.navigate import Step
        n = self.nav([Step("turn sharp right", [135.0]), Step("walk, then turn left", [-90.0]),
                      Step("end", [], arrive=True)])
        # counted at 70 (half of it, held a moment), then the rest of the turn to 135
        said, t = self.ramp(n, list(range(0, 71, 10)) + [70] * 3 + list(range(80, 136, 10)) + [135] * 16, 0.0)
        self.assertEqual(said, ["walk, then turn left"])
        said, t = self.ramp(n, [120, 100, 80, 60, 45, 45, 45, 45], t)
        self.assertEqual(said, ["end"])

    def test_rest_of_a_turn_around_is_not_the_wrong_way(self):
        from mapping.navigate import Step
        n = self.nav([Step("turn around, walk, then turn right", [-180.0, -90.0]), Step("end", [], arrive=True)])
        said, t = self.ramp(n, list(range(0, 111, 10)) + [110] * 3 + list(range(120, 181, 10)) + [180] * 16, 0.0)
        self.assertEqual(said, [])
        said, t = self.ramp(n, [200, 230, 260, 270, 270, 270, 270], t)
        self.assertEqual(said, ["end"])

    def test_sharp_turn_is_not_cut_short_by_its_end_heading(self):
        """'Sharp right, then halfway left' ends facing right: passing 90 on the way
        to 135 must not skip the whole instruction."""
        from mapping.navigate import Step
        n = self.nav([Step("sharp right, walk, halfway left", [135.0, 90.0]), Step("end", [], arrive=True)])
        said, t = self.ramp(n, [0, 30, 60, 90, 90, 105, 120, 135] + [135] * 16, 0.0)
        self.assertEqual(said, [])
        self.assertEqual(n.i, 0)
        said, t = self.ramp(n, [120, 100, 90, 90, 90, 90], t)
        self.assertEqual(said, ["end"])

    def test_turns_in_plain_words(self):
        from mapping.floorplan import turn_words
        self.assertEqual(turn_words(90), "turn right")
        self.assertEqual(turn_words(-45), "turn halfway to your left")
        self.assertEqual(turn_words(135), "turn sharp right, between right and turning around")
        self.assertEqual(turn_words(180), "turn around")
        self.assertIsNone(turn_words(10))
        plan = FloorPlan.load()
        n = Navigator(plan)
        n.go(plan.find("main gate"), plan.find("kitchen door"), 0, 0)
        self.assertEqual(n.control("ready", 0, 0.1), "Okay. Turn right until the pillar is in front of you. "
                                                    "Then walk about 7 steps, to the pillar. "
                                                    "Then turn halfway to your left.")


class SnehaHallLayoutTests(unittest.TestCase):
    """Sneha (18 Dec): the balcony door is straight across from the kitchen door (6 steps),
    the diagonal to the kitchen door starts at the pillar, and her room door is in line
    with the corner table and the TV cabinet."""

    def walk(self, goal, start):
        plan = FloorPlan.load()
        nav = Navigator(plan)
        said = [nav.go(plan.find(goal), plan.find(start), 0, 0), nav.control("ready", 0, 0.1)]
        while nav.busy and "I'm here" not in said[-1]:
            said.append(nav.control("next", 0, 1))
        return said

    def test_gate_to_kitchen_door_and_back_mirror(self):
        there = self.walk("kitchen door", "main gate")
        self.assertIn("Walk straight about 4 steps, to the pillar. Then turn halfway to your right.", there[1])
        self.assertIn("walk about 7 steps", there[2])
        back = self.walk("main gate", "kitchen door")
        self.assertIn("Then walk about 7 steps, to the pillar. Then turn halfway to your left.", back[1])
        self.assertIn("walk about 4 steps. The main gate will be in front of you.", back[2])

    def test_balcony_door_straight_across_to_kitchen(self):
        said = self.walk("kitchen", "balcony door")
        self.assertEqual(said[1], "Okay. Turn around. Then walk about 7 steps, through the kitchen door. "
                                  "After 6 steps, the mandir is on your right. That is the kitchen. Then say I'm here.")

    def test_mandir_beside_the_kitchen_door(self):
        """Sneha (18 Dec): facing the kitchen door, the mandir is on your right."""
        plan = FloorPlan.load()
        mandir, door = plan.find("mandir"), plan.find("kitchen door")
        self.assertEqual(mandir.stand, door.stand)
        from mapping.floorplan import side_words
        self.assertEqual(side_words(mandir.side - door.side), "on your right")

    def test_my_room_door_past_the_tv_cabinet(self):
        said = self.walk("my room", "main gate")
        self.assertIn("to the corner table", said[1])
        self.assertIn("the tv cabinet is on your left", said[2])
        self.assertIn("through your room door", said[2])


class SnehasTwentiethDecTests(unittest.TestCase):
    """Sneha's walk on 20 Dec: parents' room to her room."""

    def setUp(self):
        from mapping.floorplan import FloorPlan
        from mapping.navigate import Navigator
        self.plan = FloorPlan.load()
        self.nav = Navigator(self.plan)

    def test_parents_room_to_my_room_turns_right(self):
        self.nav.go(self.plan.find("my room"), self.plan.find("parents' room"))
        self.assertEqual(self.nav.control("ready"),
                         "Okay. Walk straight about 3 steps, to the hall sofa. Then turn right.")
        self.assertEqual(self.nav.control("next"), "Good. Now walk about 10 steps. Then turn right.")

    def test_progress_tells_the_dashboard_the_words_and_the_steps(self):
        self.nav.go(self.plan.find("my room"), self.plan.find("parents' room"))
        self.nav.control("ready")
        said = self.nav.control("next")
        p = self.nav.progress()
        self.assertTrue(said.endswith(p["say"]), (said, p["say"]))
        self.assertEqual(p["legs"][:2], [3, 10])
        self.assertEqual(p["steps_left"], sum(p["legs"][p["leg"]:]))

    def test_spoken_correction(self):
        self.nav.go(self.plan.find("my room"), self.plan.find("parents' room"))
        self.nav.control("ready")
        self.assertEqual(self.nav.control("It's on the right idiot."),
                         "Sorry, my map may be wrong there. Turn right, then say next.")
        self.assertIsNone(self.nav.control("what is on my right"))
        self.assertTrue(self.nav.busy)
