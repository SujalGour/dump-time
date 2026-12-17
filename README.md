# dump-time: bathroom door tracker

A Raspberry Pi camera watches the bathroom door from the hallway. It logs who goes in and for how
long, shows a live timer on a 4-digit display (red LED = occupied, green = free, today's visit count
when free), and serves a dashboard with stats to any phone on the same Wi-Fi.

## Install (on the Pi)
    git clone https://github.com/SujalGour/dump-time.git ~/dump-time
    cd ~/dump-time && bash setup.sh

Update later with `cd ~/dump-time && git pull && sudo systemctl restart bathroom-tracker`.

Then open `http://raspberrypi.local:5000` (use your Pi's hostname).

## First-time setup (on the Setup page)
1. **Draw the door zone** around the doorway, a little bigger than the door, and save.
2. **Draw the privacy mask** over anything inside the bathroom the camera can see when the door is
   open. It is blacked out before any analysis.
3. **Add faces**: each person types their name, taps Start, and stands 1–2 m from the camera.

## Everyday commands
| What | Command |
|---|---|
| Watch the live log | `journalctl -u bathroom-tracker -f` |
| Restart | `sudo systemctl restart bathroom-tracker` |
| Stop | `sudo systemctl stop bathroom-tracker` |
| Start | `sudo systemctl start bathroom-tracker` |
| Display test (stop the tracker first) | `python3 display_test.py` |

## Settings (`config.json`, then restart)
| Setting | Default | Meaning |
|---|---|---|
| `min_visit_seconds` | 20 | Shorter visits aren't counted |
| `max_visit_minutes` | 90 | Visits with no exit seen close after this and wait for review |
| `face_match_threshold` | 0.36 | Higher = stricter face matching |
| `min_blob_area` | 0.01 | Smallest moving thing (share of the picture) treated as a person |
| `camera.rotate` | 0 | 0, 90, 180 or 270 if the camera is mounted sideways or upside down |
| `brightness` | 4 | Display brightness, 0–7 |

## How it decides
- **Entered**: a person who came from outside the door zone disappears inside it.
- **Came out**: a person who first appears inside the door zone walks out of it.
- The name comes from faces seen while walking up or coming out; otherwise "Unknown" (fix it on the
  dashboard).

## Privacy
- Never point the camera into the bathroom. Use the privacy mask for anything visible through the door.
- No video or photos are saved. The camera picture exists only while the Setup page is open.
- Only face fingerprints (numbers) and visit times are stored, in `faces/` and `data/` on the Pi.
- Anyone can be removed, with their visits, from the Setup page. "Pause camera" turns it off.
