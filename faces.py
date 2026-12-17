"""Face detection (YuNet) and recognition (SFace), both built into OpenCV.

Only face "fingerprints" (128 numbers per photo) are saved in faces/<name>.npy, never photos.
"""
import logging
import os
import re

import cv2
import numpy as np

log = logging.getLogger("faces")
BASE = os.path.dirname(os.path.abspath(__file__))
MODELS = os.path.join(BASE, "models")


def clean_name(name):
    name = re.sub(r"[^A-Za-z0-9 _-]", "", name or "").strip()[:30]
    return name


class FaceEngine:
    def __init__(self, faces_dir, threshold=0.36):
        ver = tuple(int(x) for x in cv2.__version__.split(".")[:2])
        det = "face_detection_yunet_2023mar.onnx" if ver >= (4, 8) else "face_detection_yunet_2022mar.onnx"
        self.detector = cv2.FaceDetectorYN.create(os.path.join(MODELS, det), "", (320, 320), 0.8, 0.3, 50)
        self.recognizer = cv2.FaceRecognizerSF.create(os.path.join(MODELS, "face_recognition_sface_2021dec.onnx"), "")
        self.threshold = threshold
        self.dir = faces_dir
        os.makedirs(faces_dir, exist_ok=True)
        self.people = {}
        self.load()

    def load(self):
        self.people = {}
        for f in sorted(os.listdir(self.dir)):
            if f.endswith(".npy"):
                self.people[f[:-4]] = np.load(os.path.join(self.dir, f))
        log.info("Known people: %s", ", ".join(self.people) or "none yet")

    def names(self):
        return sorted(self.people)

    def detect(self, frame):
        """Returns rows: x, y, w, h, 10 landmark values, score."""
        h, w = frame.shape[:2]
        self.detector.setInputSize((w, h))
        _, faces = self.detector.detect(frame)
        return faces if faces is not None else np.empty((0, 15), np.float32)

    def embed(self, frame, face):
        aligned = self.recognizer.alignCrop(frame, face)
        f = self.recognizer.feature(aligned).flatten().astype(np.float32)
        return f / (np.linalg.norm(f) + 1e-9)

    def identify(self, emb):
        best, who = -1.0, None
        for name, embs in self.people.items():
            s = float(np.max(embs @ emb))
            if s > best:
                best, who = s, name
        return (who if best >= self.threshold else None), best

    def save_person(self, name, embs):
        np.save(os.path.join(self.dir, name + ".npy"), np.array(embs, np.float32))
        self.load()

    def delete_person(self, name):
        p = os.path.join(self.dir, clean_name(name) + ".npy")
        if os.path.exists(p):
            os.remove(p)
        self.load()
