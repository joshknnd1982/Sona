#!/usr/bin/env python3
"""checks/desktop-menu-test.py: what can be done with a file on the Desktop
(sona-tools/sona-desktop), typed with the keyboard on a hidden display, with
a Desktop folder of its own. What counts is what then is in the folder:

  - copy, cut and paste, also from and to another program's clipboard the
    way Files (Caja) does it, and never writing over a file;
  - New folder and text document, Rename, Sort by, and that it is kept;
  - shortcuts to a program, a web page, a file and a folder;
  - Compress, Extract, Terminal and Sona Manager start the right program
    with the right file (stand-ins that write down how they were started);
  - the menu only has what can be done with the line, and no letter twice.

    dbus-run-session -- PYTHON checks/desktop-menu-test.py SONA XVFB XDOTOOL WORK

It is the desktop-menu check (flake.nix), which runs it in Nix's sandbox:
    nix build -L .#checks.x86_64-linux.desktop-menu
"""

import importlib.machinery
import importlib.util
import json
import os
import signal
import subprocess
import sys
import time

INSIDE = sys.argv[1] == "--inside"
if INSIDE:
    SONA = sys.argv[2]
else:
    SONA, XVFB, XDOTOOL, WORK = sys.argv[1:5]


def load():
    path = os.path.join(SONA, "sona-tools", "sona-desktop")
    loader = importlib.machinery.SourceFileLoader("sona_desktop", path)
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader("sona_desktop", loader))
    sys.dont_write_bytecode = True
    loader.exec_module(module)
    return module


if INSIDE:
    # The real Desktop window; what it says, and its menu for each line, are
    # written down as well.
    sd = load()
    from gi.repository import GLib, Gtk
    report = open(os.environ["REPORT"], "a", buffering=1)
    real_say = sd.Desktop.say
    sd.Desktop.say = lambda self, text: (report.write(f"said {text}\n"), real_say(self, text))[1]
    build = sd.Desktop.build_menu

    def lines(menu, deep=""):
        out = []
        for item in menu.get_children():
            if isinstance(item, Gtk.SeparatorMenuItem):
                continue
            out.append(deep + item.get_label())
            if item.get_submenu():
                out += lines(item.get_submenu(), deep + "  ")
        return out

    def build_menu(self, row, event):
        menu = build(self, row, event)
        report.write("menu " + json.dumps([row[0] if row else None, lines(menu)]) + "\n")
        return menu
    sd.Desktop.build_menu = build_menu
    real_fill = sd.Desktop.fill

    def fill(self):
        real_fill(self)
        report.write("rows " + json.dumps([row[0] for row in self.store]) + "\n")
        return False
    sd.Desktop.fill = fill
    window = sd.Desktop()
    window.show_all()
    window.view.grab_focus()
    GLib.timeout_add_seconds(150, Gtk.main_quit)
    Gtk.main()
    sys.exit(0)

BIN, HOME, RUN, DESK = (os.path.join(WORK, n) for n in ("bin", "home", "run", "home/Desktop"))
for folder in (BIN, RUN, DESK):
    os.makedirs(folder, exist_ok=True)
os.chmod(RUN, 0o700)
STARTED, REPORT = os.path.join(WORK, "started"), os.path.join(WORK, "report")
os.makedirs(os.path.join(WORK, "share", "applications"), exist_ok=True)
with open(os.path.join(WORK, "share", "applications", "browser.desktop"), "w") as f:
    f.write("[Desktop Entry]\nType=Application\nName=Browser\nExec=web %u\nNoDisplay=true\n"
            "MimeType=x-scheme-handler/https;\n")
with open(os.path.join(WORK, "share", "applications", "mimeapps.list"), "w") as f:
    f.write("[Default Applications]\nx-scheme-handler/https=browser.desktop\n")
for name in ("web", "engrampa", "mate-terminal", "sona", "sona-session", "sona-menu", "spd-say"):
    with open(os.path.join(BIN, name), "w") as f:
        f.write(f"#!{sys.executable}\nimport sys\nopen({STARTED!r}, 'a').write("
                f"{name!r} + ' ' + ' '.join(sys.argv[1:]) + '\\n')\n")
    os.chmod(os.path.join(BIN, name), 0o755)

failures = []
started = []


def check(ok, what, detail=""):
    print(("ok   " if ok else "FAIL ") + what + (f" ({detail})" if detail != "" and not ok else ""), flush=True)
    if not ok:
        failures.append(what)


def read(path):
    try:
        with open(path) as f:
            return f.read()
    except OSError:
        return ""


