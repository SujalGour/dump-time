"""Test the 4-digit display: run with  python3 display_test.py"""
import time
from tm1637 import TM1637

d = TM1637()
try:
    print("1. All segments on (88:88)")
    d.show("8888", colon=True); time.sleep(2)

    print("2. Brightness 0 to 7")
    for b in range(8):
        d.set_brightness(b); d.show_number(b); time.sleep(0.5)
    d.set_brightness(4)

    print("3. Words")
    for word in ["HI", "FrEE", "BUSY", "OFF"]:
        d.show(word); time.sleep(1.5)

    print("4. Timer 00:00 to 00:10")
    for s in range(11):
        d.show_time(0, s); time.sleep(1)

    print("5. Clock for 10 seconds")
    for i in range(10):
        t = time.localtime()
        d.show_time(t.tm_hour, t.tm_min, colon=(i % 2 == 0)); time.sleep(1)
    print("Done!")
finally:
    d.clear(); d.close()
