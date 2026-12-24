"""household.py: Sneha's Roboflow model beside the COCO model (no model files needed)."""
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import household as H  # noqa: E402


class Names(unittest.TestCase):
    def test_sense_names(self):
        self.assertEqual(H.sense_name("Cell_Phone"), "phone")
        self.assertEqual(H.sense_name("water-bottle"), "bottle")
        self.assertEqual(H.sense_name("Spectacles"), "glasses")
        self.assertEqual(H.sense_name("Hair  Brush"), "hair brush")
        self.assertEqual(H.sense_name("sofa"), "couch")

    def test_sneha_model_classes(self):
        """The 37 class names in models/household.pt (Roboflow, 18 Dec 2026)."""
        raw = ["Blood-Pressure-Monitor", "Celsius", "Earbud", "Light-switch", "Phone-charger", "Pill-Organizer",
               "SPECTACLES", "Slippers", "Stairs", "Water Bottle", "bottle", "cell-phone", "cup", "door",
               "flame_off", "flame_on", "gasstove", "inhaler", "jug", "knob_off", "knob_on", "l_shape_inhaler",
               "medicine blister strip", "medicine_box", "medicine_strip", "pen", "phone", "pill bottle",
               "pill organiser box", "pillbottle", "remote", "remote control", "shoe", "spacer", "thermometer",
               "wall", "wallet"]
        names = {H.sense_name(r) for r in raw} - {None}
        self.assertEqual(names, {
            "bp monitor", "thermometer", "earbuds", "light switch", "charger", "pill organiser", "glasses",
            "slippers", "bottle", "phone", "cup", "flame off", "flame on", "gas stove", "inhaler", "jug",
            "knob off", "knob on", "medicine strip", "medicine box", "pen", "pill bottle", "remote", "shoes",
            "spacer", "wallet"})
        for r in ("wall", "door", "Stairs"):
            self.assertIsNone(H.sense_name(r))
        import distance
        missing = names - set(distance.OBJECT_SIZES) - {"flame off", "flame on", "knob off", "knob on"}
        self.assertEqual(missing, set())

    def test_ultralytics_version(self):
        self.assertTrue(H.ultralytics_ok("8.4.0"))
        self.assertTrue(H.ultralytics_ok("8.4.247"))
        self.assertFalse(H.ultralytics_ok("8.3.253"))
        self.assertFalse(H.ultralytics_ok("8.0.196"))


