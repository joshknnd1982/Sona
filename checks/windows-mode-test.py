#!/usr/bin/env python3
"""checks/windows-mode-test.py: Windows desktop mode (sona-desktop
windows-mode on), on a hidden display with Marco, the Sona desktop's window
manager. Keys are typed and the mouse is clicked, and what a screen reader
would get is read through the accessibility layer: where the keyboard is,
what that is called, and what is said.

  - switched on and off while the Desktop runs: the look, the sounds and the
    plain Desktop are as they were before, and what was chosen meanwhile
    stays;
  - the icons: the arrow keys, letters, Enter, Space, Delete, the menus, and
    the same with the mouse;
  - the taskbar: Tab and Shift+Tab, the window buttons (also when a window
    closes under the keyboard), their menu, Super+Tab, the notification
    area, the volume; a maximized window ends above it;
  - the Start menu: both columns with the arrow keys, the submenus, a
    program that is started and then counted, with keys and with the mouse;
  - My Computer;
  - if the mode can't start, the plain Desktop is there;
  - every control that the keyboard can go to has a name.

    dbus-run-session -- PYTHON checks/windows-mode-test.py SONA XVFB XDOTOOL \\
        DBUS-DAEMON AT-SPI2-CORE WORK MARCO PART [PICTURES]

PART is icons, taskbar or start-menu. PICTURES is a folder for pictures of the hidden screen. It is the
windows-mode check (flake.nix), which runs it in Nix's sandbox:
    nix build -L .#checks.x86_64-linux.windows-mode
"""

import importlib.machinery
import importlib.util
import json
import os
import shutil
import signal
import subprocess
import sys
import time

if sys.argv[1] == "listen":
    # What a screen reader hears of: a line for each thing that gets the
    # keyboard (or is chosen in a menu or a list), and for each message.
    import pyatspi
    out = open(sys.argv[2], "a", buffering=1)

    def heard(event):
        try:
            if event.type.startswith("object:announcement"):
                out.write(json.dumps({"kind": "said", "name": str(event.any_data)}) + "\n")
            elif event.detail1 == 1:
                out.write(json.dumps({"kind": "on", "name": event.source.name or "",
                                      "role": event.source.getRoleName().replace("push button", "button")}) + "\n")
        except Exception as e:                # it can go away in the middle
            out.write(json.dumps({"kind": "error", "name": str(e)}) + "\n")
    pyatspi.Registry.registerEventListener(heard, "object:state-changed:focused",
                                           "object:state-changed:selected", "object:announcement")
    out.write(json.dumps({"kind": "listening", "name": ""}) + "\n")
    pyatspi.Registry.start()
    sys.exit(0)

if sys.argv[1] == "tree":
    # All that is on the screen: [what it is, its name, can it have the
    # keyboard, and where it is].
    import pyatspi
    found = []

    def walk(acc, deep):
        if acc is None or deep > 25:
            return
        states = acc.getState()
        if states.contains(pyatspi.STATE_SHOWING) or deep < 2:
            try:
                area = acc.queryComponent().getExtents(pyatspi.DESKTOP_COORDS)
                place = [area.x, area.y, area.width, area.height]
            except NotImplementedError:
                place = None
            if deep > 1:
                found.append([acc.getRoleName(), acc.name or "", states.contains(pyatspi.STATE_FOCUSABLE), place])
            for child in acc:
                walk(child, deep + 1)
    walk(pyatspi.Registry.getDesktop(0), 0)
    # (AT-SPI calls a button "button" now, and "push button" before.)
    print(json.dumps([["button" if line[0] == "push button" else line[0], *line[1:]] for line in found]))
    sys.exit(0)

if sys.argv[1] == "entries":
    # The entries of the Start menu, as a screen reader counts them: [its
    # name, its letter].
    import pyatspi

    def entries(acc, deep):
        inside = [child for child in acc if child is not None] if deep < 12 else []
        if any(child.name == "Log Off" for child in inside):
            return [[child.name, child.queryAction().getKeyBinding(0).split(";")[0]] for child in inside
                    if child.getRoleName() in ("menu item", "menu")]
        return next((got for got in (entries(child, deep + 1) for child in inside) if got), [])
    print(json.dumps(entries(pyatspi.Registry.getDesktop(0), 0)))
    sys.exit(0)

if sys.argv[1] == "picture":
    import gi
    gi.require_version("Gdk", "3.0")
    from gi.repository import Gdk
    root = Gdk.get_default_root_window()
    Gdk.pixbuf_get_from_window(root, 0, 0, root.get_width(), root.get_height()).savev(sys.argv[2], "png", [], [])
    sys.exit(0)

