# checks/sync-desk-test.py: Sync Desk (sync-desk/sync-desk) with a stand-in
# for the Dropbox sync program: every control is worked with real keys, and
# the stand-in writes down what it was told.
#
#     dbus-run-session -- python3 checks/sync-desk-test.py XVFB METACITY XDOTOOL PROGRAM FOLDER SCRIPT
#
# Hidden display, its own HOME and XDG_RUNTIME_DIR, no network, no
# accessibility bus. flake.nix runs it (checks.sync-desk).

import importlib.machinery
import importlib.util
import json
import os
import socket
import subprocess
import sys
import threading
import time

XVFB, WM, XDOTOOL, PROGRAM, WORK = sys.argv[1:6]
SCRIPT = sys.argv[6]
HOME, RUN = os.path.join(WORK, "home"), os.path.join(WORK, "run")
DATA, FILES = os.path.join(HOME, ".dropbox"), os.path.join(HOME, "Dropbox")
for folder in (DATA, RUN, os.path.join(FILES, "Music")):
    os.makedirs(folder, exist_ok=True)
os.chmod(RUN, 0o700)
open(os.path.join(FILES, "letter.txt"), "w").close()
STARTED, OPENED = os.path.join(WORK, "started"), os.path.join(WORK, "opened")


def script(name, text):
    path = os.path.join(WORK, name)
    with open(path, "w") as f:
        f.write("#!/bin/sh\n" + text)
    os.chmod(path, 0o755)
    return path


sync = script("syncer", f"echo started >> {STARTED}\n")
browser = script("browser", f'echo "$1" >> {OPENED}\n')
apps = os.path.join(HOME, ".local/share/applications")
os.makedirs(apps)
os.makedirs(os.path.join(HOME, ".config"))
with open(os.path.join(apps, "standin.desktop"), "w") as f:
    f.write(f"[Desktop Entry]\nType=Application\nName=Standin\nExec={browser} %u\n")
with open(os.path.join(HOME, ".config/mimeapps.list"), "w") as f:
    f.write("[Default Applications]\nx-scheme-handler/https=standin.desktop\n")

now = ["Up to date"]
told, signed_in, skipped = [], [False], [os.path.join(FILES, "Old Things")]


def answer(name, values):
    if name == "get_dropbox_status":
        return ["status\t" + (now[0] if signed_in[0] else "Starting...")]
    if name == "needs_link":
        return [] if signed_in[0] else ["link_url\thttps://example.invalid/link"]
    if name == "get_ignore_set":
        return ["\t".join(["ignore_set", *skipped])]
    if name == "get_bandwidth_limits":
        return ["download_mode\tmanual", "download_limit\t300", "upload_mode\tauto", "upload_limit\t10"]
    if name in ("get_quota", "get_recently_changed"):
        return None
    told.append((name, values))
    return []


def serve(server):
    while True:
        try:
            c, _ = server.accept()
        except OSError:
            return
        with c, c.makefile("rw") as f:
            lines = []
            for line in f:
                if line == "done\n":
                    break
                lines.append(line.rstrip("\n").split("\t"))
            if not lines:
                continue
            reply = answer(lines[0][0], {x[0]: x[1:] for x in lines[1:]})
            f.write("\n".join(["notok", "No command exists by that name", "done", ""]
                              if reply is None else ["ok", *reply, "done", ""]))
            f.flush()


