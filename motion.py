"""Finds moving people and decides when someone goes in or comes out of the door zone.

How it works:
  * The privacy mask is blacked out first, so nothing behind it is ever analysed.
  * A background model finds moving blobs (people) and follows each one as a "track".
  * ENTER: a track that came from outside the door zone disappears inside it.
  * EXIT:  a track that first appears inside the door zone walks out of it.
A door swinging stays inside the zone, so it never counts as either.
"""
import time
from collections import Counter

import cv2
import numpy as np


class Track:
    def __init__(self, tid, c, box, in_zone, now):
        self.id = tid
        self.c = c
        self.box = box
        self.hits = 1
        self.misses = 0
        self.first_seen = now
        self.started_in_zone = in_zone
        self.in_zone = in_zone
        self.exited = False
        self.names = Counter()

    def best_name(self):
        if not self.names:
            return None
        return self.names.most_common(1)[0][0]


class ZoneTracker:
    WARMUP_SECONDS = 4

    def __init__(self, size, door_zone, privacy_mask, min_area=0.01):
        self.w, self.h = size
        self.bg = cv2.createBackgroundSubtractorMOG2(history=500, varThreshold=32, detectShadows=True)
        self.kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
        self.tracks = {}
        self.next_id = 1
        self.started = None
        self.min_area = min_area
        self.set_zones(door_zone, privacy_mask)

    def _poly(self, pts):
        if not pts or len(pts) < 3:
            return None
        return np.array([[int(x * self.w), int(y * self.h)] for x, y in pts], np.int32)

    def set_zones(self, door_zone, privacy_mask):
        self.door = self._poly(door_zone)
        self.mask = self._poly(privacy_mask)

    def ready(self):
        return self.door is not None

    def apply_mask(self, frame):
        if self.mask is not None:
            cv2.fillPoly(frame, [self.mask], (0, 0, 0))
        return frame

    def inside(self, c):
        return self.door is not None and cv2.pointPolygonTest(self.door, (float(c[0]), float(c[1])), False) >= 0

    def blobs(self, frame):
        small = cv2.GaussianBlur(cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY), (7, 7), 0)
        fg = self.bg.apply(small)
        _, fg = cv2.threshold(fg, 200, 255, cv2.THRESH_BINARY)  # drop shadows (127)
        fg = cv2.morphologyEx(fg, cv2.MORPH_OPEN, self.kernel)
        fg = cv2.dilate(fg, self.kernel, iterations=3)
        area = self.w * self.h
        if cv2.countNonZero(fg) > 0.5 * area:  # light switched on/off: ignore this frame
            return None
        contours, _ = cv2.findContours(fg, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        out = []
        for cnt in contours:
            a = cv2.contourArea(cnt)
            if a < self.min_area * area:
                continue
            x, y, w, h = cv2.boundingRect(cnt)
            out.append(((x + w / 2, y + h / 2), (x, y, w, h)))
        return out

    def update(self, blobs, now, max_dist_frac=0.25, max_misses=8):
        """Returns a list of (event, track): event is 'enter', 'exit' or 'gone'."""
        events = []
        if self.started is None:
            self.started = now
        if blobs is None:  # lighting jump: start over
            self.tracks.clear()
            return events
        warm = now - self.started > self.WARMUP_SECONDS
        max_d = max_dist_frac * self.w
        unmatched = list(range(len(blobs)))
        pairs = []
        for tid, t in self.tracks.items():
            for i in unmatched:
                d = np.hypot(t.c[0] - blobs[i][0][0], t.c[1] - blobs[i][0][1])
                if d < max_d:
                    pairs.append((d, tid, i))
        pairs.sort()
        used_t, used_b = set(), set()
        for d, tid, i in pairs:
            if tid in used_t or i in used_b:
                continue
            used_t.add(tid); used_b.add(i)
            t = self.tracks[tid]
            t.c, t.box = blobs[i]
            t.hits += 1
            t.misses = 0
            t.in_zone = self.inside(t.c)
            if t.started_in_zone and not t.in_zone and not t.exited and t.hits >= 3:
                t.exited = True
                if warm:
                    events.append(("exit", t))
        new_ids = set()
        for i in range(len(blobs)):
            if i not in used_b:
                c, box = blobs[i]
                t = Track(self.next_id, c, box, self.inside(c), now)
                self.tracks[t.id] = t
                new_ids.add(t.id)
                self.next_id += 1
        for tid in list(self.tracks):
            t = self.tracks[tid]
            if tid in used_t or tid in new_ids:
                continue
            t.misses += 1
            if t.misses > max_misses:
                del self.tracks[tid]
                if warm and t.in_zone and not t.started_in_zone and t.hits >= 4:
                    events.append(("enter", t))
                elif t.exited:
                    events.append(("gone", t))
        return events

    def track_at(self, point):
        """The track whose box contains a point (used to attach a face to a person)."""
        for t in self.tracks.values():
            x, y, w, h = t.box
            if x <= point[0] <= x + w and y <= point[1] <= y + h:
                return t
        return None

    def draw(self, frame, faces=()):
        if self.door is not None:
            cv2.polylines(frame, [self.door], True, (0, 200, 255), 2)
            cv2.putText(frame, "door zone", tuple(int(v) for v in self.door[0]), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 200, 255), 1)
        for t in self.tracks.values():
            x, y, w, h = t.box
            col = (0, 0, 255) if t.in_zone else (0, 255, 0)
            cv2.rectangle(frame, (x, y), (x + w, y + h), col, 2)
            cv2.putText(frame, f"#{t.id} {t.best_name() or ''}", (x, max(12, y - 4)), cv2.FONT_HERSHEY_SIMPLEX, 0.5, col, 1)
        for (x, y, w, h), name in faces:
            cv2.rectangle(frame, (x, y), (x + w, y + h), (255, 200, 0), 2)
            cv2.putText(frame, name or "?", (x, y + h + 14), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 200, 0), 1)
        return frame