class Weights(unittest.TestCase):
    def test_search_order(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertIsNone(H.find_weights(env={}, root=d))
            os.makedirs(os.path.join(d, "models"))
            open(os.path.join(d, "best.pt"), "w").close()
            self.assertEqual(H.find_weights(env={}, root=d), os.path.join(d, "best.pt"))
            open(os.path.join(d, "models", "household.pt"), "w").close()
            self.assertEqual(H.find_weights(env={}, root=d), os.path.join(d, "models", "household.pt"))
            self.assertEqual(H.find_weights(env={H.ENV_KEY: "x.pt"}, root=d), os.path.join(d, "x.pt"))
            given = os.path.join(os.path.abspath(d), "other", "b.pt")      # a full path is used as it is
            self.assertEqual(H.find_weights(given, env={H.ENV_KEY: "x.pt"}, root=d), given)

    def test_missing_file_is_not_an_error(self):
        det, msg = H.create("/no/such/file.pt")
        self.assertIsNone(det)
        self.assertIn("not found", msg)

    def test_loader(self):
        class FakeModel:
            names = {0: "Cell_Phone", 1: "keys", 2: "Medicine"}
        with tempfile.NamedTemporaryFile(suffix=".pt") as f:
            det, msg = H.create(f.name, loader=lambda p: FakeModel())
        self.assertEqual(det.classes(), ["keys", "medicine", "phone"])
        self.assertIn("Household model on", msg)


def D(name, tid, box, conf=0.8, source="coco"):
    return H.Det(name, tid, conf, box, 0 if source == "coco" else -1, source)


class Merge(unittest.TestCase):
    COCO_TO_SENSE = {"cell phone": "phone", "bottle": "bottle", "chair": "chair"}.get

    def test_same_thing_kept_once_as_the_coco_track(self):
        coco = [D("cell phone", 3, (100, 100, 200, 300), conf=0.4), D("chair", 4, (400, 100, 600, 500))]
        house = [D("phone", H.ID_OFFSET + 1, (105, 98, 202, 296), conf=0.9, source="household")]
        out = H.merge(coco, house, self.COCO_TO_SENSE)
        self.assertEqual([(d.name, d.track_id) for d in out], [("cell phone", 3), ("chair", 4)])
        self.assertEqual(out[0].conf, 0.9)            # the stronger score of the two
        # ...but the raw-box lookup still uses the COCO detector's own score
        # (tools/stress_detection.py, 18 Dec: it fell back to the lagging tracker box)
        self.assertEqual(out[0].lookup_conf, 0.4)
        self.assertEqual(out[1].lookup_conf, out[1].conf)

    def test_weak_household_box_does_not_replace_a_strong_coco_box(self):
        coco = [D("bottle", 5, (100, 100, 200, 300), conf=0.8)]
        house = [D("bottle", H.ID_OFFSET + 7, (100, 100, 200, 300), conf=0.2, source="household")]
        out = H.merge(coco, house, self.COCO_TO_SENSE)
        self.assertEqual([(d.name, d.track_id, d.conf) for d in out], [("bottle", 5, 0.8)])

    def test_bottle_in_hand_keeps_one_id_when_coco_loses_it(self):
        """Field test 18 Dec: the id flipped between the two models every frame."""
        m = H.Merger(self.COCO_TO_SENSE)
        hb = lambda c=0.7: D("bottle", H.ID_OFFSET + 2, (100, 100, 160, 300), conf=c, source="household")
        ids = []
        for t in range(8):
            coco = [D("bottle", 9, (102, 101, 161, 298), conf=0.6)] if t % 2 == 0 else []
            out = m.merge(coco, [hb()], now=t * 0.1)
            self.assertEqual(len(out), 1)
            ids.append((out[0].track_id, out[0].name))
        self.assertEqual(set(ids), {(9, "bottle")})

    def test_link_is_forgotten_after_a_while(self):
        m = H.Merger(self.COCO_TO_SENSE)
        hb = D("bottle", H.ID_OFFSET + 2, (100, 100, 160, 300), source="household")
        m.merge([D("bottle", 9, (100, 100, 160, 300))], [hb], now=0)
        self.assertEqual(m.merge([], [hb], now=10)[0].track_id, H.ID_OFFSET + 2)

    def test_different_places_both_kept(self):
        coco = [D("cell phone", 3, (100, 100, 200, 300)), D("bottle", 5, (300, 100, 400, 300))]
        house = [D("phone", H.ID_OFFSET + 1, (500, 100, 600, 300), source="household"),
                 D("keys", H.ID_OFFSET + 2, (700, 100, 760, 160), source="household")]
        out = H.merge(coco, house, self.COCO_TO_SENSE)
        self.assertEqual(len(out), 4)

    def test_household_name_wins_on_the_same_box(self):
        """Field test 18 Dec: a medicine jar was 'Red Bottle'; her model says 'pill bottle'."""
        m = H.Merger(self.COCO_TO_SENSE)
        coco = [D("bottle", 5, (100, 100, 200, 300), conf=0.7)]
        jar = D("pill bottle", H.ID_OFFSET + 2, (102, 104, 198, 296), conf=0.6, source="household")
        out = m.merge(coco, [jar], now=0)
        self.assertEqual([(d.name, d.track_id, d.conf) for d in out], [("pill bottle", 5, 0.7)])
        # next frame only COCO sees it: same id, still "pill bottle"
        self.assertEqual([(d.name, d.track_id) for d in m.merge(coco, [], now=0.1)], [("pill bottle", 5)])
        # only the household model sees it: same id again
        self.assertEqual([(d.name, d.track_id) for d in m.merge([], [jar], now=0.2)], [("pill bottle", 5)])
        # long after, COCO's own name comes back
        self.assertEqual([d.name for d in m.merge(coco, [], now=20)], ["bottle"])

    def test_phone_is_not_renamed_bp_monitor(self):
        """Field test 21 Dec: a phone showing a QR code was called 'Bp Monitor'."""
        m = H.Merger(self.COCO_TO_SENSE)
        coco = [D("cell phone", 7, (100, 100, 200, 300), conf=0.6)]
        bp = D("bp monitor", H.ID_OFFSET + 3, (104, 102, 198, 296), conf=0.7, source="household")
        out = m.merge(coco, [bp], now=0)
        self.assertEqual([(d.name, d.track_id) for d in out], [("cell phone", 7)])
        # only when her model is far surer does its name win
        bp_sure = D("bp monitor", H.ID_OFFSET + 3, (104, 102, 198, 296), conf=0.9, source="household")
        weak = [D("cell phone", 7, (100, 100, 200, 300), conf=0.3)]
        self.assertEqual([d.name for d in H.Merger(self.COCO_TO_SENSE).merge(weak, [bp_sure])], ["bp monitor"])

    def test_person_is_never_renamed(self):
        coco = [D("person", 1, (100, 100, 200, 300))]
        house = [D("phone", H.ID_OFFSET + 1, (100, 100, 200, 300), source="household")]
        self.assertEqual([d.name for d in H.merge(coco, house, self.COCO_TO_SENSE)], ["person", "phone"])

    def test_from_boxes_offsets_ids(self):
        class B:
            def __init__(self, k, i, c, xyxy):
                self.cls, self.id, self.conf, self.xyxy = [k], [i], [c], [xyxy]

        class Boxes(list):
            id = True
        boxes = Boxes([B(0, 7, 0.9, (1.2, 2.0, 30.7, 40.0))])
        out = H.from_boxes(boxes, {0: "Mobile"}, "household", H.ID_OFFSET, H.sense_name)
        self.assertEqual((out[0].name, out[0].track_id, out[0].cls_id, out[0].xyxy),
                         ("phone", H.ID_OFFSET + 7, -1, (1, 2, 30, 40)))
        coco = H.from_boxes(boxes, {0: "cell phone"})
        self.assertEqual((coco[0].name, coco[0].track_id, coco[0].cls_id), ("cell phone", 7, 0))
        Boxes.id = None
        self.assertEqual(H.from_boxes(boxes, {0: "x"}), [])


if __name__ == "__main__":
    unittest.main()


class SwitchAndReportTests(unittest.TestCase):
    def test_off_switch(self):
        for v in ("off", "OFF", "none"):
            det, msg = H.create(v, loader=lambda p: 1 / 0, env={})
            self.assertIsNone(det)
            self.assertIn("off", msg)
        det, msg = H.create(None, loader=lambda p: 1 / 0, env={H.ENV_KEY: "off"})
        self.assertIsNone(det)
        self.assertIn("turned off", msg)

    def test_frame_report_prints_a_few_frames(self):
        lines = []
        r = H.FrameReport(frames=2, printer=lines.append)
        coco = [H.Det("cup", 1, 0.9, (0, 0, 5, 5), 41, "coco")]
        r.report(coco, None, 0)
        r.report([], [H.Det("keys", 1_000_001, 0.8, (0, 0, 5, 5), -1, "household")], 42.4)
        r.report(coco, None, 0)
        self.assertEqual(lines, [
            "🔎 Detector check: standard model 1 boxes, household model off (cup)",
            "🔎 Detector check: standard model 0 boxes, household model 1 boxes in 42 ms (keys)"])
