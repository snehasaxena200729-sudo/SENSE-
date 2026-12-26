"""
tools/speed_objects.py - make SENSE's object finding faster on THIS computer.

    python tools/speed_objects.py            make the fast copy, check it, turn it on if it passes
    python tools/speed_objects.py --off      go back to the normal model

Converts yolov8s.pt for this computer's fast engine (fast_objects.py: CoreML on an
Apple Mac, OpenVINO elsewhere), then runs the normal model and the fast copy on the
128 COCO128 photos (7 MB, downloaded once) and prints the time per picture and the
objects each one finds, at SENSE's own thresholds. The fast copy is used by SENSE only
if it is at least 1.3x faster and finds as many objects. Takes a few minutes.
Close SENSE first, so that the two do not slow each other down.
"""
import argparse
import importlib.util
import os
import shutil
import statistics
import sys
import time

os.environ["YOLO_AUTOINSTALL"] = "false"       # never change the installed packages by itself
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))

import cv2  # noqa: E402

import fast_objects  # noqa: E402
import platform_audio  # noqa: E402

WEIGHTS = os.path.join(ROOT, "yolov8s.pt")


def make_copy(weights, engine, folder=fast_objects.FOLDER):
    """Export next to a copy of the weights, so nothing is written into the repo folder."""
    from ultralytics import YOLO
    os.makedirs(folder, exist_ok=True)
    local = os.path.join(folder, os.path.basename(weights))
    shutil.copy(weights, local)
    try:
        return str(YOLO(local).export(**fast_objects.export_options(engine))).rstrip("/\\")
    finally:
        os.remove(local)


def score(models, photos):
    """{name: {"ms", "found", "objects", "wrong"}}. The models take turns on every
    photo, so a computer that slows down (heat, other programs) slows both."""
    import detect_images as D
    D.COCO_NAMES.update(dict(next(iter(models.values())).names))
    out = {n: {"ms": [], "found": 0, "objects": 0, "wrong": 0} for n in models}
    camera = cv2.resize(cv2.imread(photos[0][0]), (1280, 720))
    for m in models.values():
        for _ in range(5):
            m.predict(camera, conf=0.10, verbose=False)
    for path, gts in photos:
        img = cv2.imread(path)
        camera = cv2.resize(img, (1280, 720))            # time: a picture the size of the camera's
        for name, m in models.items():
            t = time.perf_counter()
            m.predict(camera, conf=0.10, verbose=False)
            out[name]["ms"].append((time.perf_counter() - t) * 1000)
            dets = D.predict(m, img, D.COCO_NAMES, "coco")
            rows, wrong, _ = D.score_image(gts, dets, [], dets)
            rows = [r for r in rows if not r["small"]]
            out[name]["found"] += sum(r["coco"] for r in rows)
            out[name]["objects"] += len(rows)
            out[name]["wrong"] += len(wrong)
    for r in out.values():
        r["ms"] = round(statistics.median(r["ms"]), 2)
    return out


def main():
    platform_audio.ensure_utf8_console()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--off", action="store_true", help="use the normal model again")
    a = ap.parse_args()
    if a.off:
        fast_objects.forget_check()
        print("SENSE uses the normal model again.")
        return 0
    engine = fast_objects.engine_for()
    package = fast_objects.ENGINES[engine]["package"]
    if importlib.util.find_spec(package) is None:
        print(f"This needs one more package. Run:  pip install {package}")
        return 1
    fast_objects.forget_check()              # until the new copy passes, SENSE uses the normal model
    print(f"Making the fast copy ({engine}) ...")
    try:
        path = make_copy(WEIGHTS, engine)
    except Exception as e:                   # noqa: BLE001
        print(f"The fast copy could not be made: {e}\nSENSE keeps the normal model.")
        return 1
    from ultralytics import YOLO
    import detect_images
    print("Comparing both on 128 photos ...")
    r = score({"normal": YOLO(WEIGHTS), "fast": YOLO(path, task="detect")}, detect_images.coco128())
    for name, x in r.items():
        print(f"   {name:7s} {x['ms']:6.1f} ms a picture   {x['found']} of {x['objects']} objects found   "
              f"{x['wrong']} wrong boxes")
    ok, why = fast_objects.verdict(r["normal"], r["fast"])
    if not ok:
        print(f"Not turned on: {why}. SENSE keeps the normal model.")
        return 1
    fast_objects.save_check(path, WEIGHTS, engine, r["normal"], r["fast"])
    print(f"Turned on: {r['normal']['ms'] / r['fast']['ms']:.1f}x faster. SENSE uses it from the next start.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