if sys.argv[1] == "window":
    # A program with a window, like any other.
    import gi
    gi.require_version("Gtk", "3.0")
    from gi.repository import Gtk
    window = Gtk.Window(title=sys.argv[2], default_width=420, default_height=260)
    window.add(Gtk.Entry(text="Text in " + sys.argv[2], valign=Gtk.Align.START))
    window.connect("destroy", Gtk.main_quit)
    window.connect("notify::is-active", lambda w, _p: w.is_active() and open(
        os.environ["STARTED"], "a").write(f"front {sys.argv[2]}\n"))
    window.show_all()
    window.present()
    Gtk.main()
    sys.exit(0)

BUTTON = "button"
SONA, XVFB, XDOTOOL, DBUS, ATSPI, WORK, MARCO, PART = sys.argv[1:9]
PICTURES = sys.argv[9] if len(sys.argv) > 9 else None
TOOLS = os.path.join(SONA, "sona-tools")
BIN, HOME, RUN, SHARE = (os.path.join(WORK, n) for n in ("bin", "home", "run", "share"))
DESK, CONFIG = os.path.join(HOME, "Desktop"), os.path.join(HOME, ".config")
APPS = os.path.join(SHARE, "applications")
for folder in (BIN, RUN, DESK, APPS, os.path.join(CONFIG, "sona"), os.path.join(CONFIG, "gtk-3.0"),
               *(os.path.join(HOME, n) for n in ("Documents", "Music", "Pictures", "Downloads"))):
    os.makedirs(folder, exist_ok=True)
os.chmod(RUN, 0o700)
if os.path.exists("/nix/var/nix/profiles/system") and not os.environ.get("NIX_BUILD_TOP"):
    sys.exit("Run this as the windows-mode check, in Nix's sandbox, not on a Sona computer.")
STARTED, HEARD, SOUND, LOG = (os.path.join(WORK, n) for n in ("started", "heard", "sound.json", "log"))
SETTINGS = os.path.join(CONFIG, "sona", "desktop.json")
LOOK = os.path.join(CONFIG, "glib-2.0", "settings", "keyfile")
open(STARTED, "w").close()

# ----- the stand-ins: they write down how they were started -----
NOTE = (f"#!{sys.executable}\nimport json, os, sys\nname, args = os.path.basename(sys.argv[0]), sys.argv[1:]\n"
        f"def note():\n    open({STARTED!r}, 'a').write(' '.join([name, *args]) + '\\n')\n")
PLAIN = NOTE + "note()\n"
NMCLI = NOTE + '''print({"general": "running:connected:full:enabled:enabled", "device": "wlan0:wifi:connected:Home Net"}.get(
    args[-1], "*:Home Net:53:wlan0"))
'''
PACTL = NOTE + f'''state = {SOUND!r}
s = json.load(open(state))
sink = {{"name": "speaker", "description": "Speaker", "mute": s["mute"], "monitor_source": "",
        "volume": {{"front-left": {{"value_percent": f"{{s['level']}}%"}}}}}}
if args[:2] == ["-f", "json"]:
    print(json.dumps({{"info": {{"default_sink_name": "speaker", "default_source_name": ""}}, "sinks": [sink]}}.get(args[-1], [])))
    sys.exit(0)
note()
if args[0] == "set-sink-volume":
    s["level"] = int(args[2].rstrip("%"))
else:
    s["mute"] = args[2] == "1"
open(state + ".new", "w").write(json.dumps(s))
os.replace(state + ".new", state)
'''
REAL = "#!/bin/sh\nexec " + sys.executable + " -B " + os.path.join(TOOLS, "%s") + ' "$@"\n'
with open(SOUND, "w") as f:
    json.dump({"level": 40, "mute": False}, f)
for name, text in {"nmcli": NMCLI, "pactl": PACTL, "sona-desktop": REAL % "sona-desktop",
                   "sona-menu": REAL % "sona-menu", "sona-switch": REAL % "sona-switch",
                   **{n: PLAIN for n in ("sona", "sona-tray", "sona-session", "sona-task-manager", "sona-files",
                                         "sona-help", "spd-say", "player", "writer", "browser", "mate-panel")}}.items():
    with open(os.path.join(BIN, name), "w") as f:
        f.write(text)
    os.chmod(os.path.join(BIN, name), 0o755)
for ident, name, run, more in (
        ("player", "Player", "player", "Categories=AudioVideo;\n"),
        ("writer", "Writer", "writer %F", "Categories=Office;\nMimeType=text/plain;\n"),
        ("browser", "Browser", "browser %u", "Categories=Network;\nMimeType=x-scheme-handler/https;\n"),
        ("sona-files", "Sona Files", "sona-files %U", "Categories=Utility;\nMimeType=inode/directory;\n"),
        ("sona-network", "Network", "sona gui --tab network", "Categories=Settings;X-Sona-Settings;\n")):
    with open(os.path.join(APPS, ident + ".desktop"), "w") as f:
        f.write(f"[Desktop Entry]\nType=Application\nName={name}\nExec={run}\n{more}")
