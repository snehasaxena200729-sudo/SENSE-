"""
tools/export_phone_models.py - the models the Android app carries, and the pictures its tests use.

    pip install ultralytics onnx onnxslim "litert-torch>=0.11.0"
    python tools/export_phone_models.py

Writes to android/app/src/main/assets/ (not in git, made again by the GitHub build):
    yolov8s.onnx, coco.txt          objects, for ONNX Runtime, any picture size
    yolov8s.tflite, trial.png       the same for the graphics chip, and a photo to try it with
    yolov8n-oiv7.onnx, oiv7.txt     doors, stairs and other parts of a room
    face and room models            the same files SENSE downloads on a computer
    eng.traineddata                 Tesseract's English
and to android/app/src/androidTest/assets/ photos with what the original PyTorch model finds
in them, so the app's own picture code can be checked against it.
"""
import hashlib
import json
import os
import shutil
import sys
import tempfile
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
ASSETS = os.path.join(ROOT, "android", "app", "src", "main", "assets")
TEST_ASSETS = os.path.join(ROOT, "android", "app", "src", "androidTest", "assets")
SCORE = 0.45
W, H = 480, 640                     # the picture the app gives the models
READER = ("https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/4.1.0/eng.traineddata",
          "7d4322bd2a7749724879683fc3912cb542f19906c83bcc1a52132556427170b2")


def small_models():
    import face_id
    from mapping import fingerprint
    face_id.MODEL_DIR = ASSETS
    if not face_id.ensure_models(True) or not fingerprint.ensure_model(True, ASSETS):
        raise SystemExit("a face or room model is missing")
    data = urllib.request.urlopen(READER[0], timeout=60).read()
    if hashlib.sha256(data).hexdigest() != READER[1]:
        raise SystemExit("eng.traineddata: checksum mismatch")
    with open(os.path.join(ASSETS, "eng.traineddata"), "wb") as f:
        f.write(data)


def camera_pictures(people):
    """What the phone's camera would see in the tests: two people, a street, a medicine and a shop's UPI code."""
    import cv2
    import numpy as np
    from ocr.tests import fake_notes
    from ocr.tests.helpers import scene
    w, h = 720, 960
    made = {}
    for name, path in people.items():
        photo = cv2.imread(path)
        finder = cv2.FaceDetectorYN.create(os.path.join(ASSETS, "face_detection_yunet_2023mar.onnx"), "",
                                           (photo.shape[1], photo.shape[0]), 0.8)
        x, y, fw = max(finder.detect(photo)[1], key=lambda f: f[2] * f[3])[:3]
        side = fw * 2.6                                         # someone standing close by
        left, top = x + fw / 2 - side / 2, y - fw * 0.8
        fit = cv2.getAffineTransform(np.float32([[left, top], [left + side, top], [left, top + side * h / w]]),
                                     np.float32([[0, 0], [w, 0], [0, h]]))
        made[name] = cv2.warpAffine(photo, fit, (w, h), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
    made["street"] = cv2.resize(cv2.imread(people["other"]), (w, h), interpolation=cv2.INTER_AREA)
    made["medicine"] = scene(["DOLO 650 TABLETS", "EXP 08/2031"], w=w, h=h, scale=0.9)
    code = cv2.resize(cv2.imread(os.path.join(ROOT, "android", "tests", "payment_code.png")), None, fx=8, fy=8,
                      interpolation=cv2.INTER_NEAREST)
    made["shop"] = scene([], w=w, h=h)
    made["shop"][300:300 + code.shape[0], 200:200 + code.shape[1]] = code
    note = cv2.resize(fake_notes.note_frame(500, "front", note_w=1150, seed=500), (w, w * 9 // 16),
                      interpolation=cv2.INTER_AREA)
    made["note"] = scene([], w=w, h=h)
    made["note"][280:280 + note.shape[0]] = note
    for name, picture in made.items():
        cv2.imwrite(os.path.join(TEST_ASSETS, name + ".png"), picture)


def main():
    import cv2
    from ultralytics import YOLO
    from ultralytics.utils import ASSETS as PHOTOS

    os.makedirs(ASSETS, exist_ok=True)
    os.makedirs(TEST_ASSETS, exist_ok=True)
    small_models()
    with tempfile.TemporaryDirectory() as tmp:
        for name, classes in (("yolov8s", "coco.txt"), ("yolov8n-oiv7", "oiv7.txt")):
            weights = os.path.join(tmp, name + ".pt")
            if os.path.exists(os.path.join(ROOT, name + ".pt")):
                shutil.copy(os.path.join(ROOT, name + ".pt"), weights)
            model = YOLO(weights)                              # downloads it when it is not in the repository
            made = str(model.export(format="onnx", imgsz=640, dynamic=True))
            shutil.copy(made, os.path.join(ASSETS, name + ".onnx"))
            if name == "yolov8s":
                shutil.copy(str(YOLO(weights).export(format="litert", imgsz=(H, W))), os.path.join(ASSETS, name + ".tflite"))
            with open(os.path.join(ASSETS, classes), "w", encoding="utf-8") as f:
                f.write("\n".join(model.names[i] for i in range(len(model.names))) + "\n")

    photo = cv2.resize(cv2.imread(str(PHOTOS / "bus.jpg")), (W, H), interpolation=cv2.INTER_AREA)
    model = YOLO(os.path.join(ROOT, "yolov8s.pt"))
    found = model.predict(photo, imgsz=(H, W), conf=SCORE, verbose=False)[0].boxes
    cv2.imwrite(os.path.join(TEST_ASSETS, "photo.png"), photo)
    cv2.imwrite(os.path.join(ASSETS, "trial.png"), photo)
    camera_pictures({"asha": str(PHOTOS / "zidane.jpg"), "other": str(PHOTOS / "bus.jpg")})
    with open(os.path.join(TEST_ASSETS, "expected.json"), "w", encoding="utf-8") as f:
        json.dump([{"name": model.names[int(c)], "score": float(s), "box": [float(v) for v in b]}
                   for c, s, b in zip(found.cls, found.conf, found.xyxy)], f, indent=1)
    for folder in (ASSETS, TEST_ASSETS):
        for name in sorted(os.listdir(folder)):
            print(f"{os.path.getsize(os.path.join(folder, name)) / 1e6:7.1f} MB  {name}")


if __name__ == "__main__":
    main()
