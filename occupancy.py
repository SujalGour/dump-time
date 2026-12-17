"""Turns enter/exit events into visits, with rules that keep the stats clean."""
import logging
import threading
import time

log = logging.getLogger("occupancy")


class Occupancy:
    def __init__(self, db, cfg):
        self.db = db
        self.cfg = cfg
        self.lock = threading.Lock()
        self.visit_id = None
        self.start = None
        self.enter_name = None
        self.last_closed = None  # (visit_id, track_id) so a late face can still name it
        self.today = db.today_count()
        self.paused = False

    @property
    def occupied(self):
        return self.visit_id is not None

    def state(self):
        with self.lock:
            return {"occupied": self.occupied, "since": self.start, "paused": self.paused,
                    "today": self.today}

    def enter(self, name, now):
        with self.lock:
            if self.occupied:
                log.info("Enter seen while already occupied: ignored")
                return
            self.visit_id = self.db.start_visit(name or "Unknown", now)
            self.start = now
            self.enter_name = name
            log.info("ENTER visit %s (%s)", self.visit_id, name or "unknown")

    def exit(self, name, now, track_id=None):
        with self.lock:
            if not self.occupied:
                log.info("Exit seen while free (missed the entry): ignored")
                return
            vid, dur = self.visit_id, now - self.start
            who = name or self.enter_name or "Unknown"
            self.visit_id = self.start = self.enter_name = None
            if dur < self.cfg["min_visit_seconds"]:
                self.db.delete(vid)
                log.info("EXIT after %.0fs: too short, not counted", dur)
                return
            self.db.end_visit(vid, who, now)
            self.today = self.db.today_count()
            self.last_closed = (vid, track_id, who)
            log.info("EXIT visit %s: %s, %.0fs", vid, who, dur)

    def late_name(self, track_id, name):
        """A face recognised after the person left the door zone."""
        with self.lock:
            if name and self.last_closed and self.last_closed[1] == track_id and self.last_closed[2] == "Unknown":
                self.db.rename(self.last_closed[0], name)
                self.last_closed = None

    def mark_free(self, now):
        with self.lock:
            if self.occupied:
                self.db.end_visit(self.visit_id, self.enter_name or "Unknown", now)
                self.visit_id = self.start = self.enter_name = None
                self.today = self.db.today_count()

    def tick(self, now):
        with self.lock:
            if self.occupied and now - self.start > self.cfg["max_visit_minutes"] * 60:
                self.db.end_visit(self.visit_id, self.enter_name or "Unknown", now, status="timeout")
                log.info("Visit %s closed automatically after %s min", self.visit_id, self.cfg["max_visit_minutes"])
                self.visit_id = self.start = self.enter_name = None

    def refresh_today(self):
        with self.lock:
            self.today = self.db.today_count()