def wait(test, seconds=6.0):
    end = time.monotonic() + seconds
    while time.monotonic() < end and not test():
        time.sleep(0.1)
    return test()


def here():
    return sorted(os.listdir(DESK))


def put(name, text="x", age=0):
    path = os.path.join(DESK, name)
    with open(path, "w") as f:
        f.write(text)
    os.utime(path, (time.time() - age,) * 2)


def stop(p):
    if p.poll() is None:
        p.send_signal(signal.SIGTERM)
        try:
            p.wait(5)
        except subprocess.TimeoutExpired:
            p.kill()
            p.wait()


# ----- the copying itself, where a mistake would cost somebody a file -----
sd = load()
a, b = os.path.join(WORK, "a"), os.path.join(WORK, "b")
os.makedirs(os.path.join(a, "box", "deep"))
os.makedirs(b)
for name, text in (("one.txt", "mine"), ("box/deep/two.txt", "two"), ("x.tar.gz", "gz")):
    with open(os.path.join(a, name), "w") as f:
        f.write(text)
with open(os.path.join(b, "one.txt"), "w") as f:
    f.write("theirs")
os.symlink("nowhere", os.path.join(a, "box", "link"))
sd.bring(os.path.join(a, "one.txt"), b, False)
check(read(b + "/one.txt") == "theirs" and read(b + "/one (copy).txt") == "mine",
      "a file that is there already is never written over")
sd.bring(os.path.join(a, "one.txt"), b, False)
sd.bring(os.path.join(a, "x.tar.gz"), b, False)
sd.bring(os.path.join(a, "x.tar.gz"), b, False)
check({"one (copy 2).txt", "x (copy).tar.gz"} <= set(os.listdir(b)), "the next copies get names of their own",
      os.listdir(b))
sd.bring(os.path.join(a, "box"), b, False)
check(read(b + "/box/deep/two.txt") == "two" and os.readlink(b + "/box/link") == "nowhere",
      "a folder is copied with all that is in it, links as links")
try:
    sd.bring(os.path.join(a, "box"), os.path.join(a, "box", "deep"), True)
    inside = "no error"
except OSError as e:
    inside = e.strerror
check("inside itself" in inside and os.listdir(a + "/box/deep") == ["two.txt"], "not a folder into itself", inside)
os.rename_, os.rename = os.rename, lambda *_: (_ for _ in ()).throw(OSError(18, "another drive"))
sd.bring(os.path.join(a, "box"), os.path.join(b, "box", "deep"), True)
check(read(b + "/box/deep/box/deep/two.txt") == "two" and not os.path.exists(a + "/box"),
      "moved to another drive: copied, then the old one is removed")
copyfileobj = sd.shutil.copyfileobj


def full(source, target, _size):
    target.write(source.read(1))
    raise OSError(28, "No space left on device")


sd.shutil.copyfileobj = full
before = sorted(os.listdir(b))
try:
    sd.bring(os.path.join(a, "one.txt"), b, True)
    trouble = "no error"
except OSError as e:
    trouble = e.strerror
check("No space" in trouble and read(a + "/one.txt") == "mine" and sorted(os.listdir(b)) == before,
      "the drive is full: the file stays where it was, and no half copy is left", trouble)
sd.shutil.copyfileobj, os.rename = copyfileobj, os.rename_

