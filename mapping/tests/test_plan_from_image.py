"""A new home map from a floor plan picture (mapping/plan_from_image.py)."""

import json
import os
import tempfile
import unittest
from unittest import mock

from mapping.floorplan import FloorPlan, PlanError, plan_path
from mapping.home_model import HomeModel
from mapping.navigate import Navigator

try:
    import cv2
    import numpy as np
except ImportError:                     # pragma: no cover
    cv2 = None


def floor_plan_jpeg():
    """A simple plan: hall on the left (main gate at the bottom), kitchen and bedroom on the
    right, a bathroom inside the bedroom, gaps in the walls for the doors, and labels."""
    img = np.full((800, 1000), 255, np.uint8)

    def wall(x1, y1, x2, y2):
        cv2.rectangle(img, (min(x1, x2) - 4, min(y1, y2) - 4), (max(x1, x2) + 4, max(y1, y2) + 4), 0, -1)
    wall(100, 100, 900, 100); wall(100, 700, 420, 700); wall(500, 700, 900, 700)
    wall(100, 100, 100, 700); wall(900, 100, 900, 700)
    wall(500, 100, 500, 200); wall(500, 270, 500, 450); wall(500, 530, 500, 700)
    wall(500, 350, 900, 350)
    wall(750, 550, 750, 700); wall(750, 550, 790, 550); wall(850, 550, 900, 550)
    for text, (x, y) in {"HALL": (250, 400), "KITCHEN": (620, 220), "BEDROOM": (560, 450), "BATH": (790, 640)}.items():
        cv2.putText(img, text, (x, y), cv2.FONT_HERSHEY_SIMPLEX, 0.6, 0, 1)
    cv2.rectangle(img, (150, 150), (200, 180), 0, 2)          # a table drawn in the hall
    return cv2.imencode(".jpg", img)[1].tobytes()


@unittest.skipIf(cv2 is None, "needs OpenCV")
class PlanFromImageTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.env = mock.patch.dict(os.environ, {"SENSE_HOME_LAYOUT": os.path.join(self.dir, "home_layout.json")})
        self.env.start()
        os.environ.pop("SENSE_HOME_PLAN", None)
        os.environ.pop("SENSE_HOME_PLAN_LOCAL", None)

    def tearDown(self):
        self.env.stop()

    def _spec(self):
        from mapping.plan_from_image import detect
        found = detect(floor_plan_jpeg(), read_names=False)
        names = {}
        for i, r in enumerate(found["rooms"]):
            cx, cy = r["x"] + r["w"] / 2, r["y"] + r["h"] / 2
            names[i] = "bathroom" if r["w"] < 200 else "hall" if cx < 500 else "kitchen" if cy < 350 else "bedroom"
        gate = next(i for i, d in enumerate(found["doors"]) if d["b"] is None)
        return found, {"width": found["width"], "height": found["height"], "steps_per_px": 10 / 400,
                       "rooms": [dict(r, name=names[i]) for i, r in enumerate(found["rooms"])],
                       "doors": found["doors"], "gate": gate}

    def test_rooms_and_doors_are_found(self):
        found, spec = self._spec()
        self.assertEqual(sorted(r["name"] for r in spec["rooms"]), ["bathroom", "bedroom", "hall", "kitchen"])
        inside = {tuple(sorted((spec["rooms"][d["a"]]["name"], spec["rooms"][d["b"]]["name"])))
                  for d in found["doors"] if d["b"] is not None}
        self.assertEqual(inside, {("bedroom", "hall"), ("hall", "kitchen"), ("bathroom", "bedroom")})
        outside = [d for d in found["doors"] if d["b"] is None]
        self.assertEqual(len(outside), 1)
        self.assertAlmostEqual(outside[0]["x"], 460, delta=15)                # the main gate's gap
        self.assertAlmostEqual(outside[0]["y"], 700, delta=15)

    def test_the_plan_gives_directions_and_the_map_fits_it(self):
        from mapping.plan_from_image import build
        _, spec = self._spec()
        plan, layout = build(spec)
        fp = FloorPlan(plan)
        self.assertEqual(fp.rooms["hall"]["door"], None)
        self.assertEqual(fp.room_of("bathroom_c"), "bathroom")
        nav = Navigator(fp)
        nav.go(fp.find("kitchen"), start=fp.find("main gate"))
        lines = [s.text for s in nav.steps]
        self.assertIn("through the kitchen door", " ".join(lines))
        model = HomeModel(fp, layout)
        self.assertFalse([w for w in model.warnings if "outside" in w], model.warnings)

    def test_install_and_go_back(self):
        from mapping.plan_from_image import build, install, plans, restore
        from mapping.floorplan import DEFAULT_PATH, local_plan_path
        _, spec = self._spec()
        HomeModel.load().save({"step_m": 0.65})                             # a map of the original plan
        install(*build(spec))
        self.assertEqual(plan_path(), local_plan_path())
        self.assertIn("bathroom", FloorPlan.load().rooms)
        self.assertEqual(set(HomeModel.load().layout["rooms"]), {"hall", "kitchen", "bedroom", "bathroom"})
        kept = plans()
        self.assertTrue(kept[0]["original"])
        restore(kept[0]["id"])
        self.assertEqual(plan_path(), DEFAULT_PATH)
        self.assertIn("my room", FloorPlan.load().rooms)
        self.assertEqual(HomeModel.load().layout["step_m"], 0.65)
        # and forward again to the picture's plan
        restore(next(p["id"] for p in plans() if not p["original"]))
        self.assertIn("bathroom", FloorPlan.load().rooms)
        with self.assertRaises(PlanError):
            restore("../x")

    def test_bad_specs_are_refused(self):
        from mapping.plan_from_image import build
        _, spec = self._spec()
        for change in ({"gate": 99}, {"steps_per_px": 0}, {"rooms": []},
                       {"rooms": [dict(r, name="x") for r in spec["rooms"]]},
                       {"rooms": [dict(r, name="hall") for r in spec["rooms"]]},
                       {"doors": [d for d in spec["doors"] if d["b"] is None]}):       # no way into the rooms
            with self.subTest(change=list(change)), self.assertRaises(PlanError):
                bad = json.loads(json.dumps(spec))
                bad.update(change)
                if "doors" in change:
                    bad["gate"] = 0
                build(bad)
