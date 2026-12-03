#!/usr/bin/env python3

import json
import os
import signal
import subprocess
import sys
from pathlib import Path

name = sys.argv[1]
cmd = sys.argv[2:]

runtime = Path(os.environ.get("XDG_RUNTIME_DIR", "/tmp"))
PREFIX = "panel-"
statefile = runtime / f"{PREFIX}{name}.json"


def live_pid(path):
    try:
        state = json.loads(path.read_text())
        pid, argv = int(state["pid"]), list(state["argv"])
    except (OSError, ValueError, KeyError, TypeError):
        return None
    try:
        raw = Path(f"/proc/{pid}/cmdline").read_bytes()
    except OSError:
        return None  # no such process
    running = [a.decode(errors="replace") for a in raw.split(b"\0") if a]
    if not running or running[1:] != argv[1:]:
        return None
    if running[0] != argv[0] and os.path.basename(running[0]) != os.path.basename(argv[0]):
        return None
    return pid


def close(path):
    pid = live_pid(path)
    if pid is not None:
        os.kill(pid, signal.SIGTERM)
    path.unlink(missing_ok=True)
    return pid is not None


if close(statefile):
    sys.exit(0)

# otherwise this is an open, make room by closing any other panel first
for other in runtime.glob(f"{PREFIX}*.json"):
    if other != statefile:
        close(other)

proc = subprocess.Popen(
    cmd,
    start_new_session=True,
    stdin=subprocess.DEVNULL,
    stdout=subprocess.DEVNULL,
    stderr=subprocess.DEVNULL,
)
statefile.write_text(json.dumps({"pid": proc.pid, "argv": cmd}))

# dismiss-on-click-away
appid = next((a.split("=", 1)[1] for a in cmd if a.startswith("--app-id=")), None)
if appid:
    subprocess.Popen(
        [str(Path(__file__).with_name("panel-autoclose.py")), appid, str(statefile)],
        start_new_session=True,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