with open(os.path.join(APPS, "mimeapps.list"), "w") as f:
    f.write("[Default Applications]\nx-scheme-handler/https=browser.desktop\ntext/plain=writer.desktop\n"
            "inode/directory=sona-files.desktop\nx-scheme-handler/network=sona-files.desktop\n")
with open(os.path.join(APPS, "mimeinfo.cache"), "w") as f:
    f.write("[MIME Cache]\ntext/plain=writer.desktop;\ninode/directory=sona-files.desktop;\n"
            "x-scheme-handler/https=browser.desktop;\n")
with open(os.path.join(CONFIG, "gtk-3.0", "settings.ini"), "w") as f:
    f.write("[Settings]\ngtk-theme-name=Windows XP Luna\ngtk-icon-theme-name=Windows XP\ngtk-enable-animations=false\n")
# What was chosen before the mode: it must be back after it.
os.makedirs(os.path.dirname(LOOK))
with open(LOOK, "w") as f:
    f.write("[org/sona/desktop/interface]\ngtk-theme='HighContrast'\n")
for name in ("letter.txt", "zebra.txt"):
    with open(os.path.join(DESK, name), "w") as f:
        f.write("text")
os.makedirs(os.path.join(DESK, "Holiday"))

failures, started = [], []


def check(ok, what, detail=""):
    print(("ok   " if ok else "FAIL ") + what + (f" ({detail})" if detail != "" and not ok else ""), flush=True)
    if not ok:
        failures.append(what)
        print("       heard last: " + json.dumps([e["name"] for e in heard()[-8:]]), flush=True)
    return ok


def read(path):
    try:
        with open(path) as f:
            return f.read()
    except OSError:
        return ""


def wait(test, seconds=10.0):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        got = test()
        if got:
            return got
        time.sleep(0.1)
    return test()


def heard():
    return [json.loads(line) for line in read(HEARD).splitlines(keepends=True) if line.endswith("\n")]


def start(command, **kw):
    p = subprocess.Popen(command, stdin=subprocess.DEVNULL, **kw)
    started.append(p)
    return p


def stop(p):
    if p.poll() is None:
        p.send_signal(signal.SIGTERM)
        try:
            p.wait(5)
        except subprocess.TimeoutExpired:
            p.kill()
            p.wait()


def me(*args):
    return [sys.executable, "-B", os.path.abspath(__file__), *args]


read_fd, write_fd = os.pipe()
start([XVFB, "-displayfd", str(write_fd), "-screen", "0", "1280x800x24", "-nolisten", "tcp"], pass_fds=(write_fd,),
      stderr=subprocess.DEVNULL)
os.close(write_fd)
number = b""
while not number.endswith(b"\n"):
    chunk = os.read(read_fd, 16)
    if not chunk:
        sys.exit("Xvfb did not start.")
    number += chunk
bus = os.path.join(RUN, "a11y")
start([DBUS, "--config-file", os.path.join(ATSPI, "share/defaults/at-spi2/accessibility.conf"),
       "--address", f"unix:path={bus}", "--nofork", "--nopidfile"])
wait(lambda: os.path.exists(bus))
session = os.environ["DBUS_SESSION_BUS_ADDRESS"]
env = {"PATH": BIN + ":" + os.path.dirname(sys.executable), "HOME": HOME, "XDG_RUNTIME_DIR": RUN,
       "XDG_CONFIG_HOME": CONFIG, "XDG_DATA_HOME": os.path.join(HOME, ".local", "share"),
       "XDG_DATA_DIRS": SHARE + ":" + os.environ.get("XDG_DATA_DIRS", ""), "DISPLAY": ":" + number.decode().strip(),
       "DBUS_SESSION_BUS_ADDRESS": session, "DBUS_SYSTEM_BUS_ADDRESS": session,
       "AT_SPI_BUS_ADDRESS": f"unix:path={bus}", "PULSE_SERVER": "unix:/nonexistent", "GSETTINGS_BACKEND": "keyfile",
       "GIO_USE_VFS": "local", "GDK_BACKEND": "x11", "LANG": "C.UTF-8", "XDG_CURRENT_DESKTOP": "Sona",
       "STARTED": STARTED}
for name in ("GI_TYPELIB_PATH", "GSETTINGS_SCHEMA_DIR", "GDK_PIXBUF_MODULE_FILE", "NIX_BUILD_TOP"):
    if name in os.environ:
        env[name] = os.environ[name]
for name in ("nmcli", "pactl", "sona", "spd-say", "sona-session"):
    if shutil.which(name, path=env["PATH"]) != os.path.join(BIN, name):
        sys.exit(f"{name} is not the stand-in, so the test does not start.")
log = open(LOG, "a")
start([os.path.join(ATSPI, "libexec", "at-spi2-registryd")], env=env, stderr=subprocess.DEVNULL)
start([MARCO, "--no-composite", "--replace"], env=dict(env, GSETTINGS_BACKEND="memory"), stderr=subprocess.DEVNULL)
start(me("listen", HEARD), env=env, stderr=log)
wait(heard)


