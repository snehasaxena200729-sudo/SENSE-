"""The home as shapes for the 3D map (mapping/home_model.py) and "what is in the kitchen".

    python -m unittest mapping.tests.test_home_model
"""

import json
import os
import sqlite3
import tempfile
import unittest
from unittest import mock

import mapping
from mapping.floorplan import FloorPlan, PlanError
from mapping.home_model import HomeModel, auto_layout, solve_positions


class Clock:
    def __init__(self, t=1_000_000.0):
        self.t = t

    def __call__(self):
        return self.t


class AutoLayoutTests(unittest.TestCase):
    def setUp(self):
        self.plan = FloorPlan.load()
        self.model = HomeModel(self.plan)

    def test_positions_fit_every_walk_closely(self):
        pos = solve_positions(self.plan)
        self.assertEqual(pos["gate"], (0.0, 0.0))
        # straight up from the gate to the pillar: 4 steps
        self.assertAlmostEqual(pos["hall_pillar"][1], 4.0, delta=0.3)
        # the kitchen is to the right of the hall, the parents' room below my room
        self.assertGreater(pos["kitchen_9"][0], pos["kitchen_door"][0])
        self.assertLess(pos["parents_12"][1], pos["myroom_1"][1])

    def test_every_room_and_thing_has_a_shape(self):
        lay = self.model.layout
        self.assertEqual(set(lay["rooms"]), set(self.plan.rooms))
        # doors and the main gate are gaps in walls, everything else is a box
        self.assertNotIn("main gate", lay["items"])
        self.assertNotIn("kitchen door", lay["items"])
        for key in ("stove", "mandir", "my bed", "pillar", "parents' sofa"):
            self.assertIn(key, lay["items"])

    def test_rooms_do_not_overlap_and_hold_their_own_spots(self):
        self.assertEqual(self.model.warnings, [])

    def test_each_spot_is_in_its_own_room(self):
        for spot, (x, y) in self.model.pos.items():
            if spot in self.model.door_spots():
                continue
            self.assertEqual(self.model.room_at(x, y), self.plan.room_of(spot), spot)

    def test_doors_sit_on_walls(self):
        doors = {d["name"]: d for d in self.model.doors()}
        self.assertEqual(set(doors), {"kitchen door", "my room door", "parents' room door",
                                      "main gate", "balcony door"})
        hall = self.model.layout["rooms"]["hall"]
        self.assertEqual(doors["main gate"]["y"], hall["y"])               # bottom wall
        self.assertEqual(doors["balcony door"]["x"], hall["x"])            # left wall
        self.assertEqual(doors["kitchen door"]["x"], hall["x"] + hall["w"])  # right wall

    def test_things_are_in_their_rooms(self):
        self.assertIn("stove", self.model.items_in("kitchen"))
        self.assertIn("my bed", self.model.items_in("my room"))
        self.assertNotIn("my bed", self.model.items_in("kitchen"))

    def test_walks_and_routes_are_untouched(self):
        before = json.dumps(self.plan.data["walks"])
        HomeModel(self.plan, {"rooms": {"kitchen": {"x": 6, "y": 7, "w": 9, "h": 4}}})
        self.assertEqual(json.dumps(self.plan.data["walks"]), before)


class SpeechTests(unittest.TestCase):
    def setUp(self):
        self.model = HomeModel(FloorPlan.load())

    def test_describe_kitchen(self):
        s = self.model.describe_room("kitchen")
        self.assertTrue(s.startswith("The kitchen is about "), s)
        self.assertIn("metres", s)
        self.assertIn("the stove", s)

    def test_my_room_is_your_room(self):
        s = self.model.describe_room("my room")
        self.assertTrue(s.startswith("Your room is about"), s)
        self.assertIn("your bed", s)

    def test_room_size_follows_step_length(self):
        w, d = self.model.room_size("kitchen")
        r = self.model.layout["rooms"]["kitchen"]
        self.assertAlmostEqual(w, round(r["w"] * 0.7, 1))
        big = HomeModel(self.model.plan, {"step_m": 0.8})
        self.assertGreater(big.room_size("kitchen")[0], w)

    def test_nearby(self):
        near = self.model.nearby("kitchen_5", facing=90)
        names = [n for n, _, _ in near]
        self.assertIn("stove", names)
        stove = next(t for t in near if t[0] == "stove")
        self.assertEqual(stove[2], "on your right")          # facing into the kitchen, the stove is down

    def test_unknown_room(self):
        self.assertIsNone(self.model.describe_room("garage"))


class SaveTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.path = os.path.join(self.dir, "home_layout.json")
        self.model = HomeModel(FloorPlan.load())

    def test_save_and_load_round_trip(self):
        lay = json.loads(json.dumps(self.model.layout))
        lay["rooms"]["kitchen"]["w"] = 12
        lay["items"]["stove"]["x"] += 1
        saved = self.model.save(lay, self.path)
        self.assertTrue(saved.saved)
        again = HomeModel.load(self.model.plan, self.path)
        self.assertEqual(again.layout["rooms"]["kitchen"]["w"], 12)
        self.assertEqual(again.layout["items"]["stove"]["x"], lay["items"]["stove"]["x"])

    def test_bad_layouts_are_refused_and_nothing_is_written(self):
        for bad in ({"rooms": {"garage": {"x": 0, "y": 0, "w": 3, "h": 3}}},
                    {"rooms": {"kitchen": {"x": 0, "y": 0, "w": -3, "h": 3}}},
                    {"rooms": {"kitchen": {"x": "a", "y": 0, "w": 3, "h": 3}}},
                    {"items": {"stove": {"x": 1e9, "y": 0, "w": 1, "d": 1}}},
                    {"step_m": 5},
                    {"rooms": []}):
            with self.assertRaises(PlanError, msg=str(bad)):
                self.model.save(bad, self.path)
        self.assertFalse(os.path.exists(self.path))

    def test_a_partial_layout_keeps_the_rest_automatic(self):
        m = HomeModel(self.model.plan, {"rooms": {"kitchen": {"x": 6, "y": 7, "w": 9, "h": 4}}})
        self.assertEqual(m.layout["rooms"]["hall"], auto_layout(self.model.plan)["rooms"]["hall"])

    def test_overlap_is_a_warning_not_an_error(self):
        lay = json.loads(json.dumps(self.model.layout))
        lay["rooms"]["kitchen"] = dict(lay["rooms"]["hall"])
        m = HomeModel(self.model.plan, lay)
        self.assertTrue(any("overlap" in w for w in m.warnings))


class MovedThingsTests(unittest.TestCase):
    """Dragging a thing on the dashboard and answering "did it really move?" / "how many steps"."""

    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.path = os.path.join(self.dir, "home_layout.json")
        self.env = mock.patch.dict(os.environ, {"SENSE_HOME_LAYOUT": self.path})
        self.env.start()
        self.plan = FloorPlan.load()

    def tearDown(self):
        self.env.stop()

    def test_a_new_spot_some_steps_away(self):
        plan = FloorPlan(self.plan.base_data, {"stove": {"from": "kitchen_9", "dir": "up", "steps": 2}})
        stove = plan.find("stove")
        self.assertEqual((stove.stand, stove.side), ("at_stove", 0))
        self.assertEqual(plan.room_of("at_stove"), "kitchen")
        r = plan.route("gate", "at_stove")
        self.assertEqual(r.legs[-1].dir, 0)            # the last stretch walks up to it
        self.assertEqual(r.legs[-1].steps, 2)
        # home_plan.json itself is untouched
        self.assertNotIn("at_stove", json.dumps(self.plan.base_data))

    def test_within_reach_changes_only_the_side(self):
        plan = FloorPlan(self.plan.base_data, {"stove": {"from": "kitchen_9", "dir": "right", "steps": 0}})
        stove = plan.find("stove")
        self.assertEqual((stove.stand, stove.side), ("kitchen_9", 90))
        self.assertNotIn("at_stove", plan.adj)

    def test_bad_moves_are_refused(self):
        for bad in ({"garage": {"from": "kitchen_9", "dir": "up", "steps": 1}},
                    {"stove": {"from": "kitchen_door", "dir": "up", "steps": 1}},
                    {"stove": {"from": "nowhere", "dir": "up", "steps": 1}},
                    {"stove": {"from": "kitchen_9", "dir": "north", "steps": 1}},
                    {"stove": {"from": "kitchen_9", "dir": "up", "steps": 31}},
                    {"stove": {"from": "kitchen_9", "dir": "up", "steps": -1}},
                    {"stove": "kitchen"}):
            with self.assertRaises(PlanError, msg=str(bad)):
                FloorPlan(self.plan.base_data, bad)

    def test_saved_moves_reach_navigation(self):
        model = HomeModel.load()
        lay = json.loads(json.dumps(model.layout))
        lay["moved"] = {"stove": {"from": "kitchen_9", "dir": "up", "steps": 2}}
        saved = model.save(lay)
        self.assertEqual(saved.plan.find("stove").stand, "at_stove")
        self.assertEqual(FloorPlan.load().find("stove").stand, "at_stove")
        self.assertEqual(HomeModel.load().layout["moved"], lay["moved"])
        self.assertIn("at_stove", [s["id"] for s in saved.to_json()["spots"]])
        # a bad move is refused and nothing changes
        lay["moved"] = {"stove": {"from": "kitchen_door", "dir": "up", "steps": 2}}
        with self.assertRaises(PlanError):
            saved.save(lay)
        self.assertEqual(FloorPlan.load().find("stove").stand, "at_stove")
        # moving it back the way it was
        lay["moved"] = {}
        saved.save(lay)
        self.assertEqual(FloorPlan.load().find("stove").stand, "kitchen_5")

    def test_sense_picks_up_a_move_without_restarting(self):
        home = mapping.HomeMap(sqlite3.connect(":memory:"), "run1", clock=Clock())
        self.assertEqual(home.plan.find("stove").stand, "kitchen_5")
        model = HomeModel.load()
        lay = json.loads(json.dumps(model.layout))
        lay["moved"] = {"stove": {"from": "kitchen_9", "dir": "up", "steps": 2}}
        model.save(lay)
        home._plan_mtime = -1
        reply = home.handle("take me to the stove from the main gate")
        self.assertEqual(home.plan.find("stove").stand, "at_stove")
        self.assertIn("stove", reply.lower())

    def test_spot_names(self):
        m = HomeModel(self.plan)
        self.assertEqual(m.spot_words("kitchen_9"), "by the kitchen sink")
        self.assertEqual(m.spot_words("myroom_6"), "by my bed and the dressing table")
        self.assertEqual(m.spot_words("kitchen_door"), "the kitchen door")


class AddedThingsAndWallsTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.path = os.path.join(self.dir, "home_layout.json")
        self.env = mock.patch.dict(os.environ, {"SENSE_HOME_LAYOUT": self.path})
        self.env.start()

    def tearDown(self):
        self.env.stop()

    def test_a_copy_of_the_sofa_can_be_found_and_reached(self):
        model = HomeModel.load()
        lay = json.loads(json.dumps(model.layout))
        lay["added"] = {"guest sofa": {"from": "hall_c8", "dir": "left", "steps": 1, "like": "hall sofa"}}
        lay["items"]["guest sofa"] = dict(lay["items"]["hall sofa"], x=0.5, y=7)
        saved = model.save(lay)
        self.assertEqual(saved.layout["items"]["guest sofa"]["x"], 0.5)
        plan = FloorPlan.load()
        m = plan.find("guest sofa")
        self.assertEqual((m.kind, m.stand, m.room), ("place", "at_guest_sofa", "hall"))
        self.assertGreater(plan.route("gate", m.stand).total_steps, 0)
        self.assertIn("the guest sofa", HomeModel.load().describe_room("hall"))
        # and it can be removed again
        lay["added"] = {}
        del lay["items"]["guest sofa"]
        model.save(lay)
        self.assertIsNone(FloorPlan.load().find("guest sofa"))

    def test_bad_added_things_are_refused(self):
        model = HomeModel.load()
        for bad in ({"hall sofa": {"from": "hall_c8", "dir": "left", "steps": 1}},       # name taken
                    {"kitchen": {"from": "hall_c8", "dir": "left", "steps": 1}},         # a room's name
                    {"x": {"from": "hall_c8", "dir": "left", "steps": 1}},               # too short
                    {"guest sofa": {"from": "kitchen_door", "dir": "left", "steps": 1}},
                    {"guest sofa": {"from": "hall_c8", "dir": "sideways", "steps": 1}},
                    {"guest sofa": "hall"}):
            with self.assertRaises(PlanError, msg=str(bad)):
                model.save({"added": bad})
        self.assertFalse(os.path.exists(self.path))

    def test_joins_are_kept(self):
        model = HomeModel.load()
        saved = model.save({"joins": {"kitchen|hall": "side"}})
        self.assertEqual(saved.layout["joins"], {"hall|kitchen": "side"})
        self.assertEqual(HomeModel.load().layout["joins"], {"hall|kitchen": "side"})
        with self.assertRaises(PlanError):
            model.save({"joins": {"hall|kitchen": "thick"}})


