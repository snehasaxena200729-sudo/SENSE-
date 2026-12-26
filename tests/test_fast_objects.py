"""fast_objects.py: the faster engine is used only after it passed its check on this computer."""
import os
import tempfile
import types
import unittest
from unittest import mock

import numpy  # noqa: F401  loaded before sys.modules is patched below: it cannot be imported twice

import fast_objects as F

GOOD = {"ms": 50.0, "found": 200, "wrong": 10}


class Model:
    def __init__(self, path="", task=None, names=None):
        self.ckpt_path, self.names, self.predictor = path, names or {0: "person"}, "warm"
        self.overrides = {}

    def predict(self, *a, **k):
        return []


class Verdict(unittest.TestCase):
    def test_faster_and_as_good_is_used(self):
        self.assertTrue(F.verdict(GOOD, {"ms": 10.0, "found": 199, "wrong": 11})[0])

    def test_fewer_objects_more_wrong_boxes_or_not_faster_is_not(self):
        for fast, why in (({"ms": 5.0, "found": 190, "wrong": 10}, "fewer"),
                          ({"ms": 5.0, "found": 200, "wrong": 20}, "wrong"),
                          ({"ms": 45.0, "found": 200, "wrong": 10}, "faster")):
            ok, text = F.verdict(GOOD, fast)
            self.assertFalse(ok)
            self.assertIn(why, text)


class Choose(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = self.tmp.name
        self.weights = os.path.join(self.dir, "yolov8s.pt")
        with open(self.weights, "wb") as f:
            f.write(b"weights")
        self.copy = os.path.join(self.dir, "copy_model")
        os.mkdir(self.copy)
        self.normal = Model(self.weights)
        for p in (mock.patch.dict("sys.modules", ultralytics=types.SimpleNamespace(__version__="8.4.1")),
                  mock.patch.object(F, "works", lambda engine: True)):
            p.start()
            self.addCleanup(p.stop)

    def check(self):
        F.save_check(self.copy, self.weights, "coreml", GOOD, dict(GOOD, ms=10.0), self.dir)

    def choose(self, load=Model, **k):
        self.said = []
        return F.choose(self.normal, load, env=k.pop("env", {}), folder=self.dir,
                        log=self.said.append, **k)

    def test_nothing_changes_before_the_check(self):
        self.assertIs(self.choose(), self.normal)
        self.assertEqual(self.said, [])

    def test_used_after_the_check(self):
        self.check()
        m = self.choose()
        self.assertEqual(m.ckpt_path, self.copy, self.said)
        self.assertIsNone(m.predictor)       # the warm-up's settings are not kept

    def test_switched_off_or_nvidia_card(self):
        self.check()
        self.assertIs(self.choose(env={"SENSE_FAST_OBJECTS": "off"}), self.normal)
        self.assertIs(self.choose(large=True), self.normal)

    def test_other_weights_or_version_need_a_new_check(self):
        self.check()
        with mock.patch.dict("sys.modules", ultralytics=types.SimpleNamespace(__version__="9.0")):
            self.assertIs(self.choose(), self.normal)
        with open(self.weights, "ab") as f:
            f.write(b"!")
        self.assertIs(self.choose(), self.normal)
        self.assertIn("speed_objects", self.said[0])

    def test_missing_copy_or_engine(self):
        self.check()
        with mock.patch.object(F, "works", lambda engine: False):
            self.assertIs(self.choose(), self.normal)
        os.rmdir(self.copy)
        self.assertIs(self.choose(), self.normal)

    def test_an_engine_that_breaks_never_stops_sense(self):
        self.check()

        def broken(*a, **k):
            raise RuntimeError("no Neural Engine")
        self.assertIs(self.choose(load=broken), self.normal)
        self.assertIs(self.choose(load=lambda p, task: Model(p, names={0: "cat"})), self.normal)

    def test_a_damaged_check_file(self):
        with open(os.path.join(self.dir, F.MARKER), "w") as f:
            f.write("{")
        self.assertIs(self.choose(), self.normal)

    def test_off_again(self):
        self.check()
        F.forget_check(self.dir)
        F.forget_check(self.dir)
        self.assertIs(self.choose(), self.normal)

    def test_graphics_chip_runs_the_normal_weights(self):
        F.save_check(self.weights, self.weights, "mps", GOOD, dict(GOOD, ms=10.0), self.dir)
        m = self.choose()
        self.assertIsNot(m, self.normal, self.said)
        self.assertEqual((m.ckpt_path, m.overrides), (self.weights, {"device": "mps"}))
        self.assertEqual(self.normal.overrides, {})

    def test_engines_per_computer(self):
        self.assertEqual(F.engines_for("Darwin", "arm64"), ["coreml", "mps", "openvino"])
        for other in (("Darwin", "x86_64"), ("Windows", "AMD64"), ("Linux", "x86_64")):
            self.assertEqual(F.engines_for(*other), ["openvino"])


class Works(unittest.TestCase):
    def test_package_without_its_compiled_part_does_not_count(self):
        """Python 3.15 on the Mac: coremltools installed, but "BlobWriter not loaded"."""
        with mock.patch.object(F.importlib.util, "find_spec",
                               lambda n: None if n == "coremltools.libcoremlpython" else object()):
            self.assertFalse(F.works("coreml"))
            self.assertTrue(F.works("openvino"))

    def test_never_raises(self):
        with mock.patch.object(F.importlib.util, "find_spec", side_effect=ModuleNotFoundError("coremltools")):
            self.assertFalse(F.works("coreml"))


if __name__ == "__main__":
    unittest.main()