def xdo(*args):
    got = subprocess.run([XDOTOOL, *args], env=env, capture_output=True, text=True, timeout=30)
    time.sleep(0.25)
    return got.stdout.split()


def key(*keys):
    """Types these; what is heard is counted from before the last one."""
    global mark
    for one in keys:
        mark = len(heard())
        xdo("key", one)


def click(x, y, button=1, times=1):
    global mark
    mark = len(heard())
    xdo("mousemove", str(int(x)), str(int(y)))
    xdo("click", "--repeat", str(times), "--delay", "80", str(button))


def click_on(name, role=None, button=1, times=1):
    """Clicks on the thing of this name, once it is there."""
    at = wait(lambda: middle(name, role), 5)
    if at is None:
        return check(False, f"{name} is there to be clicked on", sorted({n for _, n, _f, _p in tree() if n}))
    click(*at, button=button, times=times)
    return True


mark = 0


def on(name, role=None, seconds=6):
    """Whether the keyboard came to something of this name since the last key."""
    def there():
        return any(e["kind"] == "on" and (e["name"] == name or name.endswith("*") and e["name"].startswith(name[:-1]))
                   and (role is None or e["role"] == role) for e in heard()[mark:])
    return wait(there, seconds)


def last_on():
    return next((e["name"] for e in reversed(heard()) if e["kind"] == "on"), "")


def said(words, seconds=6):
    return wait(lambda: any(e["kind"] == "said" and words in e["name"] for e in heard()[mark:]), seconds)


def began(words, seconds=8):
    """Whether a stand-in was started like this since the last call."""
    global seen
    ok = wait(lambda: any(line.startswith(words) for line in read(STARTED)[seen:].splitlines()), seconds)
    seen = len(read(STARTED))
    return ok


seen = 0


def windows(name):
    return xdo("search", "--onlyvisible", "--name", f"^{name}$")


def front():
    """The name of the window that has the keyboard."""
    return " ".join(xdo("getactivewindow", "getwindowname"))


def tree():
    got = subprocess.run(me("tree"), env=env, capture_output=True, text=True, timeout=60)
    return json.loads(got.stdout or "[]")


def middle(name, role=None):
    """Where the thing of this name is on the screen."""
    for what, its, _focus, place in tree():
        if its == name and (role is None or what == role) and place and place[2] > 0:
            return place[0] + place[2] / 2, place[1] + place[3] / 2
    return None


def picture(name):
    if PICTURES:
        os.makedirs(PICTURES, exist_ok=True)
        subprocess.run(me("picture", os.path.join(PICTURES, name + ".png")), env=env, stderr=log, timeout=60)


def tool(*command):
    """Runs a command to its end and gives what it wrote."""
    got = subprocess.run(command, env=env, capture_output=True, text=True, timeout=60)
    log.write(got.stderr)
    return got.stdout.strip()


def named(where):
    """Every control that the keyboard can go to has a name."""
    bad = [what for what, name, focus, _ in tree() if focus and not name.strip()
           and what not in ("frame", "window", "dialog", "scroll pane", "viewport", "panel", "filler", "text")]
    check(not bad, f"{where}: every control has a name", bad)


# ----- where the arrow keys go in the Start menu, without a window -----
loader = importlib.machinery.SourceFileLoader("sona_menu", os.path.join(TOOLS, "sona-menu"))
sm = importlib.util.module_from_spec(importlib.util.spec_from_loader("sona_menu", loader))
sys.dont_write_bytecode = True
loader.exec_module(sm)
COLUMNS = ([("internet", 1), ("e-mail", 2), ("program", 4), ("all", 12)],
           [("documents", 1), ("recent", 2), ("pictures", 3), ("run", 12)], [("log off", 13), ("turn off", 13)])
wrong = [(at, name, got, want) for at, name, want in (
    (None, "Down", "internet"), ("internet", "Down", "e-mail"), ("internet", "Up", "log off"),
    ("log off", "Down", "internet"), ("log off", "Up", "all"), ("turn off", "Up", "run"), ("all", "Down", "log off"),
    ("run", "Down", "turn off"), ("documents", "Up", "turn off"), ("recent", "Left", "e-mail"),
    ("program", "Right", "pictures"), ("documents", "Right", "documents"), ("log off", "Right", "turn off"),
    ("turn off", "Left", "log off"), ("all", "Tab", "documents"), ("documents", "Tab", "log off"),
    ("turn off", "Tab", "internet"), ("internet", "Back", "log off"), ("documents", "Back", "internet"),
    ("log off", "Back", "documents"), ("internet", "End", "all"), ("run", "Home", "documents"),
    ("internet", "a", None)) for got in [sm.start_menu_move(COLUMNS, at, name)] if got != want]
check(not wrong, "where each key goes in the Start menu", wrong)
gone = [name for name in sm.FIRST_USED if name.startswith("sona-") and not os.path.exists(os.path.join(TOOLS, name))]
check("sona-editor.desktop" in sm.FIRST_USED and not gone, "Sona's own programs in it are there", gone)

