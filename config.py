"""Settings. Edit config.json (created on first run) to change them."""
import json
import os

BASE = os.path.dirname(os.path.abspath(__file__))
PATH = os.path.join(BASE, "config.json")

DEFAULTS = {
    "camera": {"width": 640, "height": 480, "fps": 10, "rotate": 0},
    # Polygons in 0..1 coordinates, drawn on the Setup page
    "door_zone": [],
    "privacy_mask": [],
    "min_visit_seconds": 20,
    "max_visit_minutes": 90,
    "face_match_threshold": 0.36,
    "min_blob_area": 0.01,
    "pins": {"red": 17, "green": 27, "clk": 23, "dio": 24},
    "brightness": 4,
    "web_port": 5000,
}


def load():
    cfg = json.loads(json.dumps(DEFAULTS))
    if os.path.exists(PATH):
        with open(PATH) as f:
            saved = json.load(f)
        for k, v in saved.items():
            if isinstance(v, dict) and isinstance(cfg.get(k), dict):
                cfg[k].update(v)
            else:
                cfg[k] = v
    else:
        save(cfg)
    return cfg


def save(cfg):
    tmp = PATH + ".tmp"
    with open(tmp, "w") as f:
        json.dump(cfg, f, indent=2)
    os.replace(tmp, PATH)
