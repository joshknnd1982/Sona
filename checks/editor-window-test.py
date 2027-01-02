#!/usr/bin/env python3
"""checks/editor-window-test.py: Sona Text Editor (sona-tools/sona-editor),
tested with real keyboard input on a hidden display:
  - opens a file from the command line with StartupWMClass sona-editor;
  - every menu bar menu has unique mnemonics;
  - typing, Undo (Control+Z), Redo (Control+Y), Save (Control+S);
  - Find (Control+F), Find Next (F3), Find and Replace (Control+H);
  - Go to Line (Control+G) and Where Am I (Control+Shift+L);
  - unsaved-changes prompt on Control+Q and Discard closes cleanly.

    dbus-run-session -- PYTHON checks/editor-window-test.py SONA XVFB XDOTOOL WORK
"""

import importlib.machinery
import importlib.util
import json
import os
import re
import signal
import subprocess
import sys
import time

if sys.argv[1] == "--inside":
    SONA = sys.argv[2]
    sys.dont_write_bytecode = True
    loader = importlib.machinery.SourceFileLoader("sona_editor", os.path.join(SONA, "sona-tools", "sona-editor"))
    ed = importlib.util.module_from_spec(importlib.util.spec_from_loader("sona_editor", loader))
    loader.exec_module(ed)

    REPORT = os.environ["REPORT"]

    def note(kind, data):
        with open(REPORT, "a", encoding="utf-8") as f:
            f.write(f"{kind} {json.dumps(data)}\n")

    orig_announce = ed.EditorWindow.announce

    def patched_announce(self, text):
        note("said", text)
        orig_announce(self, text)

    ed.EditorWindow.announce = patched_announce

    orig_build = ed.EditorWindow._build_menus

    def patched_build(self):
        orig_build(self)
        menus = {}
        for top in self.menubar.get_children():
            sub = top.get_submenu()
            if sub:
                menus[top.get_label()] = [
                    it.get_label() for it in sub.get_children()
                    if hasattr(it, "get_label") and it.get_label()
                ]
        note("menus", menus)

    ed.EditorWindow._build_menus = patched_build

    sys.argv = ["sona-editor", *sys.argv[3:]]
    sys.exit(ed.main())

SONA, XVFB, XDOTOOL, WORK = sys.argv[1:5]
HOME = os.path.join(WORK, "home")
RUN = os.path.join(WORK, "run")
REPORT = os.path.join(WORK, "report")
os.makedirs(HOME, exist_ok=True)
os.makedirs(RUN, mode=0o700, exist_ok=True)

failures = []
started = []


def check(ok, what, got=None):
    if ok:
        print(f"PASS {what}")
    else:
        failures.append(what)
        print(f"FAIL {what}" + ("" if got is None else f": {got!r}"))


def read(path):
    try:
        with open(path, encoding="utf-8") as f:
            return f.read()
    except OSError:
        return ""


def notes(kind):
    out = []
    for ln in read(REPORT).splitlines():
        if ln.startswith(kind + " "):
            out.append(json.loads(ln[len(kind) + 1:]))
    return out


def wait(cond, seconds=10):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        got = cond()
        if got:
            return got
        time.sleep(0.1)
    return cond()


def stop(p):
    if p.poll() is None:
        try:
            p.send_signal(signal.SIGTERM)
            p.wait(timeout=3)
        except Exception:
            p.kill()


sample = os.path.join(HOME, "notes.txt")
with open(sample, "w", encoding="utf-8") as f:
    f.write("alpha one\nbeta two\nalpha three\nfourth line\n")