BESIDE = (1000, 500)              # a place on the Desktop with no icon


def switched_on():
    """The plain Desktop, and then the mode."""
    global desktop
    desktop = start([sys.executable, "-B", os.path.join(TOOLS, "sona-desktop")], env=env, stderr=log, stdout=log)
    wait(lambda: windows("Desktop"), 30)
    time.sleep(1.5)
    check(windows("Start bar") and not windows("Taskbar"), "without the mode, the plain Desktop with its Start button")
    # Sona Manager, where it is switched on, is such a window in front.
    manager = start(me("window", "Manager"), env=env, stderr=log)
    wait(lambda: front() == "Manager")
    words = tool("sona-desktop", "windows-mode", "on")
    check(words.startswith("Windows desktop mode is on. "), "switched on, in words", words)
    check(json.loads(read(SETTINGS) or "{}").get("windows_mode") is True, "the choice is kept")
    check("gtk-theme='Windows XP Luna'" in read(LOOK) and "theme-name='windows-xp'" in read(LOOK),
          "the look and the sounds are Windows XP's", read(LOOK))
    check(wait(lambda: windows("Taskbar"), 20), "the Desktop that runs becomes the other one, with a taskbar")
    check(desktop.poll() is None, "in the same program")
    time.sleep(2)
    check(front() == "Manager", "the keyboard stays in the window it was in", front())
    stop(manager)
    check(wait(lambda: front() == "Desktop"), "when that window closes, the Desktop has the keyboard", front())
    check(tool("sona-desktop", "windows-mode", "on") == "Windows desktop mode is on already.", "twice is said")
    click(*BESIDE)
    key("Home")
    named("the Desktop")
    picture("desktop")


def icons():
    """The icons, with the keyboard and with the mouse."""
    things = [(what, name) for what, name, _f, _p in tree() if what == "list item"]
    check([n for _, n in things] == ["My Documents", "My Computer", "My Network Places", "Recycle Bin",
                                     "Holiday, folder", "letter.txt", "zebra.txt"], "the icons, in order", things)
    key("Down")
    check(on("My Computer", "list item"), "Down Arrow goes to the next icon")
    key("End")
    check(on("zebra.txt"), "End goes to the last one")
    key("l")
    check(on("letter.txt"), "a letter goes to a name")
    key("space")
    check(said("Picked. 1 picked.") and on("letter.txt, picked", seconds=1) is not None, "Space picks")
    key("space")
    check(said("Not picked."), "and again not")
    key("Return")
    check(began(f"writer {DESK}/letter.txt"), "Enter opens a file")
    key("Home", "Return")
    check(began(f"sona-files {HOME}/Documents") or began(f"sona-files file://{HOME}/Documents", 1),
          "Enter opens My Documents", read(STARTED))
    key("z", "Menu")
    check(on("Open", "menu item"), "the Menu key opens the menu, and its first line is said")
    menu = [name for what, name, _f, _p in tree() if what in ("menu item", "menu")]
    check("Delete" in menu and "Rename" in menu and "Properties" in menu, "the lines of a file", menu)
    picture("icon-menu")
    key("Escape", "Delete")
    check(said("Moved zebra.txt to the Recycle Bin.") and not os.path.exists(DESK + "/zebra.txt"),
          "Delete moves to the Recycle Bin")
    key("l", "Menu")
    wait(lambda: middle("Compress (zip)...", "menu item"))
    key("z")
    check(wait(lambda: windows("Compress")), "a file can be compressed from its menu")
    key("Return")
    check(said("Created letter.zip, ") and os.path.exists(DESK + "/letter.zip") and on("letter.zip"),
          "the archive gets an icon, and the keyboard is on it", last_on())
    key("Menu")
    wait(lambda: middle("Extract here", "menu item"))
    menu = [name for what, name, _f, _p in tree() if what in ("menu item", "menu")]
    check("Extract here" in menu and "Extract to..." in menu and "Delete" in menu, "the lines of an archive", menu)
    key("Escape")
    os.unlink(DESK + "/letter.zip")
    wait(lambda: not any(n == "letter.zip" for _, n, _f, _p in tree()))
    for n in range(40):
        open(os.path.join(DESK, f"many {n:02}.txt"), "w").close()
    wait(lambda: any(n == "many 39.txt" for _, n, _f, _p in tree()))
    key("Home", "Right")
    beside = last_on()
    check(beside not in ("My Documents", "My Computer", ""), "Right Arrow goes to the next column", beside)
    key("Left")
    check(on("My Documents"), "and Left Arrow back")
    picture("many-icons")
    for n in range(40):
        os.unlink(os.path.join(DESK, f"many {n:02}.txt"))
    wait(lambda: not any(n.startswith("many") for _, n, _f, _p in tree()))

    # ----- the icons with the mouse -----
    click_on("letter.txt", "list item")
    check(on("letter.txt"), "a click goes to an icon")
    began("-", 0)
    click_on("letter.txt", "list item", times=2)
    check(began("writer "), "a double click opens it")
    click_on("letter.txt", "list item", button=3)
    check(wait(lambda: middle("Rename", "menu item")), "a right click opens its menu")
    key("Escape")
    click(*BESIDE, button=3)
    check(wait(lambda: middle("Arrange Icons By", "menu")), "a right click beside the icons opens the Desktop's menu",
          [name for what, name, _f, _p in tree() if what in ("menu item", "menu")])
    key("Escape")


