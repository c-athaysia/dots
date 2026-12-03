#!/usr/bin/env python3
"""app tags for the bar: one 2-letter tag per app, pinned apps first.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import time

N_SLOTS = 12  # must match the tag particles in ~/.config/yambar/config.yml
HOME = os.path.expanduser("~")

# The pinned apps
PINNED = ["librewolf", "thunar", "steam", "vesktop", "foot"]

TAGS = {
    "librewolf": "lw", "firefox": "ff", "steam": "st", "discord": "dc",
    "vesktop": "dc", "thunar": "fm", "org.gnome.Nautilus": "fm",
    "pcmanfm": "fm", "kitty": "tm", "foot": "tm", "Alacritty": "tm",
    "org.wezfurlong.wezterm": "tm", "mpv": "mv", "imv": "iv",
    "org.pwmt.zathura": "pd", "gimp": "gp", "code": "vs", "codium": "vs",
    "obsidian": "ob", "spotify": "sp", "pavucontrol": "vo",
}

# how to start an app
LAUNCH = {
    "librewolf": ["librewolf-bin"],
    "thunar": [os.path.join(HOME, ".local/bin/thunar-term")],
}
# how to start ANOTHER instance
NEW = {
    "librewolf": ["librewolf-bin", "--new-window"],
}


def tag(appid):
    if appid in TAGS:
        return TAGS[appid]
    # last dotted part, first two letters: org.foo.Bar -> ba
    return re.sub(r"[^a-z0-9]", "", appid.rsplit(".", 1)[-1].lower())[:2] or "??"


def apps(clients):
    """[(appid, windows)]: pinned apps first, then the rest in open order"""
    by_app = {a: [] for a in PINNED}
    for c in sorted(clients, key=lambda c: c["id"]):
        a = c.get("appid") or ""
        if a and not a.startswith("panel-"):
            by_app.setdefault(a, []).append(c)
    return list(by_app.items())  # dicts keep insertion order


def get_clients():
    r = subprocess.run(["mmsg", "get", "all-clients"],
                       capture_output=True, text=True, timeout=2)
    return json.loads(r.stdout).get("clients", [])


def state(ws):
    if not ws:
        return "closed"
    return "active" if any(w.get("is_focused") for w in ws) else "open"


def write(clients):
    print(block(clients), flush=True)


def block(clients):
    rows = apps(clients)[:N_SLOTS]
    out = []
    for i in range(N_SLOTS):
        text, st = (tag(rows[i][0]), state(rows[i][1])) if i < len(rows) else ("", "empty")
        out += [f"t{i}|string|{text}", f"s{i}|string|{st}"]
    return "\n".join(out) + "\n"


def watch():
    # mmsg watch only notifs on change
    write(get_clients())
    last = None
    proc = subprocess.Popen(["mmsg", "watch", "all-clients"],
                            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                            text=True, bufsize=1)
    for line in proc.stdout:
        try:
            clients = json.loads(line).get("clients", [])
        except json.JSONDecodeError:
            continue
        # only redraw when something actually changes
        key = [(c["id"], c.get("appid"), c.get("title"), c.get("is_focused"))
               for c in clients]
        if key != last:
            last = key
            write(clients)


def launch(cmd):
    if shutil.which(cmd[0]):
        # stderr to a log so a crash or a lost Wayland connection is on record
        log = open(os.path.join(os.environ.get("XDG_RUNTIME_DIR", "/tmp"),
                                "apps.log"), "ab")
        log.write(f"== {time.strftime('%H:%M:%S')} {' '.join(cmd)}\n".encode())
        log.flush()
        subprocess.Popen(cmd, cwd=HOME, start_new_session=True,
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=log)


def next_window(ws):
    ids = [w["id"] for w in ws]
    cur = next((w["id"] for w in ws if w.get("is_focused")), None)
    return ids[0] if cur is None else ids[(ids.index(cur) + 1) % len(ids)]


def act(action, index):
    rows = apps(get_clients())
    if index >= len(rows):
        return
    appid, ws = rows[index]
    start = LAUNCH.get(appid, [appid])
    if action == "new" or (action == "focus" and not ws):
        launch(NEW.get(appid, start) if ws else start)
    elif action == "focus":
        subprocess.run(["mmsg", "dispatch", "focusid", f"client,{next_window(ws)}"])
    elif action == "close" and ws:
        w = next((w for w in ws if w.get("is_focused")), ws[-1])
        subprocess.run(["mmsg", "dispatch", "focusid", f"client,{w['id']}"])
        subprocess.run(["mmsg", "dispatch", "killclient"])


if __name__ == "__main__":
    if sys.argv[1] == "watch":
        watch()
    elif sys.argv[1] == "test":
        assert tag("librewolf") == "lw" and tag("org.kde.dolphin") == "do"
        assert tag("") == "??"
        rows = apps([{"id": 7, "appid": "foot"}, {"id": 2, "appid": "mpv"},
                     {"id": 5, "appid": "foot", "is_focused": True},
                     {"id": 3, "appid": "panel-wifi"}, {"id": 4, "appid": ""}])
        assert [a for a, _ in rows] == PINNED + ["mpv"]
        foot = dict(rows)["foot"]
        assert [w["id"] for w in foot] == [5, 7]
        assert next_window(foot) == 7
        assert next_window([{"id": 1}, {"id": 2}]) == 1
        b = block([{"id": 5, "appid": "foot", "is_focused": True}]).splitlines()
        assert b[0] == "t0|string|lw" and b[1] == "s0|string|closed"
        assert "s4|string|active" in b and b[-1] == "s11|string|empty"
        assert len(b) == 2 * N_SLOTS
        print("ok")
    else:
        act(sys.argv[1], int(sys.argv[2]))
