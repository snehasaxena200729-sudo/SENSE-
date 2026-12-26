"""
tools/speed_objects.py - make SENSE's object finding faster on THIS computer.

    python tools/speed_objects.py            make the fast copy, check it, turn it on if it passes
    python tools/speed_objects.py --off      go back to the normal model

Tries every fast engine that works on this computer (fast_objects.py: CoreML and the
graphics chip on an Apple Mac, OpenVINO on any), then runs the normal model and each of them on the
128 COCO128 photos (7 MB, downloaded once) and prints the time per picture and the
objects each one finds, at SENSE's own thresholds. SENSE then uses the fastest one that
is at least 1.3x faster and finds as many objects, or the normal model if none is. Takes a few minutes.
Close SENSE first, so that the two do not slow each other down.
"""
import argparse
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
import numpy as np  # noqa: E402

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
    fast_objects.forget_check()              # until an engine passes, SENSE uses the normal model
    from ultralytics import YOLO
    import detect_images
    models, paths = {"normal": YOLO(WEIGHTS)}, {}
    for engine in fast_objects.engines_for():
        if not fast_objects.works(engine):
            print(f"Skipping {engine}: not installed, or not made for this Python version.")
            continue
        print(f"Preparing {engine} ...")
        try:
            path = WEIGHTS if engine == "mps" else make_copy(WEIGHTS, engine)
            m = fast_objects.open_fast(engine, path, YOLO)
            m.predict(np.zeros((720, 1280, 3), np.uint8), verbose=False)       # must really run
        except Exception as e:               # noqa: BLE001  the others may still work
            print(f"Skipping {engine}: {e}")
            continue
        models[engine], paths[engine] = m, path
    if not paths:
        print("No fast engine works here yet. Run:  pip install openvino   and try again.\n"
              "SENSE keeps the normal model.")
        return 1
    print("Comparing on 128 photos ...")
    r = score(models, detect_images.coco128())
    for name, x in r.items():
        print(f"   {name:9s} {x['ms']:6.1f} ms a picture   {x['found']} of {x['objects']} objects found   "
              f"{x['wrong']} wrong boxes")
    good = []
    for engine in paths:
        ok, why = fast_objects.verdict(r["normal"], r[engine])
        if ok:
            good.append(engine)
        else:
            print(f"Not using {engine}: {why}.")
    if not good:
        print("SENSE keeps the normal model.")
        return 1
    best = min(good, key=lambda e: r[e]["ms"])
    fast_objects.save_check(paths[best], WEIGHTS, best, r["normal"], r[best])
    print(f"Turned on: {best}, {r['normal']['ms'] / r[best]['ms']:.1f}x faster. SENSE uses it from the next start.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