class PathsAndStepsTests(unittest.TestCase):
    """Walking paths drawn on the dashboard, and step counts changed there."""

    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.path = os.path.join(self.dir, "home_layout.json")
        self.env = mock.patch.dict(os.environ, {"SENSE_HOME_LAYOUT": self.path})
        self.env.start()

    def tearDown(self):
        self.env.stop()

    def test_changed_steps_reach_directions(self):
        self.assertEqual(FloorPlan.load().route("gate", "hall_pillar").total_steps, 4)
        HomeModel.load().save({"steps": {"hall_pillar|gate": 5}})
        self.assertEqual(FloorPlan.load().route("gate", "hall_pillar").total_steps, 5)
        walks = {w["key"]: w for w in HomeModel.load().to_json()["walks"]}
        self.assertEqual((walks["gate|hall_pillar"]["steps"], walks["gate|hall_pillar"]["plan_steps"]), (5, 4))

    def test_a_drawn_path_to_a_new_point_and_a_shortcut(self):
        model = HomeModel.load()
        saved = model.save({"paths": [{"from": "hall_c8", "to": "path_1", "dir": "left", "steps": 2},
                                      {"from": "path_1", "to": "hall_w6", "dir": "up", "steps": 2}]})
        plan = FloorPlan.load()
        self.assertEqual(plan.room_of("path_1"), "hall")
        self.assertIn("path_1", [s["id"] for s in saved.to_json()["spots"]])
        sources = {w["key"]: w["source"] for w in saved.to_json()["walks"]}
        self.assertEqual(sources["hall_c8|path_1"], "drawn")
        self.assertEqual(sources["gate|hall_pillar"], "plan")
        # every room still reaches every room
        for a in plan.rooms.values():
            for b in plan.rooms.values():
                plan.route(a.get("door") or a["stand"], b["stand"])

    def test_paths_that_skip_a_door_or_make_no_sense_are_refused(self):
        model = HomeModel.load()
        for bad in ([{"from": "hall_c6", "to": "kitchen_1", "dir": "right", "steps": 4}],     # through the wall
                    [{"from": "nowhere", "to": "path_1", "dir": "left", "steps": 2}],
                    [{"from": "hall_c8", "to": "bedroom", "dir": "left", "steps": 2}],         # not a spot or new point
                    [{"from": "hall_c8", "to": "path_1", "dir": "sideways", "steps": 2}],
                    [{"from": "hall_c8", "to": "path_1", "dir": "left", "steps": 0}],
                    [{"from": "gate", "to": "hall_pillar", "dir": "up", "steps": 4}],         # already a path
                    {"from": "hall_c8"}):
            with self.assertRaises(PlanError, msg=str(bad)):
                model.save({"paths": bad})
        for bad in ({"gate|kitchen_9": 3}, {"gate|hall_pillar": 0}, {"gate|hall_pillar": 61}):
            with self.assertRaises(PlanError, msg=str(bad)):
                model.save({"steps": bad})
        self.assertFalse(os.path.exists(self.path))

    def test_zero_steps_from_a_corner(self):
        # Sneha: "0 steps doesn't mean 0 from the centre, it could be 0 from the corner"
        saved = HomeModel.load().save({
            "paths": [{"from": "kitchen_9", "to": "path_1", "dir": "up", "steps": 1, "name": "up-right corner of the kitchen"}],
            "added": {"spice rack": {"from": "path_1", "dir": "right", "steps": 0}}})
        rack = FloorPlan.load().find("spice rack")
        self.assertEqual((rack.stand, rack.side, rack.room), ("path_1", 90, "kitchen"))
        self.assertEqual(saved.spot_words("path_1"), "at the up-right corner of the kitchen")
        route = FloorPlan.load().route("gate", "path_1")
        self.assertEqual(route.legs[-1].to, "path_1")

    def test_sense_picks_up_new_steps(self):
        home = mapping.HomeMap(sqlite3.connect(":memory:"), "run1", clock=Clock())
        HomeModel.load().save({"steps": {"gate|hall_pillar": 6}})
        home._plan_mtime = -1
        home.handle("what is in the kitchen")
        self.assertEqual(home.plan.route("gate", "hall_pillar").total_steps, 6)