def taskbar():
    """The taskbar, the windows and the notification area."""
    global mark
    start(me("window", "First Letter"), env=env, stderr=log)
    wait(lambda: windows("First Letter"))
    second = start(me("window", "Second Letter"), env=env, stderr=log)
    wait(lambda: windows("Second Letter"))
    time.sleep(1)
    named("the taskbar")
    bar = [n for w, n, f, _ in tree() if w == BUTTON and f]
    check(bar[:3] == ["Start", "First Letter", "Second Letter"] and "System Tray" in bar, "the buttons of the taskbar", bar)
    check(any(n.startswith("Wi-Fi: connected to Home Net") for n in bar) and
          any(n.startswith("Volume: 40 percent") for n in bar) and any(":" in n and "2" in n for n in bar[-1:]),
          "the network, the volume and the time", bar)
    picture("taskbar")
    wid = windows("Second Letter")[-1]
    tool(XDOTOOL, "windowactivate", "--sync", wid)
    time.sleep(0.5)
    click_on("Second Letter", BUTTON, button=3)
    check(wait(lambda: middle("Maximize", "menu item")), "a right click on a window button opens its menu")
    picture("window-menu")
    click_on("Maximize", "menu item")
    time.sleep(1.5)
    area = dict(part.split("=") for part in xdo("getwindowgeometry", "--shell", wid) if "=" in part)
    bottom = (middle("Start", BUTTON) or (0, 0))[1]
    check(int(area["Y"]) + int(area["HEIGHT"]) < bottom and int(area["WIDTH"]) > 1200,
          "a maximized window ends above the taskbar", (area, bottom))
    picture("maximized")
    click_on("Second Letter", BUTTON)
    check(wait(lambda: middle("Second Letter, minimized", BUTTON)), "a click on the front window's button minimizes it")
    began("-", 0)
    click_on("Second Letter, minimized", BUTTON)
    check(began("front Second Letter"), "and the next click brings it back")
    click_on("First Letter", BUTTON)
    check(began("front First Letter"), "a click on another button brings that window to the front")

    tool("sona-switch", "taskbar", "next")
    check(on("First Letter", BUTTON), "Super+Tab goes to the first window button")
    mark = len(heard())
    tool("sona-switch", "taskbar", "next")
    check(on("Second Letter"), "again: the next one")
    mark = len(heard())
    tool("sona-switch", "taskbar", "previous")
    check(on("First Letter"), "Super+Shift+Tab: back")
    key("Right")
    check(on("Second Letter"), "Right Arrow goes to the next button")
    began("-", 0)
    key("Return")
    check(began("front Second Letter"), "Enter brings the window to the front")
    tool("sona-switch", "taskbar", "previous")
    key("Menu")
    check(on("Restore", seconds=1) or on("Minimize"), "the Menu key opens the window's menu")
    key("n")
    check(wait(lambda: middle("Second Letter, minimized", BUTTON)), "N minimizes the window")
    tool("sona-switch", "taskbar", "previous")
    mark = len(heard())
    stop(second)
    check(on("First Letter", BUTTON), "when its window closes, the keyboard goes to the button beside it")
    key("Tab")
    check(on("System Tray", BUTTON), "Tab goes to the notification area")
    key("Right")
    check(on("Wi-Fi: connected to Home Net*"), "then the network")
    began("-", 0)
    key("Return")
    check(began("sona gui --tab network"), "Enter opens its settings")
    key("Right")
    check(on("Volume: 40 percent*"), "then the volume")
    before = front()
    key("Return")
    check(wait(lambda: windows("Volume")) and on("Volume", "slider"), "Enter opens the volume")
    named("the volume")
    picture("volume")
    key("Up")
    check(wait(lambda: json.loads(read(SOUND))["level"] == 45), "Up Arrow makes it louder", read(SOUND))
    key("Tab")
    check(on("Mute", "check box"), "Tab goes to Mute")
    key("space")
    check(wait(lambda: json.loads(read(SOUND))["mute"]), "Space mutes")
    key("Escape")
    check(wait(lambda: not windows("Volume")) and on("Volume: *"), "Escape closes it, and the keyboard is back")
    time.sleep(1)
    check(front() == before, "and stays on the taskbar", (front(), before))
    key("End")
    check(":" in last_on() and "Volume" not in last_on(), "End goes to the time", last_on())
    key("Tab")
    check(on("letter.txt", "list item") or on("My Documents", seconds=1), "Tab goes on to the Desktop")
    key("shift+Tab")
    check(on("System Tray"), "Shift+Tab goes back to the notification area")
    key("Escape")
    check(on("*", "list item"), "Escape goes to the Desktop")
    key("Tab")
    check(on("Start", BUTTON), "Tab goes to the Start button")
    key("Menu")
    check(on("Open the Start menu", "menu item"), "its menu", last_on())
    lines = [name for what, name, _f, _p in tree() if what == "menu item"]
    check("Show the Desktop" in lines and "Task Manager" in lines and "Properties" in lines, "the taskbar's own lines", lines)
    key("Escape")


