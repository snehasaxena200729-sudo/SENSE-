"""
tools/export_phone_models.py - the object models in the formats the Android test app uses.

    pip install ultralytics onnx onnxslim "litert-torch>=0.11.0"
    python tools/export_phone_models.py

Writes to android/app/src/main/assets/ (not in git, made again by the GitHub build):
    yolov8s.onnx, yolov8n.onnx   for ONNX Runtime, any picture size
    yolov8s.tflite               for LiteRT, 640 x 640
    coco.txt                     class names
and to android/app/src/androidTest/assets/ one photo with what the original PyTorch model
finds in it, so the app's own picture code can be checked against it.
"""
import json
import os
import shutil
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ASSETS = os.path.join(ROOT, "android", "app", "src", "main", "assets")
TEST_ASSETS = os.path.join(ROOT, "android", "app", "src", "androidTest", "assets")
SCORE = 0.45


def main():
    import cv2
    from ultralytics import YOLO
    from ultralytics.utils import ASSETS as PHOTOS

    os.makedirs(ASSETS, exist_ok=True)
    os.makedirs(TEST_ASSETS, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        for name, fmt, options in (("yolov8s", "onnx", {"dynamic": True}), ("yolov8n", "onnx", {"dynamic": True}),
                                   ("yolov8s", "litert", {})):
            weights = shutil.copy(os.path.join(ROOT, name + ".pt"), tmp)
            made = str(YOLO(weights).export(format=fmt, imgsz=640, **options))
            shutil.copy(made, os.path.join(ASSETS, name + (".onnx" if fmt == "onnx" else ".tflite")))

    model = YOLO(os.path.join(ROOT, "yolov8s.pt"))
    with open(os.path.join(ASSETS, "coco.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(model.names[i] for i in range(len(model.names))) + "\n")

    photo = cv2.resize(cv2.imread(str(PHOTOS / "bus.jpg")), (480, 640), interpolation=cv2.INTER_AREA)
    # rect=False: a full 640 x 640 square with grey bars, as the app does
    found = model.predict(photo, imgsz=640, conf=SCORE, rect=False, verbose=False)[0].boxes
    cv2.imwrite(os.path.join(TEST_ASSETS, "photo.png"), photo)
    with open(os.path.join(TEST_ASSETS, "expected.json"), "w", encoding="utf-8") as f:
        json.dump([{"name": model.names[int(c)], "score": float(s), "box": [float(v) for v in b]}
                   for c, s, b in zip(found.cls, found.conf, found.xyxy)], f, indent=1)
    for folder in (ASSETS, TEST_ASSETS):
        for name in sorted(os.listdir(folder)):
            print(f"{os.path.getsize(os.path.join(folder, name)) / 1e6:7.1f} MB  {name}")


if __name__ == "__main__":
    main()