# ----- the window -----
put("apple.txt", "apple", 300)
put("Zebra.txt", "zebra, the longest of them", 200)
put("music.zip", "zip", 100)
os.makedirs(os.path.join(DESK, "Letters"))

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
        time.sleep(0.12)
        return out

    def key(*names):
        for name in names:
            xdo("key", name)

    def said():
        return [ln[5:] for ln in read(REPORT).splitlines() if ln.startswith("said ")]

    def last_menu():
        found = [json.loads(ln[5:]) for ln in read(REPORT).splitlines() if ln.startswith("menu ")]
        return found[-1] if found else [None, []]

    def line(name):
        """Put the keyboard on the line that starts with name."""
        key("Escape", "Home")   # Home: letters typed before are forgotten
        xdo("type", "--delay", "30", name)

    def named(title, text):
        """Answer a window that asks for a name."""
        wid = wait(lambda: xdo("search", "--onlyvisible", "--name", f"^{title}$"))
        check(wid, f"{title} asks for a name")
        if wid:
            xdo("windowfocus", "--sync", wid[-1])
            key("ctrl+a")
            xdo("type", "--delay", "30", text)
            key("Return")
            time.sleep(0.4)
            xdo("windowfocus", "--sync", window[-1])

    env = {**X, "PATH": BIN + ":" + os.path.dirname(sys.executable), "HOME": HOME, "XDG_RUNTIME_DIR": RUN,
           "XDG_CONFIG_HOME": os.path.join(HOME, ".config"), "REPORT": REPORT,
           "XDG_DATA_DIRS": os.path.join(WORK, "share") + ":" + os.environ.get("XDG_DATA_DIRS", ""),
           "XDG_CURRENT_DESKTOP": "Sona", "GIO_USE_VFS": "local",
           "GIO_USE_VOLUME_MONITOR": "unix", "DBUS_SESSION_BUS_ADDRESS": os.environ["DBUS_SESSION_BUS_ADDRESS"],
           "GI_TYPELIB_PATH": os.environ.get("GI_TYPELIB_PATH", ""), "PYTHONDONTWRITEBYTECODE": "1",
           "NO_AT_BRIDGE": "1", "GDK_BACKEND": "x11", "GSETTINGS_BACKEND": "memory", "LANG": "C.UTF-8"}
    log = open(os.path.join(WORK, "log"), "w")
    started.append(subprocess.Popen([sys.executable, __file__, "--inside", SONA], env=env,
                                    stdin=subprocess.DEVNULL, stdout=log, stderr=log))
    window = []

    def appeared():
        window[:] = xdo("search", "--onlyvisible", "--name", "^Desktop$")
        return window
    check(wait(appeared, 30), "the Desktop is there")
    time.sleep(1)
    xdo("windowfocus", "--sync", window[-1])

    # Every kind of line: what its menu has, and no letter twice.
    def menu_of(name):
        line(name)
        key("Menu")
        time.sleep(0.3)
        got = last_menu()
        key("Escape")
        return got

    def letters(menu):
        tops = [ln for ln in menu if not ln.startswith(" ")]
        found = [ln[ln.index("_") + 1].lower() for ln in tops if "_" in ln]
        return len(found) == len(set(found)) == len(tops), found
    plain = lambda menu: [ln.replace("_", "") for ln in menu]  # noqa: E731
    for name, has, lacks in (
            ("apple", ("Cut", "Copy", "Open With...", "Compress (zip)...", "Rename", "Properties"),
             ("Extract here", "Empty Trash...", "Paste", "Safely remove", "Send to")),
            ("music", ("Extract here", "Copy"), ("Compress (zip)...",)),
            ("Trash", ("Properties", "New", "Sort by"), ("Cut", "Copy", "Rename", "Move to the trash")),
            ("Home", ("Properties", "Terminal here"), ("Cut", "Rename", "Move to the trash"))):
        on, menu = menu_of(name)
        words = plain(menu)
        check(on and on.startswith(name) and words[0] == "Open" and all(h in words for h in has)
              and not any(x in words for x in lacks), f"the menu of {name} has what can be done with it", (on, words))
        check(letters(menu)[0], f"the menu of {name}: each line has a letter of its own", letters(menu)[1])
    check(any("Empty Trash" in w for w in plain(menu_of("Trash")[1])), "the trash can be emptied from its menu")

    # Letters, and that the next key works at once.
    def on():
        key("Menu")
        got = last_menu()[0]
        key("Escape")
        return got
    with open(os.path.join(DESK, "Zoo.txt"), "w"):
        pass
    time.sleep(1.5)
    key("Home", "z")
    check(on() == "Zebra.txt", "Z goes to Zebra, and the Menu key works right after it", on())
    time.sleep(1)
    key("z")
    check(on() == "Zoo.txt", "Z again goes to the next one", on())
    time.sleep(1)
    key("z")
    check(on() == "Zebra.txt", "and around to the first", on())
    time.sleep(1)
    xdo("type", "--delay", "60", "zo")
    check(on() == "Zoo.txt", "Z and O quickly go to Zoo", on())
    os.unlink(os.path.join(DESK, "Zoo.txt"))
    time.sleep(1.5)

    line("apple")
    key("ctrl+c")
    check("apple.txt copied. Control+V pastes it." in said(), "Control+C says what it did", said()[-2:])
    check("Paste" in plain(menu_of("Home")[1]), "now the menu has Paste")
    key("ctrl+v")
    check(wait(lambda: read(DESK + "/apple (copy).txt") == "apple"), "Control+V pastes a copy", here())
    check(wait(lambda: "Copied apple (copy).txt to the Desktop." in said()), "and says so", said()[-2:])

    # Another program's clipboard, in the way Files does it, read by a program of its own.
    def clipboard(*args):
        return subprocess.run([sys.executable, "-c", CLIP, *args], env=env, capture_output=True, text=True, timeout=20)
    CLIP = ("import sys, gi\ngi.require_version('Gtk', '3.0')\nfrom gi.repository import Gtk, Gdk, GLib\n"
            "c = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)\n"
            "for t in sys.argv[1:]:\n"
            "    d = c.wait_for_contents(Gdk.Atom.intern(t, False))\n"
            "    print(repr(d.get_data().decode()) if d else None)\n")
    line("Zebra")
    key("ctrl+x")
    uri = "file://" + DESK + "/Zebra.txt"
    got = clipboard("x-special/mate-copied-files", "text/uri-list").stdout.splitlines()
    check(got == [repr("cut\n" + uri), repr(uri + "\r\n")], "Files gets a cut file as it expects it", got)
    away = os.path.join(WORK, "away")
    os.makedirs(away)
    with open(os.path.join(away, "from files.txt"), "w") as f:
        f.write("files")
    GIVE = ("import sys, gi\ngi.require_version('Gtk', '3.0')\nfrom gi.repository import Gtk, Gdk, GLib\n"
            "w = Gtk.Window(); w.realize(); S = Gdk.SELECTION_CLIPBOARD\n"
            "Gtk.selection_add_target(w, S, Gdk.Atom.intern('x-special/mate-copied-files', False), 0)\n"
            "w.connect('selection-get', lambda _w, d, _i, _t: d.set(d.get_target(), 8, sys.argv[1].encode()))\n"
            "Gtk.selection_owner_set(w, S, 0); GLib.timeout_add_seconds(25, Gtk.main_quit); Gtk.main()\n")
    giver = subprocess.Popen([sys.executable, "-c", GIVE, "cut\nfile://" + away.replace(" ", "%20") + "/from%20files.txt"],
                             env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    started.append(giver)
    time.sleep(1.5)
    key("ctrl+v")
    check(wait(lambda: read(DESK + "/from files.txt") == "files" and not os.listdir(away)),
          "a file cut in Files is moved here", (here(), said()[-2:]))
    stop(giver)

    key("ctrl+shift+n")
    named("New folder", "Photos")
    check(wait(lambda: os.path.isdir(DESK + "/Photos")), "Control+Shift+N makes a folder", here())
    line("Home")
    key("Menu", "w", "t")
    named("New text document", "notes.txt")
    check(wait(lambda: read(DESK + "/notes.txt") == "" and "notes.txt" in here()), "New, Text document makes one", here())
    line("notes")
    key("F2")
    named("Rename", "ideas.txt")
    check(wait(lambda: "ideas.txt" in here() and "notes.txt" not in here()), "F2 renames it", here())

    # ----- shortcuts -----
    with open(os.path.join(WORK, "share", "applications", "space-game.desktop"), "w") as f:
        f.write("[Desktop Entry]\nType=Application\nName=Space Game\nName[de]=Weltraumspiel\nComment=A game\n"
                "Exec=mate-terminal --game\nNoDisplay=false\nOnlyShowIn=Sona;\n")

    def shown():
        return [json.loads(ln[5:]) for ln in read(REPORT).splitlines() if ln.startswith("rows ")][-1]

    def window_named(title):
        wid = wait(lambda: xdo("search", "--onlyvisible", "--name", f"^{title}$"))
        check(wid, f"the window {title} opens")
        if wid:
            xdo("windowfocus", "--sync", wid[-1])
        return wid

    def back():
        time.sleep(0.5)
        xdo("windowfocus", "--sync", window[-1])

    line("Home")
    key("Menu", "w", "s", "p")
    if window_named("Shortcut to a program"):
        xdo("type", "--delay", "30", "space")
        key("Down", "Return")
        back()
    made = read(DESK + "/space-game.desktop")
    check("Name=Space Game" in made and "OnlyShowIn" not in made and "Name[de]" not in made
          and os.access(DESK + "/space-game.desktop", os.X_OK), "a shortcut to a program is made", made)
    check("Space Game, program" in shown(), "and shown by its name", shown())
    line("Space")
    key("F2")
    named("Rename", "My game")
    check("My game, program" in shown() and "space-game.desktop" in here(),
          "F2 on a shortcut changes the name that is shown", (shown(), here()))
    key("Return")
    check(wait(lambda: "mate-terminal --game" in read(STARTED)), "and it still starts the program", read(STARTED))
    if os.path.exists(STARTED):
        os.unlink(STARTED)

    line("Home")
    key("Menu", "w", "s", "w")
    if window_named("Shortcut to a web page"):
        xdo("type", "--delay", "30", "not an address")
        key("Return")
        check(xdo("search", "--onlyvisible", "--name", "^Shortcut to a web page$"),
              "what is no address is not taken")
        key("ctrl+a")
        xdo("type", "--delay", "30", "www.example.com/a?b=1")
        key("Tab")
        xdo("type", "--delay", "30", "News / weather")
        key("Return")
        back()
    made = read(DESK + "/News - weather.desktop")
    check("Type=Link" in made and "URL=https://www.example.com/a?b=1" in made and "Name=News / weather" in made,
          "a shortcut to a web page is made", (made, here()))
    check("News / weather, web page" in shown(), "and shown as one", shown())
    line("News")
    key("Return")
    check(wait(lambda: "web https://www.example.com/a?b=1" in read(STARTED)), "Enter opens it in the browser",
          (read(STARTED), said()[-2:]))
    if os.path.exists(STARTED):
        os.unlink(STARTED)

    far = os.path.join(HOME, "Far away")
    os.makedirs(far)
    with open(os.path.join(far, "recipe.txt"), "w") as f:
        f.write("soup")
    for letter, title, where, name in (("f", "Choose the file", far + "/recipe.txt", "recipe.txt"),
                                       ("d", "Choose the folder", far, "Far away")):
        line("Home")
        key("Menu", "w", "s", letter)
        if window_named(title):
            xdo("type", "--delay", "30", where)     # "/" opens the box for a path
            time.sleep(0.6)
            key("Return")
            time.sleep(0.4)
            if xdo("search", "--onlyvisible", "--name", f"^{title}$"):
                key("Return")
            back()
        link = os.path.join(DESK, name)
        check(os.path.islink(link) and os.readlink(link).rstrip("/") == where, f"{title}: a link to it is made",
              (here(), said()[-2:]))
    check({"recipe.txt, shortcut", "Far away, folder, shortcut"} <= set(shown()), "both are shown as shortcuts", shown())
    line("recipe")
    key("Delete")
    check(wait(lambda: "recipe.txt" not in here()) and read(far + "/recipe.txt") == "soup",
          "a shortcut in the trash leaves the file where it is", here())
    os.unlink(far + "/recipe.txt")
    os.rmdir(far)
    line("Home")
    key("F5")
    check("Far away, shortcut to something that is gone" in shown(), "a shortcut to nothing says so", shown())
    for name in ("Far away", "News - weather.desktop", "space-game.desktop"):
        if os.path.lexists(os.path.join(DESK, name)):
            os.unlink(os.path.join(DESK, name))
    time.sleep(1)

    def rows():
        """The files in the order of the list, as it was last filled."""
        got = [json.loads(ln[5:]) for ln in read(REPORT).splitlines() if ln.startswith("rows ")][-1]
        return [r for r in got if r in ("apple.txt", "Zebra.txt", "music.zip")]
    check(rows() == ["apple.txt", "music.zip", "Zebra.txt"], "sorted by name at first", rows())
    line("Home")
    key("Menu", "b", "d")
    check("Sorted by date, newest first." in said(), "Sort by, Date says so", said()[-2:])
    check(rows() == ["music.zip", "Zebra.txt", "apple.txt"], "and the newest is first", rows())
    check(json.loads(read(HOME + "/.config/sona/desktop.json") or "{}").get("sort") == "date", "and it is kept")
    line("Home")
    key("Menu", "b", "n")

    line("music")
    key("Menu", "x")
    line("apple")
    key("Menu", "z")
    line("Letters")
    key("Menu", "i")
    line("Home")
    key("Menu", "g")
    wait(lambda: read(STARTED).count("\n") >= 4)
    check(read(STARTED).splitlines() == [
        f"engrampa --extract-here {DESK}/music.zip", f"engrampa --add {DESK}/apple (copy).txt",
        f"mate-terminal --working-directory={DESK}/Letters", "sona "],
        "Extract, Compress, Terminal and Sona Manager start as they should", read(STARTED))

    line("Zebra")
    key("alt+Return")
    wid = wait(lambda: xdo("search", "--onlyvisible", "--name", "^Properties$"))
    check(wid, "Alt+Enter shows its properties")
    if wid:
        xdo("windowfocus", "--sync", wid[-1])
        key("ctrl+a", "ctrl+c")
        words = clipboard("UTF8_STRING").stdout
        check("Name: Zebra.txt" in words and "Size: 26 bytes" in words and "Changed: " in words,
              "with its name, size and date", words)
        key("Escape")
    check(started[1].poll() is None, "the Desktop is still running")
finally:
    for p in reversed(started):
        stop(p)

if failures:
    print("\nThe Desktop's own messages:\n" + read(os.path.join(WORK, "log"))[-3000:])
print(f"\n{len(failures)} failed" if failures else "\nall passed")
sys.exit(1 if failures else 0)