def start_menu():
    """The Start menu, and My Computer, which it opens."""
    key("Tab")
    check(on("Start", BUTTON), "Tab goes to the Start button")
    # (The one that Start begins stays, as on a Sona computer: the next times
    # only ask it.)
    key("Return")
    check(wait(lambda: windows("Start menu"), 20), "Enter on Start opens the Start menu")
    low = [p[1] + p[3] for w, n, _f, p in tree() if n == "Turn Off Computer" and p]
    bar = middle("Start", BUTTON)
    check(low and bar and bar[1] - 40 < low[0] <= bar[1], "right above the taskbar", (low, bar))
    check(on("Internet, Browser") or last_on() == "Internet, Browser", "on its first entry", last_on())
    named("the Start menu")
    picture("start-menu")
    lines = [name for what, name, _f, _p in tree() if what in ("menu item", "menu")]
    for want in ("Internet, Browser", "All Programs", "My Documents", "My Recent Documents", "My Computer",
                 "Control Panel", "Printers and Faxes", "Help and Support", "Search", "Run...", "Log Off", "Turn Off Computer"):
        check(want in lines, f"in the Start menu: {want}", lines)
    high = {name: place[3] for _w, name, _f, place in tree() if place}
    check(high.get("All Programs", 0) >= 32 and high.get("My Music", 0) >= 28, "with pictures as large as they should be",
          [high.get("All Programs"), high.get("My Music")])
    got = json.loads(tool(*me("entries")) or "[]")
    check(got and got[0][0] == "Internet, Browser" and got[-1][0] == "Turn Off Computer",
          "only what can be chosen is counted", got)
    letters = {name: letter.lower() for name, letter in got}
    want = {"Internet, Browser": "i", "All Programs": "p", "My Documents": "m", "Control Panel": "c",
            "Printers and Faxes": "f", "Run...": "r", "Log Off": "l", "Turn Off Computer": "u"}
    check(all(letters.get(name) == letter for name, letter in want.items()) and all(letters.values()),
          "a screen reader is told the letter of each entry", letters)
    key("Right")
    check(on("My Documents"), "Right Arrow goes to the other column")
    key("Down")
    check(on("My Recent Documents"), "Down Arrow goes down in it")
    key("Left")
    check(on("E-mail*"), "Left Arrow goes back, to the entry beside it")
    key("Home", "Up")
    check(on("Log Off"), "Up Arrow from the top goes to the row below")
    key("Right")
    check(on("Turn Off Computer"), "and Right Arrow to Turn Off Computer")
    key("Up")
    check(on("Run..."), "Up Arrow goes to the column above it")
    key("End", "Tab", "Tab")
    check(on("Internet, Browser"), "Tab goes round its parts")
    key("End")
    check(on("All Programs"), "All Programs is last on the left")
    key("Right")
    time.sleep(1)
    picture("all-programs")
    check(last_on() in ("Accessories", "Internet", "Multimedia", "Office", "Sound and Video", "Sound & Video"),
          "Right Arrow opens All Programs, on its first group", last_on())
    key("Left")
    time.sleep(0.5)
    key("Up")
    check(on("Sona Files"), "Left Arrow closes it, and Up Arrow goes on in the column")
    key("Right")
    time.sleep(0.5)
    for _ in range(14):
        if last_on() != "Control Panel":
            key("Down")
    check(last_on() == "Control Panel", "Down Arrow reaches the Control Panel", last_on())
    key("Right")
    time.sleep(0.5)
    check(last_on() == "Open the Control Panel", "Right Arrow opens it", last_on())
    key("Escape")
    time.sleep(1)
    began("-", 0)
    tool("sona-menu")
    wait(lambda: windows("Start menu"))
    time.sleep(1)
    click_on("My Computer", "menu item")
    check(wait(lambda: windows("My Computer"), 20), "a click on My Computer opens it")

    # ----- My Computer -----
    time.sleep(1)
    check(last_on() == "Home folder", "it opens on its first line", last_on())
    named("My Computer")
    picture("my-computer")
    key("Down")
    check(on("My Documents", "list item"), "Down Arrow goes to the next line")
    key("l")
    check(on("Local Disk*"), "a letter goes to a line")
    key("Home")
    check(on("Home folder"), "Home goes to the first one")
    began("-", 0)
    key("Return")
    check(began("sona-files ") and wait(lambda: not windows("My Computer")), "Enter opens a folder, and the window goes")

    # ----- a program from the Start menu is counted -----
    tool("sona-menu")
    wait(lambda: windows("Start menu"))
    time.sleep(1)
    click_on("Sona Files", "menu item")
    check(began("sona-files"), "a click starts it")
    check(json.loads(read(os.path.join(CONFIG, "sona", "menu-used.json")) or "{}").get("sona-files.desktop") == 1,
          "and it is counted", read(os.path.join(CONFIG, "sona", "menu-used.json")))


