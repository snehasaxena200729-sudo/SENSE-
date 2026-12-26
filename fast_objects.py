"""
fast_objects.py - the same object model, run by a faster engine

SENSE finds objects with yolov8s.pt. Run the plain way (PyTorch, on the processor)
that is the slowest step of the loop. The same network can be converted once into
the format of an engine made for the computer it is on (or run on its graphics chip):

    Mac with Apple silicon    CoreML, on the Neural Engine (Python 3.13 or older)
                              Metal ("mps"), on the graphics chip: nothing to convert or install
    any computer              OpenVINO, on the processor

It is the same model with the same weights, not a smaller one, so it finds the same
objects (400 COCO val2017 photos, cloud computer: 752 found instead of 756, in
14 ms instead of 74 ms; docs/OBJECT_SPEED.md).

Nothing changes until this has been run once on the computer SENSE runs on:

    python tools/speed_objects.py

It tries every engine that works here, compares each with the normal model on 128
photos, and turns on the fastest one that finds as many objects. SENSE then uses it by itself.
Whenever anything does not fit (new Ultralytics version, other weights, a missing
file, an engine that does not load) SENSE uses the normal model, as before.
SENSE_FAST_OBJECTS=off always uses the normal model.
"""
import hashlib
import importlib.util
import json
import os
import platform
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
FOLDER = os.path.join(ROOT, "models", "fast")        # models/ is not in git
MARKER = "checked.json"
MIN_SPEEDUP = 1.3          # less is not worth a second copy of the model
MAX_LOST = 0.01            # share of objects the fast copy may find fewer than the normal model
MAX_EXTRA_WRONG = 0.10     # and how many more wrong boxes, as a share of the normal model's

ENGINES = {     # "needs": the compiled part, which pip leaves out on a Python version it was not built for
    # square and fixed for CoreML: any camera shape fits without shrinking the picture
    "coreml": {"package": "coremltools", "needs": "coremltools.libcoremlpython",
               "export": {"format": "coreml", "imgsz": 640}, "half": True},
    "mps": {"package": "torch", "needs": "torch", "export": None, "half": False},
    "openvino": {"package": "openvino", "needs": "openvino",
                 "export": {"format": "openvino", "dynamic": True, "imgsz": 640}, "half": False},
}


def engines_for(system=None, machine=None):
    """The engines worth trying on this kind of computer."""
    system = platform.system() if system is None else system
    machine = platform.machine() if machine is None else machine
    return ["coreml", "mps", "openvino"] if system == "Darwin" and machine == "arm64" else ["openvino"]


def works(engine):
    """Is the engine installed and usable here? Never raises."""
    try:
        if engine == "mps":
            import torch
            return bool(torch.backends.mps.is_available())
        return importlib.util.find_spec(ENGINES[engine]["needs"]) is not None
    except Exception:                      # noqa: BLE001
        return False


def open_fast(engine, path, load):
    """The model on this engine. mps runs the normal weights, only on the graphics chip."""
    if engine == "mps":
        model = load(path, task="detect")
        model.overrides["device"] = "mps"
        return model
    return load(path, task="detect")


def export_options(engine):
    """Half precision for the Neural Engine (it has nothing else); the option's name depends on Ultralytics."""
    options = dict(ENGINES[engine]["export"])
    if ENGINES[engine]["half"]:
        from hardware import detector_options
        options.update(detector_options(True))
    return options


def switched_off(env=None):
    env = os.environ if env is None else env
    return str(env.get("SENSE_FAST_OBJECTS", "on")).strip().lower() in ("off", "0", "no", "false")


def _sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def fingerprint(weights, engine):
    """What a check is valid for. Anything different means: check again."""
    import ultralytics
    return {"weights": _sha(weights), "engine": engine, "ultralytics": ultralytics.__version__,
            "system": platform.system(), "machine": platform.machine()}


def verdict(normal, fast):
    """(use it?, why not). Both: {"ms", "found", "wrong"} on the same photos."""
    if fast["found"] < normal["found"] * (1 - MAX_LOST):
        return False, f"it finds fewer objects ({fast['found']} instead of {normal['found']})"
    if fast["wrong"] > normal["wrong"] * (1 + MAX_EXTRA_WRONG) + 2:
        return False, f"it draws more wrong boxes ({fast['wrong']} instead of {normal['wrong']})"
    if normal["ms"] < fast["ms"] * MIN_SPEEDUP:
        return False, f"it is not clearly faster ({fast['ms']:.1f} ms instead of {normal['ms']:.1f} ms)"
    return True, ""


def save_check(model_path, weights, engine, normal, fast, folder=FOLDER):
    os.makedirs(folder, exist_ok=True)
    with open(os.path.join(folder, MARKER), "w", encoding="utf-8") as f:
        json.dump({"model": None if engine == "mps" else os.path.basename(model_path), "for": fingerprint(weights, engine),
                   "normal": normal, "fast": fast}, f, indent=1)


def forget_check(folder=FOLDER):
    path = os.path.join(folder, MARKER)
    if os.path.exists(path):
        os.remove(path)


def checked_model(weights, folder=FOLDER):
    """(path, check) of a fast engine that passed on this computer, else (None, reason)."""
    path = os.path.join(folder, MARKER)
    if not os.path.isfile(path):
        return None, "not set up"
    with open(path, encoding="utf-8") as f:
        check = json.load(f)
    engine = check["for"]["engine"]
    model = os.path.join(folder, check["model"]) if check["model"] else weights
    if not os.path.exists(model):
        return None, "the fast copy is missing"
    if check["for"] != fingerprint(weights, engine):
        return None, "something changed since the check"
    # Ultralytics would try to pip-install a missing engine while SENSE starts
    if not works(engine):
        return None, f"{engine} does not work here any more"
    return model, check


def choose(model, load, large=False, env=None, folder=FOLDER, log=print):
    """The fast copy of `model` when it passed its check here, else `model` itself."""
    if large or switched_off(env):
        return model
    try:
        path, info = checked_model(str(model.ckpt_path), folder)
        if path is None:
            if info != "not set up":
                log(f"⚡ Fast object finding off: {info}. Run: python tools/speed_objects.py")
            return model
        import numpy as np
        fast = open_fast(info["for"]["engine"], path, load)
        fast.predict(np.zeros((720, 1280, 3), np.uint8), verbose=False)      # must really run
        if dict(fast.names) != dict(model.names):
            raise ValueError("its object names differ")
        fast.predictor = None        # SENSE's own first call sets its thresholds and tracker
        log(f"⚡ Fast object finding on: {info['fast']['ms']:.0f} ms a picture instead of "
            f"{info['normal']['ms']:.0f} ms when it was checked")
        return fast
    except Exception as e:           # noqa: BLE001  speed only, never a reason to stop
        log(f"⚡ Fast object finding off ({e}); using the normal model.")
        return model


if __name__ == "__main__":
    sys.exit("Run: python tools/speed_objects.py")
