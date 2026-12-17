"""Small driver for the TM1637 4-digit display, using gpiozero."""
import time
from gpiozero import DigitalOutputDevice

DIGITS = [0x3F, 0x06, 0x5B, 0x4F, 0x66, 0x6D, 0x7D, 0x07, 0x7F, 0x6F]
LETTERS = {
    " ": 0x00, "-": 0x40, "_": 0x08,
    "A": 0x77, "B": 0x7C, "C": 0x39, "D": 0x5E, "E": 0x79, "F": 0x71,
    "G": 0x3D, "H": 0x76, "I": 0x06, "J": 0x1E, "L": 0x38, "N": 0x54,
    "O": 0x3F, "P": 0x73, "R": 0x50, "S": 0x6D, "T": 0x78, "U": 0x3E,
    "Y": 0x6E,
}
DELAY = 0.00005


class TM1637:
    def __init__(self, clk=23, dio=24, brightness=4):
        self.clk = DigitalOutputDevice(clk, initial_value=True)
        self.dio = DigitalOutputDevice(dio, initial_value=True)
        self.brightness = brightness
        self.colon = False
        self.segments = [0, 0, 0, 0]

    def _start(self):
        self.dio.on(); self.clk.on(); time.sleep(DELAY)
        self.dio.off(); time.sleep(DELAY)
        self.clk.off(); time.sleep(DELAY)

    def _stop(self):
        self.clk.off(); self.dio.off(); time.sleep(DELAY)
        self.clk.on(); time.sleep(DELAY)
        self.dio.on(); time.sleep(DELAY)

    def _write_byte(self, b):
        for i in range(8):
            self.clk.off()
            self.dio.value = (b >> i) & 1
            time.sleep(DELAY)
            self.clk.on(); time.sleep(DELAY)
        # Acknowledge clock: hold DIO low so the Pi never fights the chip
        self.clk.off(); self.dio.off(); time.sleep(DELAY)
        self.clk.on(); time.sleep(DELAY)
        self.clk.off(); time.sleep(DELAY)

    def _send(self):
        self._start(); self._write_byte(0x40); self._stop()
        self._start(); self._write_byte(0xC0)
        for i, seg in enumerate(self.segments):
            if i == 1 and self.colon:
                seg |= 0x80
            self._write_byte(seg)
        self._stop()
        self._start(); self._write_byte(0x88 | self.brightness); self._stop()

    def show(self, text, colon=False):
        """Show up to 4 characters, right-aligned. Example: show("FrEE")."""
        text = str(text).upper()[:4].rjust(4)
        self.segments = [DIGITS[int(c)] if c.isdigit() else LETTERS.get(c, 0) for c in text]
        self.colon = colon
        self._send()

    def show_number(self, n):
        self.show(str(int(n))[-4:])

    def show_time(self, left, right, colon=True):
        """Two 2-digit numbers with the colon, e.g. minutes:seconds or hours:minutes."""
        self.show(f"{int(left) % 100:02d}{int(right) % 100:02d}", colon)

    def set_brightness(self, level):
        """0 (dim) to 7 (bright)."""
        self.brightness = max(0, min(7, int(level)))
        self._send()

    def clear(self):
        self.segments = [0, 0, 0, 0]
        self.colon = False
        self._send()

    def close(self):
        self.clk.close(); self.dio.close()