def switched_off():
    """Off again, and a mode that can't start."""
    global desktop
    with open(LOOK) as f:
        now = f.read()
    with open(LOOK, "w") as f:
        f.write(now.replace("theme-name='windows-xp'", "theme-name='mine'"))
    start(me("window", "First Letter"), env=env, stderr=log)
    wait(lambda: front() == "First Letter")
    words = tool("sona-desktop", "windows-mode", "off")
    check(words.startswith("Windows desktop mode is off. "), "switched off, in words", words)
    check("gtk-theme='HighContrast'" in read(LOOK) and "icon-theme" not in read(LOOK),
          "the look is the one from before", read(LOOK))
    check("theme-name='mine'" in read(LOOK), "what was chosen meanwhile stays", read(LOOK))
    check(wait(lambda: not windows("Taskbar"), 20), "the taskbar is gone")
    time.sleep(3)
    check(desktop.poll() is None and windows("Desktop") and windows("Start bar"), "the plain Desktop is back")
    check(front() == "First Letter", "and the keyboard stays where it was", front())
    rows = [name for what, name, _f, _p in tree() if what in ("table cell", "tree table", "table")]
    check("Home folder" in rows and "Trash" in json.dumps(rows) and "My Computer" not in rows, "and is the plain list", rows)
    picture("switched-off")
    start([os.path.join(BIN, "sona-menu")], env=env, stderr=log)      # (the first one stays)
    check(wait(lambda: windows("Sona Main Menu"), 20), "the menu is the Main Menu")
    key("Escape")

    # ----- switched while the Desktop or the taskbar has the keyboard -----
    wait(lambda: not windows("Sona Main Menu"))
    xdo("windowactivate", *windows("Desktop")[:1])
    check(wait(lambda: front() == "Desktop"), "the keyboard is on the plain Desktop", front())
    tool("sona-desktop", "windows-mode", "on")
    check(wait(lambda: windows("Taskbar"), 20), "the mode is on again")
    check(wait(lambda: front() == "Desktop"), "the keyboard goes along to the Desktop with icons", front())
    time.sleep(1)
    key("End")
    check(on("letter.txt"), "and its keys work at once", last_on())     # (zebra.txt was deleted above)
    key("Tab")
    check(wait(lambda: front() == "Taskbar"), "the keyboard is on the taskbar", front())
    tool("sona-desktop", "windows-mode", "off")
    check(wait(lambda: windows("Start bar") and not windows("Taskbar"), 20), "the mode is off again")
    check(wait(lambda: front() == "Desktop"), "the keyboard goes along to the plain Desktop", front())

    # ----- nobody is left without a Desktop -----
    stop(desktop)
    wait(lambda: not windows("Desktop"))
    broken = os.path.join(WORK, "broken")
    os.makedirs(broken)
    for name in ("sona-desktop", "sona_archives.py"):
        shutil.copy(os.path.join(TOOLS, name), broken)
    with open(os.path.join(broken, "sona_windows_mode.py"), "w") as f:
        f.write("raise RuntimeError('broken for the test')\n")
    with open(SETTINGS, "w") as f:
        json.dump({"windows_mode": True}, f)
    desktop = start([sys.executable, "-B", os.path.join(broken, "sona-desktop")], env=env, stderr=log, stdout=log)
    check(wait(lambda: windows("Desktop") and windows("Start bar"), 20) and not windows("Taskbar"),
          "if the mode can't start, the plain Desktop is there")
    rows = [name for what, name, _f, _p in tree() if what == "table cell"]
    check("Home folder" in rows, "with its list", rows)


# The parts need nothing from each other, so they can run at the same time.
PARTS = {"icons": (switched_on, icons, switched_off), "taskbar": (switched_on, taskbar),
         "start-menu": (switched_on, start_menu)}
desktop = None
try:
    for step in PARTS[PART]:
        step()
finally:
    for p in reversed(started):
        stop(p)
    log.close()
    if failures:
        print("----- what the programs wrote -----\n" + read(LOG)[-6000:])

print(f"{PART}: {len(failures)} failed" if failures else f"{PART}: all of it works.")
sys.exit(1 if failures else 0)
