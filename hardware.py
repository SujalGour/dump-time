"""LEDs and the 4-digit display. Runs without them (for testing) if GPIO isn't available."""
import logging
import time

log = logging.getLogger("hardware")


class Hardware:
    def __init__(self, pins, brightness=4):
        self.last = None
        try:
            from gpiozero import LED
            from tm1637 import TM1637
            self.red = LED(pins["red"])
            self.green = LED(pins["green"])
            self.disp = TM1637(pins["clk"], pins["dio"], brightness)
            self.ok = True
        except Exception as e:  # not on a Pi, or pins busy
            log.warning("No LEDs/display (%s). Carrying on without them.", e)
            self.ok = False

    def _apply(self, key, red, green, text, colon=False):
        if key == self.last:
            return
        self.last = key
        if not self.ok:
            return
        try:
            self.red.value, self.green.value = red, green
            if text is None:
                self.disp.clear()
            else:
                self.disp.show(text, colon)
        except Exception as e:
            log.warning("Display error: %s", e)

    def update(self, st):
        if st["paused"]:
            self._apply("off", 0, 0, "OFF")
        elif st["occupied"]:
            secs = int(time.time() - st["since"])
            m, s = divmod(secs, 60)
            if m > 99:
                m, s = 99, 59
            self._apply(("busy", m, s), 1, 0, f"{m:02d}{s:02d}", True)
        else:
            self._apply(("free", st["today"]), 0, 1, str(st["today"])[-4:])

    def close(self):
        if self.ok:
            self.red.off(); self.green.off(); self.disp.clear()
