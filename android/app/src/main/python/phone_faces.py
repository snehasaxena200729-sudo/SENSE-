"""OpenCV's face finder (YuNet) and face recogniser (SFace) for the older OpenCV inside the app.

The models are the ones SENSE uses on the computer (face_id.py). Only the arithmetic around them,
which OpenCV has had built in since 4.8, is written out here, with the same results
(android/tests/test_phone_python.py compares the two). Both classes have the calls face_id.FaceID makes.
"""
import cv2
import numpy as np

# where SFace expects the eyes, the nose and the corners of the mouth in its 112 x 112 picture
FACE_POINTS = np.array([[38.2946, 51.6963], [73.5318, 51.5014], [56.0252, 71.7366], [41.5493, 92.3655],
                        [70.7299, 92.2041]])
STEPS = (8, 16, 32)
PARTS = [f"{part}_{s}" for part in ("cls", "obj", "bbox", "kps") for s in STEPS]


class FaceDetectorYN:
    def __init__(self, model, min_score, max_overlap, keep):
        self.net = cv2.dnn.readNet(model)
        self.min_score, self.max_overlap, self.keep = min_score, max_overlap, keep

    @classmethod
    def create(cls, model, _config, _size, score_threshold=0.9, nms_threshold=0.3, top_k=5000):
        return cls(model, score_threshold, nms_threshold, top_k)

    def setInputSize(self, _size):
        pass                              # taken from each picture

    def detect(self, picture):
        """(1, rows of x, y, width, height, 5 points, score) or (1, None), as OpenCV does."""
        h, w = picture.shape[:2]
        full_h, full_w = -(-h // 32) * 32, -(-w // 32) * 32
        padded = cv2.copyMakeBorder(picture, 0, full_h - h, 0, full_w - w, cv2.BORDER_CONSTANT, value=0)
        self.net.setInput(cv2.dnn.blobFromImage(padded))
        out = dict(zip(PARTS, self.net.forward(PARTS)))
        rows = []
        for s in STEPS:
            cols = full_w // s
            sure, there = (np.clip(out[f"{p}_{s}"].reshape(-1), 0, 1) for p in ("cls", "obj"))
            score = np.sqrt(sure * there)
            i = np.flatnonzero(score >= self.min_score)
            if not len(i):
                continue
            at = np.c_[i % cols, i // cols].astype(np.float32)
            box = out[f"bbox_{s}"].reshape(-1, 4)[i]
            middle, size = (at + box[:, :2]) * s, np.exp(box[:, 2:]) * s
            points = (out[f"kps_{s}"].reshape(-1, 5, 2)[i] + at[:, None]) * s
            rows.append(np.c_[middle - size / 2, size, points.reshape(-1, 10), score[i]])
        if not rows:
            return 1, None
        rows = np.concatenate(rows).astype(np.float32)
        best = cv2.dnn.NMSBoxes(rows[:, :4].astype(float).tolist(), rows[:, 14].astype(float).tolist(),
                                self.min_score, self.max_overlap, top_k=self.keep)
        return 1, rows[np.asarray(best).reshape(-1)]


class FaceRecognizerSF:
    def __init__(self, model):
        self.net = cv2.dnn.readNet(model)

    @classmethod
    def create(cls, model, _config):
        return cls(model)

    def alignCrop(self, picture, face):
        """The face turned upright and cut out, so that eyes, nose and mouth are where SFace expects them."""
        have = np.asarray(face[4:14], np.float64).reshape(5, 2)
        mid_have, mid_want = have.mean(0), FACE_POINTS.mean(0)
        a, b = have - mid_have, FACE_POINTS - mid_want
        u, size, vt = np.linalg.svd(b.T @ a / 5)
        flip = np.array([1.0, np.sign(np.linalg.det(u) * np.linalg.det(vt))])
        turn = u @ np.diag(flip) @ vt
        grow = (size * flip).sum() / a.var(0).sum()
        move = mid_want - grow * turn @ mid_have
        return cv2.warpAffine(picture, np.c_[grow * turn, move], (112, 112), flags=cv2.INTER_LINEAR)

    def feature(self, aligned):
        self.net.setInput(cv2.dnn.blobFromImage(aligned, 1.0, (112, 112), (0, 0, 0), True, False))
        return self.net.forward("fc1").copy()
