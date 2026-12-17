"""Pi camera via picamera2. Set VIDEO_SOURCE=file.mp4 to test with a video instead."""
import os
import time

import cv2


class Camera:
    def __init__(self, width, height, fps, rotate=0):
        self.size, self.fps, self.rotate = (width, height), fps, rotate
        self.src = os.environ.get("VIDEO_SOURCE")
        self.cam = None

    def start(self):
        if self.src:
            self.cam = cv2.VideoCapture(int(self.src) if self.src.isdigit() else self.src)
            return
        from picamera2 import Picamera2
        self.cam = Picamera2()
        cfg = self.cam.create_video_configuration(
            main={"size": self.size, "format": "RGB888"},  # BGR order in memory, as OpenCV expects
            controls={"FrameRate": self.fps})
        self.cam.configure(cfg)
        self.cam.start()
        time.sleep(1)

    def stop(self):
        if self.cam is None:
            return
        if self.src:
            self.cam.release()
        else:
            self.cam.stop(); self.cam.close()
        self.cam = None

    def read(self):
        if self.src:
            ok, frame = self.cam.read()
            if not ok:
                return None
            frame = cv2.resize(frame, self.size)
        else:
            frame = self.cam.capture_array()
        if self.rotate == 90:
            frame = cv2.rotate(frame, cv2.ROTATE_90_CLOCKWISE)
        elif self.rotate == 180:
            frame = cv2.rotate(frame, cv2.ROTATE_180)
        elif self.rotate == 270:
            frame = cv2.rotate(frame, cv2.ROTATE_90_COUNTERCLOCKWISE)
        return frame
