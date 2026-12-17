"""Visit storage and stats (SQLite). Only names and times are stored, never images."""
import sqlite3
import threading
import time

SCHEMA = """
CREATE TABLE IF NOT EXISTS visits(
  id INTEGER PRIMARY KEY,
  name TEXT NOT NULL DEFAULT 'Unknown',
  start_ts REAL NOT NULL,
  end_ts REAL,
  duration REAL,
  status TEXT NOT NULL DEFAULT 'open'   -- open | done | timeout
);
CREATE INDEX IF NOT EXISTS visits_start ON visits(start_ts);
"""
DONE = "status='done'"
LOCAL_DAY = "date(start_ts,'unixepoch','localtime')"


def _day_start(ts=None):
    t = time.localtime(ts or time.time())
    return time.mktime((t.tm_year, t.tm_mon, t.tm_mday, 0, 0, 0, 0, 0, -1))


class DB:
    def __init__(self, path):
        self.lock = threading.Lock()
        self.con = sqlite3.connect(path, check_same_thread=False)
        self.con.row_factory = sqlite3.Row
        self.con.executescript(SCHEMA)
        # A visit left open by a crash or power cut becomes a timeout to review
        self.con.execute("UPDATE visits SET status='timeout' WHERE status='open'")
        self.con.commit()

    def _q(self, sql, args=()):
        with self.lock:
            return [dict(r) for r in self.con.execute(sql, args).fetchall()]

    def _x(self, sql, args=()):
        with self.lock:
            cur = self.con.execute(sql, args)
            self.con.commit()
            return cur.lastrowid

    # ---- writes ----
    def start_visit(self, name, ts):
        return self._x("INSERT INTO visits(name,start_ts) VALUES(?,?)", (name, ts))

    def end_visit(self, vid, name, end_ts, status="done"):
        self._x("UPDATE visits SET name=?, end_ts=?, duration=?-start_ts, status=? WHERE id=?",
                (name, end_ts, end_ts, status, vid))

    def rename(self, vid, name):
        self._x("UPDATE visits SET name=? WHERE id=?", (name, vid))

    def keep_timeout(self, vid):
        self._x("UPDATE visits SET status='done' WHERE id=? AND status='timeout'", (vid,))

    def delete(self, vid):
        self._x("DELETE FROM visits WHERE id=?", (vid,))

    def delete_person(self, name):
        self._x("DELETE FROM visits WHERE name=?", (name,))

    # ---- reads ----
    def today_count(self):
        return self._q(f"SELECT COUNT(*) n FROM visits WHERE {DONE} AND start_ts>=?", (_day_start(),))[0]["n"]

    def stats(self):
        now = time.time()
        today = _day_start(now)
        lt = time.localtime(now)
        week = _day_start(now - lt.tm_wday * 86400)  # Monday
        per_person = """SELECT name, COUNT(*) visits, SUM(duration) total, AVG(duration) avg,
                        MAX(duration) longest FROM visits WHERE {} AND start_ts>=? GROUP BY name
                        ORDER BY visits DESC, total DESC"""
        hours = {r["h"]: r["n"] for r in self._q(
            f"SELECT CAST(strftime('%H',start_ts,'unixepoch','localtime') AS INT) h, COUNT(*) n "
            f"FROM visits WHERE {DONE} AND start_ts>=? GROUP BY h", (now - 30 * 86400,))}
        days = {r["d"]: r["n"] for r in self._q(
            f"SELECT {LOCAL_DAY} d, COUNT(*) n FROM visits WHERE {DONE} AND start_ts>=? GROUP BY d",
            (_day_start(now - 13 * 86400),))}
        last14 = []
        for i in range(13, -1, -1):
            d = time.strftime("%Y-%m-%d", time.localtime(now - i * 86400))
            last14.append({"day": d, "n": days.get(d, 0)})
        longest = self._q(f"SELECT name, duration, start_ts FROM visits WHERE {DONE} ORDER BY duration DESC LIMIT 1")
        busiest_day = self._q(f"SELECT name, {LOCAL_DAY} d, COUNT(*) n FROM visits WHERE {DONE} "
                              f"GROUP BY name, d ORDER BY n DESC LIMIT 1")
        totals = self._q(f"SELECT COUNT(*) n, SUM(duration) total FROM visits WHERE {DONE} AND start_ts>=?", (today,))[0]
        return {
            "today": {"visits": totals["n"], "total": totals["total"] or 0,
                      "people": self._q(per_person.format(DONE), (today,))},
            "week": self._q(per_person.format(DONE), (week,)),
            "hours": [hours.get(h, 0) for h in range(24)],
            "last14": last14,
            "records": {"longest": longest[0] if longest else None,
                        "busiest_day": busiest_day[0] if busiest_day else None},
            "recent": self._q("SELECT id, name, start_ts, duration, status FROM visits "
                              "WHERE status!='open' ORDER BY start_ts DESC LIMIT 40"),
        }