class MovedDoorsTests(unittest.TestCase):
    """Doors moved on the dashboard: the drawing, and for a room's door the new walk through it."""

    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.path = os.path.join(self.dir, "home_layout.json")
        self.env = mock.patch.dict(os.environ, {"SENSE_HOME_LAYOUT": self.path})
        self.env.start()

    def tearDown(self):
        self.env.stop()

    def _door(self, model, name):
        return next(d for d in model.doors() if d["name"] == name)

    def test_a_door_drawn_somewhere_else(self):
        model = HomeModel.load()
        before = self._door(model, "kitchen door")
        rect = model.layout["rooms"]["kitchen"]
        saved = model.save({"doors": {"Kitchen door": {"x": rect["x"] + 3, "y": rect["y"] - 0.4}}})
        d = self._door(saved, "kitchen door")
        self.assertTrue(d["moved"])
        self.assertEqual((d["wall"], d["y"]), ("x", rect["y"]))      # put on the nearest wall
        self.assertNotEqual((d["x"], d["y"]), (before["x"], before["y"]))
        self.assertEqual(HomeModel.load().layout["doors"], {"kitchen door": {"x": rect["x"] + 3, "y": rect["y"] - 0.4}})
        # only the drawing: the route is the plan's
        self.assertEqual(FloorPlan.load().route("hall_c6", "kitchen_1").total_steps, 4)

    def test_a_moved_room_door_changes_the_way_in(self):
        HomeModel.load().save({"door_walks": {"kitchen": {"in": {"from": "hall_pillar", "dir": "up-right", "steps": 6},
                                                          "out": {"to": "kitchen_5", "dir": "right", "steps": 1}}}})
        plan = FloorPlan.load()
        route = plan.route("hall_c6", "kitchen_5")
        spots = [s for leg in route.legs for s in leg.through + [leg.to]]
        self.assertIn("kitchen_door", spots)
        self.assertNotIn("kitchen_1", spots)
        walks = [w for w in plan.data["walks"] if "kitchen_door" in (w[0], w[3])]
        self.assertEqual(sorted(map(tuple, walks)), [("hall_pillar", "up-right", 6.0, "kitchen_door"),
                                                     ("kitchen_door", "right", 1.0, "kitchen_5")])

    def test_bad_doors_are_refused(self):
        model = HomeModel.load()
        for bad in ({"doors": {"cupboard": {"x": 1, "y": 1}}},
                    {"doors": {"kitchen door": {"x": "here", "y": 1}}},
                    {"door_walks": {"hall": {"in": {"from": "hall_c6", "dir": "up", "steps": 1},
                                             "out": {"to": "hall_c8", "dir": "up", "steps": 1}}}},
                    {"door_walks": {"kitchen": {"in": {"from": "hall_c6", "dir": "right", "steps": 3}}}},
                    {"door_walks": {"kitchen": {"in": {"from": "nowhere", "dir": "right", "steps": 3},
                                                "out": {"to": "kitchen_1", "dir": "right", "steps": 1}}}},
                    {"door_walks": {"kitchen": {"in": {"from": "hall_c6", "dir": "right", "steps": 0},
                                                "out": {"to": "kitchen_1", "dir": "right", "steps": 1}}}},
                    # the way out of the door leads back into the hall: the kitchen can't be reached
                    {"door_walks": {"kitchen": {"in": {"from": "hall_c6", "dir": "right", "steps": 3},
                                                "out": {"to": "hall_c8", "dir": "right", "steps": 1}}}}):
            with self.subTest(bad=bad), self.assertRaises(PlanError):
                model.save(bad)
        self.assertFalse(os.path.exists(self.path))


