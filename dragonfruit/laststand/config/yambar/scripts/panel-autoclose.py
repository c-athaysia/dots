#!/usr/bin/env python3

import json
import os
import re
import select
import signal
import struct
import subprocess
import sys
from pathlib import Path

if sys.argv[1] == "--rect":
    appid = None
    rect = tuple(int(v) for v in sys.argv[2].split(","))
    statefile = Path(sys.argv[3])
else:
    appid = sys.argv[1]
    rect = None
    statefile = Path(sys.argv[2])

# clicks this close to a passed-in rect count as inside
RECT_SLACK = 20


EVENT_FORMAT = "qqHHi"
EVENT_SIZE = struct.calcsize(EVENT_FORMAT)
EV_KEY = 0x01
BUTTONS = {0x110, 0x111, 0x112}  # BTN_LEFT / BTN_RIGHT / BTN_MIDDLE

# a click this far below the panel is on the bar itself
GAPPOV = 10


def mmsg(*args):
    try:
        r = subprocess.run(["mmsg", *args], capture_output=True, text=True, timeout=2)
        return json.loads(r.stdout)
    except Exception:
        return None


def panel_pid():
    """The PID panel.py recorded, or None once the statefile is gone."""
    try:
        return int(json.loads(statefile.read_text())["pid"])
    except (OSError, ValueError, KeyError, TypeError):
        return None


def panel_geometry():
    if rect is not None:
        x, y, w, h = rect
        return {"x": x - RECT_SLACK, "y": y - RECT_SLACK,
                "width": w + 2 * RECT_SLACK, "height": h + 2 * RECT_SLACK,
                "on_bar": False}
    data = mmsg("get", "all-clients") or {}
    for c in data.get("clients", []):
        if c.get("appid") == appid:
            return dict(c, on_bar=True)
    return None


def click_dismisses(x, y, geom):
    """True if a click at (x, y) should close the panel"""
    inside = (geom["x"] <= x < geom["x"] + geom["width"]
              and geom["y"] <= y < geom["y"] + geom["height"])
    if inside:
        return False
    # clicks on the bar are the widgets' own business
    if geom.get("on_bar") and y >= geom["y"] + geom["height"] + GAPPOV:
        return False
    return True


def close_panel():
    pid = panel_pid()
    if pid is not None:
        try:
            os.kill(pid, signal.SIGTERM)
        except OSError:
            pass
    statefile.unlink(missing_ok=True)


def pointer_event_nodes():
    """every pointer device
    """
    nodes = []
    try:
        blocks = Path("/proc/bus/input/devices").read_text().split("\n\n")
    except OSError:
        return nodes
    for block in blocks:
        handlers = re.search(r"^H: Handlers=(.*)$", block, re.M)
        if not handlers or "mouse" not in handlers.group(1):
            continue
        node = re.search(r"\bevent\d+\b", handlers.group(1))
        if node:
            nodes.append(f"/dev/input/{node.group(0)}")
    return nodes


devices = {}  # path -> open file


def sync_devices():
    """open any new pointer device, drop any that disappeared
    """
    current = set(pointer_event_nodes())
    for path in current - set(devices):
        try:
            devices[path] = open(path, "rb", buffering=0)
        except OSError:
            pass  # not readable; the others may still work
    for path in set(devices) - current:
        devices.pop(path).close()


sync_devices()

try:
    while True:
        if panel_pid() is None:
            break  # closed another way (widget toggled, replaced, quit)

        ready, _, _ = select.select(list(devices.values()), [], [], 2.0)
        if not ready:
            sync_devices()
            continue

        clicked = False
        for dev in ready:
            try:
                data = dev.read(EVENT_SIZE)
            except OSError:
                # the device went away
                for path, handle in list(devices.items()):
                    if handle is dev:
                        devices.pop(path).close()
                continue
            if not data or len(data) < EVENT_SIZE:
                continue
            _, _, etype, code, value = struct.unpack(EVENT_FORMAT, data)
            if etype == EV_KEY and code in BUTTONS and value == 1:
                clicked = True

        if not clicked:
            continue

        pos = mmsg("get", "cursorpos")
        geom = panel_geometry()
        if pos is None or geom is None:
            continue
        if click_dismisses(pos["x"], pos["y"], geom):
            close_panel()
            break
finally:
    for dev in devices.values():
        dev.close()
