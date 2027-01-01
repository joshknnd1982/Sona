#!/usr/bin/env python3
"""checks/manager-alt-test.py: Alt, pressed and let go by itself, opens Sona
Manager's menus (alt_opens_menus in sona-tools/sona), typed with the
keyboard on a hidden display. Alt with another key must not: not with the
harmless key Linda presses after a command of its own that has Alt in it
(F24), and not with Control or Shift.

    dbus-run-session -- PYTHON checks/manager-alt-test.py SONA XVFB XDOTOOL XPROP WORK

It is the manager-alt check (flake.nix), which runs it in Nix's sandbox:
    nix build -L .#checks.x86_64-linux.manager-alt
"""

import os
import shutil
import signal
import subprocess
import sys
import time

SONA, XVFB, XDOTOOL, XPROP, WORK = sys.argv[1:6]
BIN, HOME, RUN = (os.path.join(WORK, n) for n in ("bin", "home", "run"))
for folder in (BIN, HOME, RUN):
    os.makedirs(folder, exist_ok=True)
os.chmod(RUN, 0o700)
# Nothing here may speak or change anything: the sandbox has none of these,
# and these stand in for them anywhere else.
for name in ("spd-say", "linda", "sona-reader", "sudo", "pkexec", "pactl", "systemctl", "nix"):
    with open(os.path.join(BIN, name), "w") as f:
        f.write(f"#!{sys.executable}\nraise SystemExit(1)\n")
    os.chmod(os.path.join(BIN, name), 0o755)
if os.path.exists("/run/current-system") and not os.environ.get("NIX_BUILD_TOP"):
    # Sona Manager puts the real programs first on its own PATH (AGENTS.md).
    sys.exit("Run this as the manager-alt check, in Nix's sandbox, not on a Sona computer.")
PATH = BIN + ":" + os.path.dirname(sys.executable)
if shutil.which("spd-say", path=PATH) != os.path.join(BIN, "spd-say"):
    sys.exit("spd-say is not the stand-in, so the test does not start.")

failures = []
started = []


def check(ok, what, detail=""):
    print(("ok   " if ok else "FAIL ") + what + (f" ({detail})" if detail != "" and not ok else ""), flush=True)
    if not ok:
        failures.append(what)


def stop(p):
    if p.poll() is None:
        p.send_signal(signal.SIGTERM)
        try:
            p.wait(5)
        except subprocess.TimeoutExpired:
            p.kill()
            p.wait()


try:
    read_fd, write_fd = os.pipe()
    started.append(subprocess.Popen(
        [XVFB, "-displayfd", str(write_fd), "-screen", "0", "1280x900x24", "-nolisten", "tcp"],
        pass_fds=(write_fd,), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
    os.close(write_fd)
    number = os.read(read_fd, 32).decode().strip()
    os.close(read_fd)
    assert number.isdigit() and (number != "0" or os.environ.get("NIX_BUILD_TOP")), number
    X = {"DISPLAY": f":{number}"}

    def xdo(*args):
        out = subprocess.run([XDOTOOL, *args], env=X, capture_output=True, text=True).stdout.split()
        time.sleep(0.3)
        return out

    def menus():
        """How many menus are open on the display."""
        kinds = [subprocess.run([XPROP, "-id", w, "_NET_WM_WINDOW_TYPE"], env=X,
                                capture_output=True, text=True).stdout
                 for w in xdo("search", "--onlyvisible", "--name", "")]
        return sum("MENU" in k for k in kinds)

    env = {**X, "PATH": PATH, "HOME": HOME, "XDG_RUNTIME_DIR": RUN,
           "XDG_CONFIG_HOME": os.path.join(HOME, ".config"),
           "XDG_DATA_DIRS": os.environ.get("XDG_DATA_DIRS", ""),
           "DBUS_SESSION_BUS_ADDRESS": os.environ["DBUS_SESSION_BUS_ADDRESS"],
           "GI_TYPELIB_PATH": os.environ.get("GI_TYPELIB_PATH", ""), "PYTHONDONTWRITEBYTECODE": "1",
           "NO_AT_BRIDGE": "1", "GDK_BACKEND": "x11", "GSETTINGS_BACKEND": "memory", "LANG": "C.UTF-8"}
    log = open(os.path.join(WORK, "log"), "w")
    started.append(subprocess.Popen([sys.executable, os.path.join(SONA, "sona-tools", "sona")], env=env,
                                    stdin=subprocess.DEVNULL, stdout=log, stderr=log))
    wid, end = [], time.monotonic() + 40
    while not wid and time.monotonic() < end:
        wid = xdo("search", "--onlyvisible", "--name", "^Sona Manager")
    check(wid, "Sona Manager's window opens")
    if wid:
        time.sleep(3)

        def case(what, want, *steps):
            for _ in range(3):
                xdo("key", "Escape")
            xdo("windowfocus", "--sync", wid[-1])
            before = menus()
            for step in steps:
                xdo(*step)
            time.sleep(0.4)
            now = menus()
            check(before == 0 and now == want, what, f"{before} menus open before, {now} after")

        case("Alt by itself opens a menu", 1, ("key", "Alt_L"))
        case("and again, after Escape", 1, ("key", "Alt_L"))
        case("Alt+B opens one", 1, ("key", "alt+b"))
        case("F10 opens one, as before", 1, ("key", "F10"))
        for other in ("F24", "Control_L", "Shift_L"):
            case(f"Alt with {other} opens none", 0, ("keydown", "Alt_L"), ("key", other), ("keyup", "Alt_L"))
        check(started[-1].poll() is None, "Sona Manager is still running")
finally:
    for p in reversed(started):
        stop(p)

if failures:
    with open(os.path.join(WORK, "log")) as f:
        print("\nSona Manager's own messages:\n" + f.read()[-3000:])
print(f"\n{len(failures)} failed" if failures else "\nall passed")
sys.exit(1 if failures else 0)