class HazardsVersionsAndSizesTests(unittest.TestCase):
    """Hazards SENSE warns about, earlier maps, and real sizes from a sensor."""

    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.path = os.path.join(self.dir, "home_layout.json")
        self.env = mock.patch.dict(os.environ, {"SENSE_HOME_LAYOUT": self.path})
        self.env.start()

    def tearDown(self):
        self.env.stop()

    def _directions(self, model):
        from mapping.navigate import Navigator
        plan = model.plan
        nav = Navigator(plan, model.hazard_walks())
        nav.go(plan.find("stove"), start=plan.find("main gate"))
        return [s.text for s in nav.steps]

    def test_a_hazard_near_a_walk_is_spoken_on_it(self):
        model = HomeModel.load().save({"hazards": [{"kind": "stairs", "x": 0.3, "y": 2.0, "note": "two steps down"},
                                                    {"kind": "wet", "x": 30, "y": 30}]})
        self.assertEqual(model.hazard_walks(), {"gate|hall_pillar": ["stairs (two steps down)"]})
        lines = self._directions(model)
        self.assertIn("Careful: stairs (two steps down) on the way.", lines[1])
        self.assertFalse(any("Careful" in l for l in lines[2:]))
        self.assertFalse(any("Careful" in l for l in self._directions(HomeModel.load().save({"hazards": []}))))

    def test_bad_hazards_are_refused(self):
        model = HomeModel.load()
        for bad in ([{"kind": "lava", "x": 0, "y": 0}], [{"kind": "wet", "x": "here", "y": 0}],
                    [{"kind": "wet", "x": 0, "y": 0, "note": "<b>"}], "stairs",
                    [{"kind": "wet", "x": 0, "y": 0}] * 41):
            with self.subTest(bad=bad), self.assertRaises(PlanError):
                model.save({"hazards": bad})

    def test_each_save_keeps_the_map_before_it(self):
        from mapping.home_model import HISTORY_KEEP, load_version, versions
        model = HomeModel.load()
        model.save({"step_m": 0.6})
        self.assertEqual(versions(), [])
        model.save({"step_m": 0.65})
        vs = versions()
        self.assertEqual(len(vs), 1)
        self.assertEqual(load_version(vs[0]["id"])["step_m"], 0.6)
        self.assertIsNone(load_version("../../etc"))
        for i in range(HISTORY_KEEP + 3):
            with mock.patch("mapping.home_model.time.time", return_value=2_000_000_000 + i):
                model.save({"step_m": 0.7})
        self.assertEqual(len(versions()), HISTORY_KEEP)

    def test_a_measured_room_size_is_kept_for_the_guardian(self):
        from mapping.home_model import record_room_size
        model = record_room_size("Kitchen", 4.2, 2.1, source="depth sensor", now=1000.0)
        self.assertEqual(model.layout["measured"]["kitchen"],
                         {"w_m": 4.2, "h_m": 2.1, "source": "depth sensor", "at": 1000.0})
        self.assertEqual(HomeModel.load().layout["measured"]["kitchen"]["w_m"], 4.2)
        before = HomeModel.load().layout["rooms"]["kitchen"]
        self.assertEqual(model.layout["rooms"]["kitchen"], before)       # nothing resized on its own
        with self.assertRaises(PlanError):
            record_room_size("garage", 3, 3)

    def test_the_picture_position_is_checked(self):
        saved = HomeModel.load().save({"background": {"x": -3, "y": -8, "w": 21, "h": 28, "opacity": 0.4, "version": 5}})
        self.assertEqual(saved.layout["background"]["w"], 21.0)
        with self.assertRaises(PlanError):
            HomeModel.load().save({"background": {"x": 0, "y": 0, "w": 0, "h": 5}})


class VoiceTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.env = mock.patch.dict(os.environ, {"SENSE_HOME_LAYOUT": os.path.join(self.dir, "l.json")})
        self.env.start()
        self.clock = Clock()
        self.home = mapping.HomeMap(sqlite3.connect(":memory:"), "run1", clock=self.clock)

    def tearDown(self):
        self.env.stop()

    def test_what_is_in_the_kitchen(self):
        s = self.home.handle("what is in the kitchen")
        self.assertIn("stove", s)

    def test_how_big_is_my_room(self):
        self.assertTrue(self.home.handle("how big is my room").startswith("Your room is about"))

    def test_this_room_uses_the_room_you_named(self):
        self.assertIn("not sure which room", self.home.handle("what is in this room"))
        self.home.handle("this room is the kitchen")
        self.home.handle("cancel")
        self.assertIn("The kitchen is about", self.home.handle("what is in this room"))

    def test_other_questions_are_left_alone(self):
        for t in ("what is in front of me", "describe the scene", "tell me about rahul", "what is in my hand"):
            self.assertIsNone(self.home.handle(t), t)

    def test_a_saved_layout_is_picked_up(self):
        before = self.home.handle("how big is the kitchen")
        model = self.home.home_model()
        lay = json.loads(json.dumps(model.layout))
        lay["rooms"]["kitchen"]["w"] = 20
        model.save(lay)
        self.home._home_mtime = -1           # same second as before on some file systems
        self.assertNotEqual(self.home.handle("how big is the kitchen"), before)
        self.assertIn("14 metres", self.home.handle("how big is the kitchen"))


if __name__ == "__main__":
    unittest.main()
