"""phone_home.py with made-up people who walk through the home of the map: do they arrive, does SENSE know where they
are, and does it learn? Everything is as inexact as with a real phone.

    python -m unittest test_home
"""
import math
import os
import re
import sqlite3
import sys
import time
import types
import unittest
from unittest import mock

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(os.path.dirname(HERE), "app", "src", "main", "python"), os.path.dirname(os.path.dirname(HERE))]
import memory_db  # noqa: E402
import phone_home  # noqa: E402
from mapping.floorplan import FloorPlan  # noqa: E402
from mapping.rooms import Rooms  # noqa: E402
from mapping.schema import migrate  # noqa: E402

wrap = phone_home.wrap
LOOK_S = 0.25


class World:
    """A person with a phone in the home of the map, and SENSE's program as far as phone_home.py needs it."""

    def __init__(self, seed, start, compass_off=None, conn=None, stride=None, moved=None, blind=False):
        self.rng = rng = np.random.default_rng(seed)
        self.plan = FloorPlan.load()
        self.now = 1.7e9 + seed * 1e6
        self.x, self.y = np.array(self.plan.pos[start], float) + rng.normal(0, 0.4, 2)
        self.facing = float(rng.uniform(-180, 180))
        self.zero, self.drift = float(rng.uniform(-180, 180)), 0.0
        self.compass_off = rng.normal(0, 20) if compass_off is None else compass_off
        self.stride = rng.uniform(0.9, 1.1) if stride is None else stride        # steps of the map in one of theirs
        self.made, self.part, self.said, self.blind = 0, 0.0, [], blind
        conn = conn or sqlite3.connect(":memory:")
        migrate(conn)
        maps = types.SimpleNamespace(plan=self.plan, rooms=Rooms(conn, lambda: self.now), teach=None, tour=[],
                                     current_room=lambda now: None)
        self.searched = []
        self.program = types.SimpleNamespace(
            home_map=maps, known_objects={}, known_people={}, speak=self.said.append, answer_voice_query=lambda t: self.said.append("?" + t),
            guide=types.SimpleNamespace(active=False, stop=lambda *_: None), ALLOWED_ITEMS={1: "couch", 2: "bottle", 3: "tv"},
            start_find=lambda text, now, walk=True: self.searched.append(text), find_target=lambda text: None)
        bridge = types.SimpleNamespace(steps=lambda: self.made, turned=lambda: self.facing - self.zero + self.drift,
                                       north=lambda: self.facing - self.plan.north_from_up + self.compass_off)
        ways = types.SimpleNamespace(works=lambda: False, metres=lambda box: None)
        with self.clock():
            self.home = phone_home.Home(self.program, bridge, ways, seed)
        self.things = [(k, x, y) for k in ("couch", "bed", "tv", "refrigerator", "toilet", "sink", "oven", "dining table")
                       for _, x, y in self.home.on_the_map(k)]
        if moved:
            kind, x, y = moved
            self.things = [t for t in self.things if t[0] != kind] + [moved]

    def clock(self):
        return mock.patch.object(phone_home.time, "time", lambda: self.now)

    def room(self, x, y):
        d = [(math.dist(self.plan.pos[s], (x, y)), self.plan.room_of(s)) for s in self.plan.adj]
        return min(d)[1]

    def sees(self):
        """The camera sees 54 degrees, things in the same room up to 5 m away, and sometimes nothing."""
        out = []
        if self.blind:
            return out
        for kind, x, y in self.things:
            far = math.dist((x, y), (self.x, self.y))
            aside = wrap(math.degrees(math.atan2(x - self.x, y - self.y)) - self.facing)
            if abs(aside) < 30 and 0.5 < far < 5 / 0.65 and self.room(x, y) == self.room(self.x, self.y) and self.rng.random() < 0.5:
                out.append((kind, None, aside + self.rng.normal(0, 4), far * 0.65 * self.rng.normal(1, 0.12)))
        if self.rng.random() < 0.01:                                 # something taken for something else
            out.append((str(self.rng.choice(["couch", "tv", "bed"])), None, self.rng.uniform(-25, 25), self.rng.uniform(1, 4)))
        return out

    def _free(self, x, y):
        return self.home.me.off_the_way(np.array([[x, y]]))[0] < 2.2

    def tick(self, turn=0.0, walk=False):
        """A quarter of a second. Returns what SENSE says."""
        self.now += LOOK_S
        self.facing += turn + self.rng.normal(0, 1.0)
        self.drift += self.rng.normal(0, 0.03)
        if walk:
            self.part += 1.7 * LOOK_S
            if self.part >= 1:
                self.part -= 1
                r = math.radians(self.facing + self.rng.normal(0, 4))
                x, y = self.x + self.stride * math.sin(r), self.y + self.stride * math.cos(r)
                if self._free(x, y):
                    self.made += 1
                    self.x, self.y = x, y
                else:                                                # a wall: SENSE says stop, and they turn along it
                    side = next((a for a in (20, -20, 40, -40, 60, -60, 90, -90) if self._free(
                        self.x + math.sin(math.radians(self.facing + a)), self.y + math.cos(math.radians(self.facing + a)))), 0)
                    self.facing += side
        with self.clock():
            things = self.sees()
            self.home.seen_now = (self.now, [(n, o, 0, 0) for n, o, _, _ in things])
            made = self.home.look(self.now, things)
            return self.home.say(self.now, made)

    def ask(self, text):
        n = len(self.said)
        with self.clock(), mock.patch.object(memory_db, "find_latest_memory", lambda name: None):
            self.home.hear(text)
        return " ".join(self.said[n:])

    def follow(self, words, seconds=150):
        """Does what SENSE says until it arrives. Returns the last sentence."""
        turning, walking, end = 0.0, False, self.now + seconds
        heard = [words]
        while self.now < end:
            for part in re.split(r"(?<=\.) ", words or ""):
                back = re.match(r"First stand with your back to (?:the |your )?(.+), and stand still", part)
                if back:
                    from mapping.floorplan import DIRS
                    side = self.plan.places[back[1].lower() if back[1].lower() in self.plan.places else "my " + back[1].lower()]["side"]
                    turning, walking = wrap(DIRS[side] + 180 - self.facing + self.rng.normal(0, 12)), False
                    continue
                angle = next((a for w, a in (("Turn around", 180), ("Turn halfway", 45), ("Turn sharp", 135), ("Turn right", 90),
                                             ("Turn left", 90)) if part.startswith(w)), None)
                if angle is not None:
                    side = -1 if "left" in part.split(",")[0] else 1
                    turning, walking = side * angle * self.rng.uniform(0.75, 1.2), False
                elif "slowly" in part:
                    turning, walking = 400.0, False
                elif part.startswith("Walk"):
                    walking = True
            if words and ("arrived" in words or "stopped" in words or "already" in words) or self.searched:
                return heard
            turn = math.copysign(min(abs(turning), 15 if abs(turning) < 200 else 9), turning)
            turning -= turn
            words = self.tick(turn, walking and not turning)
            if words:
                heard.append(words)
        return heard

    def away(self, goal):
        g = self.plan.find(goal)
        return math.dist((self.x, self.y), self.plan.pos[g.stand])


