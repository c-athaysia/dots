#!/usr/bin/env python3

import curses
import os
import subprocess
import sys
import threading
import time

NITS_MAX = 1000          # the panel's peak brightness (it's not actually this bright this is just so it looks cool)
B_STEP = 5
NITS_SH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "nits.sh")

DDC = ["flock", os.path.join(os.environ.get("XDG_RUNTIME_DIR", "/tmp"), "ddc.lock"),
       "ddcutil", "--noverify", "--sleep-multiplier", ".3"]


def ddc_get():
    out = subprocess.run(DDC + ["--terse", "getvcp", "10"],
                         capture_output=True, text=True).stdout.split("\n")
    v = {}
    for line in out:
        f = line.split()
        # "VCP 10 C <cur> <max>" or "VCP 14 CNC <mh> <ml> <sh> <sl>" (sl = current)
        if len(f) >= 5 and f[0] == "VCP" and f[2] in ("C", "CNC"):
            val = f[3] if f[2] == "C" else f[6]
            v[f[1].upper()] = int(val[1:], 16) if val.startswith("x") else int(val)
    return v


class Writer(threading.Thread):
    """sends newest brightness"""

    def __init__(self, bright):
        super().__init__(daemon=True)
        self.cv = threading.Condition()
        self.want = self.done = bright

    def set(self, bright):
        with self.cv:
            self.want = bright
            self.cv.notify()

    def run(self):
        while True:
            with self.cv:
                while self.want == self.done:
                    self.cv.wait()
                want = self.want
            subprocess.run(DDC + ["setvcp", "10", str(want)], capture_output=True)
            self.done = want
            subprocess.run([NITS_SH, "refresh"])


def main(scr):
    v = ddc_get()
    if "10" not in v:
        scr.addstr(scr.getmaxyx()[0] // 2, 1, "no DDC/CI answer - q closes")
        while scr.getch() not in (ord("q"), 27):
            pass
        return
    bright = v["10"]
    w = Writer(bright)
    w.start()

    curses.curs_set(0)
    curses.use_default_colors()
    curses.init_pair(1, 5, -1)   # key
    curses.init_pair(2, 7, -1)   # fill
    curses.init_pair(3, 8, -1)   # track
    curses.mousemask(curses.ALL_MOUSE_EVENTS | curses.REPORT_MOUSE_POSITION)
    print("\033[?1002h", end="", flush=True)  # report motion while a button is held
    scr.keypad(True)
    LX = 10  # bar starts here

    while True:
        h, width = scr.getmaxyx()
        bw = max(8, width - LX - 2)
        scr.erase()
        y = h // 2  # center
        scr.addstr(y, 1, "nit", curses.color_pair(1))
        scr.addstr(y, 5, str(bright * NITS_MAX // 100).rjust(4), curses.color_pair(2))
        fill = round(bright / 100 * bw)
        scr.addstr(y, LX, "━" * fill, curses.color_pair(2))
        scr.addstr(y, LX + fill, "─" * (bw - fill), curses.color_pair(3))
        scr.refresh()

        c = scr.getch()
        step = 0
        if c in (ord("q"), 27):
            return
        elif c in (curses.KEY_LEFT, ord("h")):
            step = -1
        elif c in (curses.KEY_RIGHT, ord("l")):
            step = 1
        elif c == curses.KEY_MOUSE:
            try:
                _, mx, my, _, bs = curses.getmouse()
            except curses.error:
                continue
            if my != h // 2:
                continue
            if bs & curses.BUTTON4_PRESSED:
                step = 1
            elif bs & getattr(curses, "BUTTON5_PRESSED", 0x200000):
                step = -1
            elif mx >= LX:
                frac = min(1.0, (mx - LX) / max(1, bw - 1))
                bright = round(frac * 100)
        bright = min(100, max(0, bright + step * B_STEP))
        w.set(bright)


def test():
    global subprocess
    real = subprocess

    class Fake:
        DEVNULL = None

        @staticmethod
        def run(*a, **k):
            return type("R", (), {"stdout": "VCP 10 C 80 100\nVCP 14 CNC x00 x0b x00 x05\n",
                                  "returncode": 0})()
    subprocess = Fake
    assert ddc_get() == {"10": 80, "14": 5}       # NC form: last field is current
    subprocess = real
    print("ok")


if __name__ == "__main__":
    if sys.argv[1:] == ["test"]:
        test()
    else:
        try:
            curses.wrapper(main)
        finally:
            print("\033[?1002l", end="", flush=True)
