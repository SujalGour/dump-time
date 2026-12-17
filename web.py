"""Phone dashboard and Setup page (Flask)."""
import time

from flask import Flask, Response, jsonify, render_template, request

import config
from faces import clean_name


def create_web(app):
    web = Flask(__name__)

    @web.get("/")
    def dashboard():
        return render_template("dashboard.html")

    @web.get("/setup")
    def setup():
        return render_template("setup.html")

    @web.get("/api/stats")
    def stats():
        s = app.db.stats()
        s["state"] = app.occ.state()
        s["now"] = time.time()
        s["status"] = app.status
        return jsonify(s)

    @web.post("/api/visit/<int:vid>")
    def rename(vid):
        name = clean_name(request.json.get("name"))
        if request.json.get("keep"):
            app.db.keep_timeout(vid)
        if name:
            app.db.rename(vid, name)
        app.occ.refresh_today()
        return jsonify(ok=True)

    @web.delete("/api/visit/<int:vid>")
    def delete(vid):
        app.db.delete(vid)
        app.occ.refresh_today()
        return jsonify(ok=True)

    @web.post("/api/pause")
    def pause():
        app.occ.paused = bool(request.json.get("paused"))
        return jsonify(ok=True, paused=app.occ.paused)

    @web.post("/api/mark_free")
    def mark_free():
        app.occ.mark_free(time.time())
        return jsonify(ok=True)

    @web.get("/api/snapshot.jpg")
    def snapshot():
        app.snapshot_wanted = time.time()
        for _ in range(30):
            if app.snapshot:
                return Response(app.snapshot, mimetype="image/jpeg", headers={"Cache-Control": "no-store"})
            time.sleep(0.1)
        return Response(status=503)

    @web.get("/api/zones")
    def get_zones():
        return jsonify(door_zone=app.cfg["door_zone"], privacy_mask=app.cfg["privacy_mask"])

    @web.post("/api/zones")
    def set_zones():
        for key in ("door_zone", "privacy_mask"):
            pts = request.json.get(key, [])
            app.cfg[key] = [[min(1, max(0, float(x))), min(1, max(0, float(y)))] for x, y in pts]
        config.save(app.cfg)
        if app.tracker:
            app.tracker.set_zones(app.cfg["door_zone"], app.cfg["privacy_mask"])
        return jsonify(ok=True)

    @web.get("/api/people")
    def people():
        return jsonify(people=app.faces.names() if app.faces else [], faces_ready=app.faces is not None)

    @web.post("/api/people")
    def add_person():
        name = clean_name(request.json.get("name"))
        if not name or not app.faces:
            return jsonify(ok=False, msg="Type a name first" if app.faces else "Face models are missing: run setup.sh"), 400
        app.start_enroll(name)
        return jsonify(ok=True)

    @web.get("/api/enroll")
    def enroll_status():
        e = app.enroll or getattr(app, "last_enroll", None)
        if not e:
            return jsonify(active=False)
        app.snapshot_wanted = time.time()
        return jsonify(active=app.enroll is not None, name=e["name"], got=len(e["embs"]),
                       target=e["target"], msg=e["msg"])

    @web.delete("/api/people/<name>")
    def delete_person(name):
        if app.faces:
            app.faces.delete_person(name)
        if request.args.get("visits") == "1":
            app.db.delete_person(clean_name(name))
            app.occ.refresh_today()
        return jsonify(ok=True)

    return web