STARTS = ("gate", "hall_c8", "hall_w2", "kitchen_5", "myroom_6", "parents_6")
GOALS = ("kitchen", "main gate", "my room", "balcony", "stove", "parents' room", "my bed", "couch")


class Going(unittest.TestCase):
    def test_from_a_known_place(self):
        """'I am at the main gate.' 'Take me to the kitchen.' No compass, nothing recognised on the way."""
        bad, n = [], 0
        for seed in range(int(os.environ.get("SENSE_WALKS", 24))):
            w = World(seed, "gate", blind=seed % 2 == 1)
            self.assertIn("main gate", w.ask("I am at the main gate"))
            goal = GOALS[seed % len(GOALS)]
            if goal in ("main gate", "couch"):
                continue
            n += 1
            heard = w.follow(w.ask(f"take me to the {goal}"))
            if w.away(goal) > (4.2 if w.blind else 3.2) or "arrived" not in heard[-1]:
                bad.append((seed, goal, round(w.away(goal), 1), heard))
        self.assertLessEqual(len(bad), n // 10, bad)

    def test_from_an_unknown_place(self):
        """SENSE has just been started somewhere in the home. It looks around first."""
        bad, tests = [], int(os.environ.get("SENSE_WALKS", 24))
        for seed in range(tests):
            w = World(seed, STARTS[seed % len(STARTS)])
            goal = GOALS[(seed // 2) % len(GOALS)]
            heard = w.follow(w.ask(f"take me to the {goal}"), 240)
            there = min(w.away(g) for g in (("hall sofa", "parents' sofa") if goal == "couch" else (goal,)))
            if there > 3 and not w.searched:
                bad.append((seed, goal, round(there, 1), heard))
        self.assertLessEqual(len(bad), tests // 6, bad)

    def test_the_couch_is_no_endless_search(self):
        w = World(3, "gate")
        w.ask("i am at the main gate")
        self.assertRegex(w.ask("take me to the couch"), "I take you to the hall sofa, about .* steps")
        w.home.guide = None
        w.home.seen_now = (w.now, [("couch", None, 0, 2.0)])
        with w.clock():
            pass
        self.assertRegex(w.ask("take me to the sofa"), "hall sofa|^$")


class Learning(unittest.TestCase):
    def test_a_moved_fridge_and_a_bottle(self):
        import collections
        w = World(5, "hall_c8")
        x, y = w.plan.pos["hall_w2"]
        w.things = [t for t in w.things if t[0] != "tv"] + [("tv", x - 1.0, y - 5.0), ("bottle", x + 1.0, y)]
        w.ask("i am in the hall")
        seen = collections.Counter()
        for goal in ("corner table", "main gate", "balcony", "kitchen", "corner table", "pillar", "corner table") * 2:
            w.follow(w.ask(f"take me to the {goal}"))
            seen[goal] += w.home.me.known()
        tv = [s for s in w.home.known.spots("tv", "thing")]
        self.assertTrue(any(math.dist((s[3], s[4]), (x - 1.0, y - 5.0)) < 2.5 for s in tv), tv)
        bottle = w.home.known.spots("bottle")
        self.assertTrue(bottle and math.dist(bottle[0][3:5], (x + 1.0, y)) < 3, bottle)
        self.assertGreater(len(w.home.known.ways()), 4)
        self.assertRegex(w.ask("what have you learned"), "TV.*bottle.*stretch")
        w.follow(w.ask("take me to the kitchen"))
        w.follow(w.ask("take me to the bottle"))
        self.assertIn("find bottle", w.searched)
        # the next day SENSE still knows it
        conn = w.program.home_map.rooms.conn
        again = World(6, "kitchen_5", conn=conn)
        self.assertEqual(len(again.home.known.spots("bottle")), 1)

    def test_things_that_were_put_somewhere(self):
        """Said by the user or by the guardian: remembered, told, led to, and looked for there."""
        from phone_home import kept
        self.assertEqual(kept("remember i am keeping the keys on the tv cabinet"), [("keys", "on the tv cabinet")])
        self.assertEqual(kept("remember i am keeping the keys on the tv cabinet i am keeping the bottle on the couch"),
                         [("keys", "on the tv cabinet"), ("bottle", "on the couch")])
        self.assertEqual(kept("remember that i have kept his glasses in the drawer and his wallet under the pillow"),
                         [("glasses", "in the drawer"), ("wallet", "under the pillow")])
        self.assertEqual(kept("i've put my phone next to the bed"), [("phone", "next to the bed")])
        for other in ("remember to call mom at 5", "remember the doctor is at 5", "what is on the table", "where are my keys",
                      "remind me to take my keys", "this is my laptop", "i am in the kitchen", "take me to the kitchen", "pay 200"):
            self.assertEqual(kept(other), [], other)
        w = World(2, "gate")
        looked = []
        w.home.scan = lambda name, now: looked.append(name) or f"I look for your {name}."
        self.assertRegex(w.ask("Remember, I am keeping the keys on the TV cabinet. I am keeping the bottle on the couch"),
                         "your keys are on the TV cabinet and your bottle is on the couch")
        self.assertRegex(w.ask("where is my keys"), "You told me just now: your keys are on the TV cabinet. Say, take me to my keys")
        self.assertRegex(w.ask("where is the bottle"), "your bottle is on the couch")
        self.assertRegex(w.ask("what did I keep on the tv cabinet"), "your keys are on the TV cabinet")
        w.ask("i am at the main gate")
        heard = w.follow(w.ask("take me to the tv cabinet"))
        self.assertRegex(heard[-1], "arrived.*TV cabinet.*You told me: your keys are on the TV cabinet.*do you see my keys", heard)
        self.assertEqual(looked, [])
        self.assertRegex(w.ask("do you see keys"), "I look for your keys")
        self.assertRegex(w.ask("do you see the keys here"), "I look for your keys")
        w = World(3, "gate", conn=w.program.home_map.rooms.conn)      # the next day
        w.home.scan = lambda name, now: looked.append(name) or f"I look for your {name}."
        w.ask("i am at the main gate")
        heard = w.follow(w.ask("take me to my keys"))
        self.assertRegex(heard[-1], "arrived.*TV cabinet.*I look for your keys", heard)
        w.ask("I kept the keys in the kitchen")                      # moved: the last word counts
        self.assertRegex(w.ask("where are the keys"), "your keys are in the kitchen")
        for other in ("do you see anyone", "what do you see", "is the gas on", "remember to call mom at 5"):
            w.home.scan = lambda name, now: None
            self.assertEqual(w.ask(other), "?" + other)

    def test_words(self):
        w = World(1, "gate")
        self.assertIn("Find my bottle", w.ask("what can you do"))
        self.assertRegex(w.ask("find my keys"), "I don't know where your keys are. When you put them down, say, remember")
        self.assertRegex(w.ask("I put my keys on the corner table"), "your keys are on the corner table")
        self.assertRegex(w.ask("where are my keys"), "You told me .*keys are on the corner table")
        w.ask("i am at the main gate")
        for other in ("this is my laptop", "this is my cup", "what do you see", "read this", "who is here", "help me"):
            self.assertRegex(w.ask(other), r"^\?", other)                 # SENSE's own answers
        self.assertRegex(w.ask("take me to my keys"), "I take you to your keys, about")
        self.assertRegex(w.ask("stop"), "stopped the way to your keys")
        self.assertRegex(w.ask("where am i"), "You are in the hall, near the main gate")
        self.assertRegex(w.ask("remember this place as the shoe corner"), "shoe corner")
        w.ask("i am in the kitchen")
        self.assertRegex(w.ask("take me to the shoe corner"), "Okay, the shoe corner. You are in the kitchen. Turn slowly")
        self.assertRegex(w.ask("i am at the door of the kitchen"), "at the kitchen door. I take you to the shoe corner, about")
        self.assertRegex(w.ask("i am at the door of my room"), "at your room door")
        w.ask("stop")
        self.assertRegex(w.ask("take me to the washroom"), "(parents'|your) washroom")
        w.ask("stop")
        for other in ("what do you see", "this is my laptop", "read this", "find my bottle", "who is here", "is the gas on",
                      "remind me at 8 to take my medicine", "help me", "my phone from the back", "what is in the kitchen"):
            self.assertEqual(w.ask(other), "?" + other)


if __name__ == "__main__":
    unittest.main()
