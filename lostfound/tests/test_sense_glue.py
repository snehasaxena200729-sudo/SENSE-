"""The glue in sense_master.py, run on the real memory tables without a camera.

sense_master.py starts the camera and YOLO when imported, so its three
lost-item helpers are taken out of the source and run here against a temporary
database, the real home map, the real whereabouts tracker and lostfound.

    python -m unittest lostfound.tests.test_sense_glue
"""

import ast
import contextlib
import io
import os
import tempfile
import time
import unittest

import answers
import lostfound
import mapping
import memory_db
import whereabouts
from mapping.floorplan import FloorPlan

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SRC = open(os.path.join(ROOT, "sense_master.py"), encoding="utf-8").read()
HELPERS = ("lost_sighting", "lost_item_lookup", "lost_item_command", "spoken_name", "start_find")


def helpers_namespace(**env):
    tree = ast.parse(SRC)
    body = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in HELPERS]
    assert len(body) == len(HELPERS), [n.name for n in body]
    ns = dict(env)
    exec(compile(ast.Module(body=body, type_ignores=[]), "sense_master_helpers", "exec"), ns)
    return ns


class _NoPersonal:
    def query(self, text, now):
        return None


class Glue(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.saved = (memory_db.DB_PATH, memory_db._conn)
        memory_db._conn = None
        memory_db.DB_PATH = os.path.join(self.tmp, "t.db")
        memory_db.init_database()
        conn = memory_db._get_conn()
        with contextlib.redirect_stdout(io.StringIO()):
            self.home = mapping.HomeMap(conn, "run1", plan=FloorPlan.load())
            self.where = whereabouts.WhereaboutsTracker(conn, "run1")
        self.lf = lostfound.LostFound(self.home)
        self.live = {}
        self.said = []
        from guidance import FindGuide

        def find_target(text):
            return answers.fuzzy_find(text, sorted(set(memory_db.get_all_memory_names()) | {"phone", "bottle"}))

        self.ns = helpers_namespace(
            time=time, memory_db=memory_db, lostfound=lostfound, whereabouts=whereabouts,
            home_map=self.home, item_whereabouts=self.where, lost_found=self.lf, SESSION_ID="run1",
            personal_items=_NoPersonal(), find_target=lambda t: (find_target(t) or "").title() or None,
            known_people={"Sneha": 0}, known_objects={}, HAZARD_NAMES={"chair", "bed", "couch", "table"},
            live_memory=self.live, cumulative_camera_heading=0.0,
            speak=self.said.append, guide=FindGuide(), scene_hazards=None, last_guide_seen=(0.0, []),
            asked_about_unverifiable_person=lambda t: None, guide_matches=lambda o: False,
            find_memory=lambda target, now: None, guide_target=None)

    def tearDown(self):
        memory_db._conn.close()
        memory_db.DB_PATH, memory_db._conn = self.saved

    def see(self, name, room, when, angle=None, session="run1"):
        memory_db.save_object_observation(name, "on your left", 10, 10, status="OUT_OF_VIEW",
                                          world_angle=angle, session_id=session, seen_at=when)
        r, _ = self.home.rooms.register(room, "earlier", when - 9999)
        self.home.objects.set(name, r["id"], session_id=session, now=when)

    def test_take_me_to_my_phone_from_the_parents_room(self):
        now = time.time()
        self.see("my phone", "kitchen", now - 3600, session="run0")
        self.home.rooms.register("parents' room", "run1", now)
        with contextlib.redirect_stdout(io.StringIO()):
            r = self.ns["lost_item_command"]("take me to my phone", now)
        self.assertTrue(r.startswith("Your phone was in the kitchen, 1 hour ago. I'll take you there."), r)
        self.assertIn("You seem to be in your parents' room. Where in it?", r)
        self.assertTrue(self.home.nav.busy)

    def test_in_view_or_unknown_or_person_is_left_alone(self):
        now = time.time()
        self.see("my phone", "kitchen", now - 60)
        self.live["My Phone"] = {"last_seen": now}
        self.assertEqual(self.ns["lost_item_lookup"]("my phone"), lostfound.VISIBLE)
        self.assertIsNone(self.ns["lost_item_command"]("take me to my phone", now))
        self.assertIsNone(self.ns["lost_item_lookup"]("sneha"))
        self.assertIsNone(self.ns["lost_item_lookup"]("my umbrella"))

    def test_seen_later_in_an_unknown_room(self):
        now = time.time()
        self.see("my bottle", "kitchen", now - 3600)
        memory_db.save_object_observation("my bottle", "ahead", 1, 1, session_id="run1", seen_at=now - 600)
        s = self.ns["lost_item_lookup"]("my bottle")
        self.assertIsNone(s.room)
        self.assertIsNone(self.ns["lost_item_command"]("take me to my bottle", now))

    def test_find_my_phone_in_another_room_walks_there_first(self):
        now = time.time()
        self.see("my phone", "kitchen", now - 600)
        self.home.rooms.register("my room", "run1", now)
        with contextlib.redirect_stdout(io.StringIO()):
            self.ns["start_find"]("find my phone", now)
        self.assertIn("I'll take you there.", self.said[-1])
        self.assertTrue(self.home.nav.busy)
        self.assertIsNone(self.ns["guide_target"])
        # on arrival the camera search starts, with no second walk
        self.home.nav.reset()
        with contextlib.redirect_stdout(io.StringIO()):
            self.ns["start_find"]("find my phone", now, walk=False)
        self.assertFalse(self.home.nav.busy)
        self.assertEqual(self.ns["guide_target"], {"kind": "item", "name": "my phone"})

    def test_find_my_phone_room_unknown_offers(self):
        now = time.time()
        self.see("my phone", "kitchen", now - 600)
        with contextlib.redirect_stdout(io.StringIO()):
            self.ns["start_find"]("find my phone", now)
        self.assertFalse(self.home.nav.busy)
        self.assertTrue(self.said[-1].endswith("Say take me there, and I'll walk you to it."), self.said[-1])
        self.assertTrue(self.ns["guide"].active)
        with contextlib.redirect_stdout(io.StringIO()):
            r = self.ns["lost_item_command"]("take me there", now + 5)
        self.assertIn("Where are you now?", r)
        self.assertFalse(self.ns["guide"].active)          # the camera search waits for arrival
        self.assertIsNone(self.ns["guide_target"])

    def test_routing_order(self):
        body = SRC[SRC.index("def answer_voice_query"):]
        body = body[:body.index("\ndef ")]
        main_call = body.index("lost_reply = lost_item_command(user_text, current_time)\n    if lost_reply")
        # SOS first; running directions get "next" / "stop" first
        self.assertLess(body.index("answers.is_sos_command(user_text):"), main_call)
        self.assertLess(body.index("guide_reply = home_map.guide(user_text"), body.index("lost_item_command(user_text"))
        # the other call is only for Hinglish the translator could not read ("mere phone tak le chalo")
        hinglish = body.index("lost_item_command(user_text")
        self.assertLess(body.index("if ml.status == multilingual_commands.AMBIGUOUS and home_map"), hinglish)
        self.assertLess(body.index("map_reply = home_map.handle"), main_call)
        self.assertLess(main_call, body.index("intent = answers.classify_intent(user_text)"))


if __name__ == "__main__":
    unittest.main()