r, w = os.pipe()
xvfb = subprocess.Popen([XVFB, "-displayfd", str(w), "-screen", "0", "1024x768x24", "-nolisten", "tcp"],
                        pass_fds=(w,), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
os.close(w)
os.environ.update({"DISPLAY": ":" + os.read(r, 16).decode().strip(), "HOME": HOME,
                   "XDG_CONFIG_HOME": HOME + "/.config", "XDG_DATA_HOME": HOME + "/.local/share",
                   "XDG_RUNTIME_DIR": RUN, "XDG_STATE_HOME": HOME + "/.local/state", "NO_AT_BRIDGE": "1", "GTK_A11Y": "none",
                   "GDK_BACKEND": "x11", "GIO_USE_VFS": "local", "GSETTINGS_BACKEND": "memory",
                   "SYNC_DESK_DROPBOX": sync})
os.environ.pop("WAYLAND_DISPLAY", None)
failed = []


def check(what, test, seconds=30):
    end = time.time() + seconds
    while not test() and time.time() < end:
        time.sleep(0.1)
    good = test()
    print(("ok    " if good else "FAIL  ") + what, flush=True)
    if not good:
        failed.append(what)


def keys(*names):
    for name in names:
        subprocess.run([XDOTOOL, "key", "--clearmodifiers", name], check=True)
        time.sleep(0.25)


def shown(title):
    return subprocess.run([XDOTOOL, "search", "--onlyvisible", "--name", title],
                          capture_output=True).returncode == 0


def has(path, text):
    return os.path.exists(path) and text in open(path).read()


loader = importlib.machinery.SourceFileLoader("sync_desk", SCRIPT)
desk = importlib.util.module_from_spec(importlib.util.spec_from_loader("sync_desk", loader))
loader.exec_module(desk)
kept = os.path.join(WORK, "progress.json")


def says(progress, *texts):
    return [x for x in map(progress.feed, texts) if x]


def syncing(n):
    return f"Syncing {n:,} files \u2022 2 hrs Downloading {n:,} files (3,681 KB/sec, 2 hrs)"


TENS = [f"{n}%" for n in range(10, 100, 10)]
END = "100%. Syncing files is finished."
p = desk.Progress(kept)
whole = says(p, *(syncing(n) for n in range(6592, 0, -7)), "Up to date", "Up to date", "Up to date")
check("6,592 files: each ten percent once, then the end", lambda: whole == TENS + [END])
p = desk.Progress(kept)
heard = [
    ("one status saying it is done is not the end yet", ["50%"],
     says(p, syncing(100), syncing(50), "Up to date", syncing(49)))]
p = desk.Progress(kept)
heard += [
    ("closed halfway: it goes on from there, and more files never repeat a step", [],
     says(p, syncing(48), syncing(300), syncing(200))),
    ("a jump says only the newest step", ["90%"], says(p, syncing(20))),
    ("then the end", [END], says(p, "Up to date", "Up to date"))]
heard += [("one file has only an end", [END], says(
    desk.Progress(kept), 'Syncing "a.txt" \u2022 1 sec', "Up to date", "Up to date"))]
heard += [("a file saved again and again is said once", [END], says(
    desk.Progress(kept), *("Syncing 1 file", "Up to date", "Up to date") * 5))]
heard += [("stopping or starting is not the end", [], says(
    desk.Progress(kept), syncing(9), "Starting...", "Starting...", "Dropbox is not running."))]
for what, expected, got in heard:
    if got != expected:
        print("said", got, "not", expected)
    check(what, lambda: got == expected, 0)
os.path.exists(kept) and os.remove(kept)

wm = subprocess.Popen([WM], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
window = None
server = socket.socket(socket.AF_UNIX)
try:
    window = subprocess.Popen([PROGRAM])
    check("the window opens", lambda: shown("^Sync Desk$"), 180)    # a busy computer is slow
    time.sleep(1.5)
    keys("alt+s")
    check("Alt+S starts the sync program", lambda: has(STARTED, "started"))
    server.bind(os.path.join(DATA, "command_socket"))
    server.listen(8)
    threading.Thread(target=serve, args=(server,), daemon=True).start()
    time.sleep(5)
    keys("alt+i")
    check("Alt+I opens the sign-in page in the person's own browser",
          lambda: has(OPENED, "https://example.invalid/link"))
    signed_in[0] = True
    with open(os.path.join(DATA, "info.json"), "w") as f:
        json.dump({"personal": {"path": FILES}}, f)
    time.sleep(5)
    keys("ctrl+Page_Down", "ctrl+Page_Down")
    time.sleep(0.5)
    keys("alt+b")
    check("Alt+B brings a skipped folder back",
          lambda: ("ignore_set_remove", {"paths": skipped}) in told)
    time.sleep(0.5)
    keys("Return", "ctrl+Page_Down")
    keys("alt+a")
    check("the limits show what was set, and applying keeps them",
          lambda: ("set_bandwidth_limits", {"download_mode": ["manual"], "download_limit": ["300"],
                                            "upload_mode": ["auto"]}) in told)
    time.sleep(0.5)
    keys("Return", "alt+n")
    check("Alt+N turns local sync on", lambda: ("set_lan_sync", {"lansync": ["enabled"]}) in told)
    time.sleep(0.5)
    keys("Return", "alt+l")
    entry = os.path.join(HOME, ".config/autostart/dropbox.desktop")
    check("Alt+L starts syncing at login", lambda: has(entry, "sync-desk --start"))
    keys("alt+l")
    check("Alt+L again turns that off", lambda: not os.path.exists(entry))
    keys("ctrl+Page_Up", "ctrl+Page_Up", "ctrl+Page_Up", "alt+s")
    check("Alt+S stops syncing", lambda: ("tray_action_hard_exit", {}) in told)
    now[0] = syncing(50)
    time.sleep(9)
    keys("Escape")
    check("Escape while files sync hides the window", lambda: not shown("^Sync Desk$"))
    time.sleep(5)
    check("and Sync Desk goes on, to say how far it is", lambda: window.poll() is None)
    subprocess.run([PROGRAM], timeout=60)
    check("opening it again shows the window", lambda: shown("^Sync Desk$"))
    time.sleep(1)
    keys("Escape")
    now[0] = "Up to date"
    check("when the files are done it ends by itself", lambda: window.poll() == 0, 60)
    window = subprocess.Popen([PROGRAM])
    check("it opens again", lambda: shown("^Sync Desk$"), 180)
    time.sleep(6)
    keys("Escape")
    check("with nothing to sync, Escape closes it", lambda: window.poll() == 0)
finally:
    server.close()
    for p in (window, wm, xvfb):
        if p and p.poll() is None:
            p.terminate()
            p.wait()
if failed:
    print("told:", told)
    sys.exit(f"{len(failed)} failed: " + "; ".join(failed))
print("Sync Desk works.")