try:
    read_fd, write_fd = os.pipe()
    started.append(subprocess.Popen(
        [XVFB, "-displayfd", str(write_fd), "-screen", "0", "1280x900x24", "-nolisten", "tcp"],
        pass_fds=(write_fd,), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
    os.close(write_fd)
    with os.fdopen(read_fd) as f:
        number = f.readline().strip()
    assert number.isdigit() and (number != "0" or os.environ.get("NIX_BUILD_TOP")), number
    X = {"DISPLAY": f":{number}"}

    def xdo(*args):
        return subprocess.run([XDOTOOL, *args], env=X, capture_output=True, text=True).stdout.split()

    def key(*keys):
        for k in keys:
            subprocess.run([XDOTOOL, "key", "--clearmodifiers", k], env=X, check=False)
            time.sleep(0.15)

    def type_text(text):
        subprocess.run([XDOTOOL, "type", "--clearmodifiers", "--delay", "25", text], env=X, check=False)
        time.sleep(0.15)

    def windows(pattern="Sona Text Editor"):
        return xdo("search", "--onlyvisible", "--name", pattern)

    env = {
        **X,
        "PATH": os.environ.get("PATH", ""),
        "HOME": HOME,
        "XDG_RUNTIME_DIR": RUN,
        "XDG_CONFIG_HOME": os.path.join(HOME, ".config"),
        "XDG_DATA_DIRS": os.environ.get("XDG_DATA_DIRS", ""),
        "DBUS_SESSION_BUS_ADDRESS": os.environ["DBUS_SESSION_BUS_ADDRESS"],
        "GI_TYPELIB_PATH": os.environ.get("GI_TYPELIB_PATH", ""),
        "REPORT": REPORT,
        "PYTHONDONTWRITEBYTECODE": "1",
        "NO_AT_BRIDGE": "1",
        "GDK_BACKEND": "x11",
        "GSETTINGS_BACKEND": "memory",
        "LANG": "C.UTF-8",
    }
    log_path = os.path.join(WORK, "editor.log")
    log = open(log_path, "w", encoding="utf-8")
    proc = subprocess.Popen(
        [sys.executable, __file__, "--inside", SONA, sample],
        env=env, stdin=subprocess.DEVNULL, stdout=log, stderr=log,
    )
    started.append(proc)

    wids = wait(lambda: windows("^notes\\.txt - Sona Text Editor$"), 20)
    check(bool(wids), "opens sample file with expected title")
    check(bool(xdo("search", "--onlyvisible", "--class", "^sona-editor$")),
          "window has StartupWMClass sona-editor")

    # Verify unique mnemonics in every menu bar menu
    all_menus = wait(lambda: notes("menus"), 5)
    check(bool(all_menus), "menu bar menus recorded")
    if all_menus:
        for menu_name, items in all_menus[-1].items():
            letters = [m.group(1).lower() for it in items for m in [re.search(r"_([A-Za-z0-9])", it)] if m]
            check(len(letters) == len(items) and len(letters) == len(set(letters)),
                  f"menu {menu_name} has unique mnemonics", (items, letters))

    if wids:
        xdo("windowfocus", "--sync", wids[-1])
        time.sleep(0.3)

        # Go to line 4
        key("ctrl+g")
        gwid = wait(lambda: windows("^Go to Line$"), 5)
        check(bool(gwid), "Control+G opens Go to Line dialog")
        if gwid:
            xdo("windowfocus", "--sync", gwid[-1])
            type_text("4")
            key("Return")
            wait(lambda: not windows("^Go to Line$"), 5)
        check(wait(lambda: any("Line 4 of 5" in s or "Line 4 of 4" in s for s in notes("said"))),
              "Go to Line announces line 4", notes("said")[-3:])

        # Where Am I
        xdo("windowfocus", "--sync", wids[-1])
        key("ctrl+shift+L")
        check(wait(lambda: any("notes.txt, saved, line 4" in s for s in notes("said"))),
              "Where Am I announces file, state, and line", notes("said")[-3:])

        # Find and Find Next
        key("ctrl+Home")
        key("ctrl+f")
        fwid = wait(lambda: windows("^Find$"), 5)
        check(bool(fwid), "Control+F opens Find dialog")
        if fwid:
            xdo("windowfocus", "--sync", fwid[-1])
            type_text("alpha")
            key("Return")
            wait(lambda: not windows("^Find$"), 5)
        check(wait(lambda: any("Found on line 1, column 1." in s for s in notes("said"))),
              "Find locates first match", notes("said")[-3:])
        xdo("windowfocus", "--sync", wids[-1])
        key("F3")
        check(wait(lambda: any("Found on line 3, column 1." in s for s in notes("said"))),
              "F3 finds next match on line 3", notes("said")[-3:])

        # Find and Replace All (alpha -> gamma)
        key("ctrl+h")
        rwid = wait(lambda: windows("^Find and Replace$"), 5)
        check(bool(rwid), "Control+H opens Find and Replace dialog")
        if rwid:
            xdo("windowfocus", "--sync", rwid[-1])
            type_text("alpha")
            key("Tab")
            type_text("gamma")
            key("Return")
            wait(lambda: not windows("^Find and Replace$"), 5)
        check(wait(lambda: any("Replaced 2 matches." in s for s in notes("said"))),
              "Replace All replaces both matches", notes("said")[-3:])

        # Type, Undo, Redo, Save
        xdo("windowfocus", "--sync", wids[-1])
        key("ctrl+End")
        type_text("Z")
        key("ctrl+z")
        check(wait(lambda: any("Undid." in s for s in notes("said"))), "Control+Z undoes typing", notes("said")[-3:])
        key("ctrl+y")
        check(wait(lambda: any("Redid." in s for s in notes("said"))), "Control+Y redoes typing", notes("said")[-3:])
        key("ctrl+s")
        check(wait(lambda: any("Saved notes.txt." in s for s in notes("said"))), "Control+S saves file", notes("said")[-3:])
        saved_text = read(sample)
        check("gamma one\nbeta two\ngamma three\nfourth line\nZ" == saved_text,
              "saved file on disk matches edits", saved_text)

        # Unsaved-changes prompt on Quit
        type_text("!")
        check(wait(lambda: windows("^\\*notes\\.txt - Sona Text Editor$")),
              "modified title gets asterisk prefix")
        key("ctrl+q")
        qwid = wait(lambda: windows("^Save changes\\?$"), 5)
        check(bool(qwid), "Control+Q prompts to save unsaved changes")
        if qwid:
            xdo("windowfocus", "--sync", qwid[-1])
            key("alt+d")
        check(wait(lambda: proc.poll() is not None, 8), "Discard closes the editor cleanly")
        check(read(sample) == saved_text, "Discard leaves saved file untouched")

    log.close()
    err_lines = [ln for ln in read(log_path).splitlines() if "Traceback" in ln or "CRITICAL" in ln]
    check(not err_lines, "no Python tracebacks or GTK critical errors", err_lines[:4])
finally:
    for p in reversed(started):
        stop(p)

print(f"\n{len(failures)} failed" if failures else "\nall passed")
sys.exit(1 if failures else 0)
