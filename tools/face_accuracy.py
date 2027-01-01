"""How often does SENSE take one stranger for another? Measured on photos of people who are all different.

    python tools/face_accuracy.py fairface_label_val.csv folder_with_the_pictures

FairFace (https://github.com/joojs/fairface, validation pictures, padding 1.25) gives origin, sex and age of each
person, so the groups that look alike to the face model can be seen one by one. The pictures stay where they are.
"""
import csv
import os
import sys

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import cv2  # noqa: E402

import face_id  # noqa: E402

AGES = {"under 20": ("3-9", "10-19"), "20 to 39": ("20-29", "30-39"),
        "40 and over": ("40-49", "50-59", "60-69", "more than 70")}
OLD = 0.363                     # cosine, as OpenCV publishes it


def embeddings(files, face):
    out = []
    for path in files:
        picture = cv2.imread(path)
        if picture is None:
            continue
        h, w = picture.shape[:2]
        face.detector.setInputSize((w, h))
        _, found = face.detector.detect(picture)
        if found is None:
            continue
        f = max(found, key=lambda f: f[2] * f[3])
        if face_id.face_quality_ok(f):
            out.append(face.embed(picture, f))
    return out


def main(labels, folder, origin="Indian", most=150):
    face = face_id.FaceID.create()
    if face is None:
        sys.exit("The face models are missing.")
    with open(labels, newline="") as f:
        rows = [r for r in csv.DictReader(f) if r["race"] == origin]
    print(f"{origin} strangers taken for each other, at most {most} people in a group")
    for sex in ("Female", "Male"):
        for name, ages in AGES.items():
            files = [os.path.join(folder, os.path.basename(r["file"])) for r in rows
                     if r["gender"] == sex and r["age"] in ages][:most]
            e = embeddings(files, face)
            pairs = [(e[i], e[j]) for i in range(len(e)) for j in range(i)]
            pairs = [p for p in pairs if face_id.cosine(*p) < 0.8]        # the same photo twice
            if not pairs:
                continue
            old = np.mean([face_id.cosine(*p) >= OLD for p in pairs])
            new = np.mean([face_id.likeness(*p) >= face_id.MATCH_THRESHOLD for p in pairs])
            print(f"  {sex:6} {name:11} {len(e):4} people, {len(pairs):6} pairs: before {old:.2%}, now {new:.3%}")


if __name__ == "__main__":
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    main(*sys.argv[1:4])
