"""Bathroom door tracker: camera + display + LEDs + phone dashboard, all in one program.

Run:  python3 app.py      Dashboard:  http://raspberrypi.local:5000
"""
import logging
import os
import signal
import threading
import time
from collections import deque

import cv2

import config
from camera import Camera
from db import DB
from hardware import Hardware
from motion import ZoneTracker
from occupancy import Occupancy

BASE = os.path.dirname(os.path.abspath(__file__))
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s: %(message)s", datefmt="%H:%M:%S")
log = logging.getLogger("app")


class App:
    FACE_EVERY = 3        # run face detection on every 3rd frame
    FACE_MEMORY = 4.0     # seconds a recognised face stays linked to the door

    def __init__(self):
        self.cfg = config.load()
        os.makedirs(os.path.join(BASE, "data"), exist_ok=True)
        self.db = DB(os.path.join(BASE, "data", "visits.db"))
        self.occ = Occupancy(self.db, self.cfg)
        self.hw = Hardware(self.cfg["pins"], self.cfg["brightness"])
        c = self.cfg["camera"]
        self.cam = Camera(c["width"], c["height"], c["fps"], c["rotate"])
        self.faces = None
        try:
            from faces import FaceEngine
            self.faces = FaceEngine(os.path.join(BASE, "faces"), self.cfg["face_match_threshold"])
        except Exception as e:
            log.warning("Face recognition off (%s). Run setup.sh to download the models.", e)
        self.tracker = None
        self.running = True
        self.snapshot = None          # JPEG bytes, made only while the Setup page is open
        self.snapshot_wanted = 0.0
        self.recent_faces = deque()   # (time, name)
        self.enroll = None            # {"name", "embs", "target", "last", "msg"}
        self.status = "starting"

    # ---------- camera loop ----------
    def vision_loop(self):
        cam_on = False
        frame_i = 0
        period = 1.0 / self.cfg["camera"]["fps"]
        t_start = time.time()
        while self.running:
            t0 = time.time()
            if self.occ.paused:
                if cam_on:
                    self.cam.stop(); cam_on = False; self.tracker = None
                self.status = "paused"
                time.sleep(0.3)
                continue
            if not cam_on:
                try:
                    self.cam.start(); cam_on = True
                except Exception as e:
                    self.status = f"camera error: {e}"
                    log.error("Camera failed to start: %s", e)
                    time.sleep(5)
                    continue
            frame = self.cam.read()
            frame_i += 1
            if frame is None:
                if self.cam.src:  # test video finished
                    self.running = False
                    break
                continue
            # With a test video, time follows the video so a 30 s visit takes 30 s of video
            now = t_start + frame_i * period if self.cam.src else time.time()
            if self.tracker is None:
                h, w = frame.shape[:2]
                self.tracker = ZoneTracker((w, h), self.cfg["door_zone"], self.cfg["privacy_mask"], self.cfg["min_blob_area"])
            self.tracker.apply_mask(frame)  # privacy first: masked pixels are never analysed
            face_boxes = []
            if self.faces and (frame_i % self.FACE_EVERY == 0 or self.enroll):
                face_boxes = self.handle_faces(frame, now)
            if self.tracker.ready():
                self.status = "watching"
                for ev, t in self.tracker.update(self.tracker.blobs(frame), now):
                    name = t.best_name() or self.recent_name(now)
                    if ev == "enter":
                        self.occ.enter(name, now)
                    elif ev == "exit":
                        self.occ.exit(name, now, t.id)
                    elif ev == "gone":
                        self.occ.late_name(t.id, t.best_name())
            else:
                self.status = "draw the door zone on the Setup page"
            self.occ.tick(now)
            if now - self.snapshot_wanted < 5:
                view = self.tracker.draw(frame.copy(), face_boxes)
                self.snapshot = cv2.imencode(".jpg", view, [cv2.IMWRITE_JPEG_QUALITY, 70])[1].tobytes()
            else:
                self.snapshot = None
            if self.cam.src:
                continue  # test video: run as fast as possible
            time.sleep(max(0, period - (time.time() - t0)))
        if cam_on:
            self.cam.stop()

    def handle_faces(self, frame, now):
        boxes = []
        rows = self.faces.detect(frame)
        if self.enroll:
            self.enroll_step(frame, rows, now)
        for row in rows:
            x, y, w, h = (int(v) for v in row[:4])
            name, score = self.faces.identify(self.faces.embed(frame, row)) if self.faces.people else (None, 0)
            boxes.append(((x, y, w, h), name))
            if name:
                self.recent_faces.append((now, name))
                t = self.tracker.track_at((x + w / 2, y + h / 2)) if self.tracker else None
                if t:
                    t.names[name] += 1
        while self.recent_faces and now - self.recent_faces[0][0] > self.FACE_MEMORY:
            self.recent_faces.popleft()
        return boxes

    def recent_name(self, now):
        names = [n for t, n in self.recent_faces if now - t <= self.FACE_MEMORY]
        return max(set(names), key=names.count) if names else None

    # ---------- adding a face ----------
    def start_enroll(self, name, target=20):
        self.enroll = {"name": name, "embs": [], "target": target, "last": 0, "msg": "Look at the camera",
                       "started": time.time()}

    def enroll_step(self, frame, rows, now):
        e = self.enroll
        if now - e["started"] > 90:
            e["msg"] = "Timed out: no clear face found. Check the light and try again."
            e["done"] = True
            self.enroll = None
            self.last_enroll = e
            return
        if len(rows) == 0:
            e["msg"] = "No face found: stand 1-2 m from the camera, facing it"
            return
        if len(rows) > 1:
            e["msg"] = "More than one face: only the person being added should be in view"
            return
        row = rows[0]
        if row[-1] < 0.9 or now - e["last"] < 0.4:
            return
        e["embs"].append(self.faces.embed(frame, row))
        e["last"] = now
        e["msg"] = "Slowly turn your head a little left, right, up and down"
        if len(e["embs"]) >= e["target"]:
            self.faces.save_person(e["name"], e["embs"])
            e["msg"] = f"Done! {e['name']} added."
            e["done"] = True
            self.last_enroll = e
            self.enroll = None
            log.info("Added face for %s", e["name"])

    # ---------- display ----------
    def display_loop(self):
        n = 0
        while self.running:
            self.hw.update(self.occ.state())
            n += 1
            if n % 240 == 0:  # once a minute: new day resets the count
                self.occ.refresh_today()
            time.sleep(0.25)

    def run(self):
        from web import create_web
        threading.Thread(target=self.vision_loop, daemon=True).start()
        threading.Thread(target=self.display_loop, daemon=True).start()
        web = create_web(self)
        def stop(*_):
            self.running = False
            time.sleep(0.5)
            self.hw.close()
            os._exit(0)
        signal.signal(signal.SIGTERM, stop)
        signal.signal(signal.SIGINT, stop)
        log.info("Dashboard on http://%s.local:%s", os.uname().nodename, self.cfg["web_port"])
        web.run(host="0.0.0.0", port=self.cfg["web_port"], threaded=True)


if __name__ == "__main__":
    App().run()
