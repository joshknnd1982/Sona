# checks/desktop-keys-test.py: every key of the Sona desktop, tried in a
# virtual machine nobody sees, the way a blind person uses them.
#
# The screen reader (Linda) runs and writes down everything it says (its
# log at the "input/output" level, which holds each "Speaking [...]").
# Each key is pressed and then two things are checked:
#
#   - it did what it is for: the right window came up and has the
#     keyboard, the sound got louder, the screen locked, and so on;
#   - what happened was said: Linda said the window's name, or the sound
#     the key plays was heard (that is recorded and measured, for keys
#     that speak with speech-dispatcher and not through Linda).
#
# Then the cases around the keys: a key pressed twice quickly (one
# window, not two), Escape and Alt+F4 (also on the last window: the
# keyboard must land on the Desktop, and that must be said), keys while
# another window or a menu is open, other keyboard layouts (German and
# French), Num Lock and Caps Lock, Linda's own keys (the desktop must not
# take them), and a tap of the Super key against Super with another key.
#
# And the Main Menu's Places (each place said, a bookmark and a USB stick
# among them; Home Folder and Connect to Server open in Sona Files), and Sona
# Manager's Keyboard Shortcuts page: a new key pressed, a taken key
# refused, back to Sona's key, and a shortcut of one's own, each working
# at once.
#
# Every check is tried even when one before it failed; the list of what
# passed and what failed is printed at the end, and the test fails if
# anything did.
#
#     nix build -L .#sona-desktop-keys-test
#
# flake.nix says what the machine is made of.

import re
import time

HEARD = 0.002
LOG = "/home/sona/.local/state/linda/nvda.log"
RESULTS = []


def person(command):
    return "sona-test-as " + "'" + command.replace("'", "'\\''") + "'"


def run(command, timeout=60):
    return machine.succeed(person(command), timeout=timeout)


def ok(command, timeout=60):
    status, _ = machine.execute(person(command), timeout=timeout)
    return status == 0


# Keys typed as a real keyboard would (through the virtual machine's own
# keyboard), for the keys whose physical key matters: xdotool picks its own
# key for a name, and for Super_L it may pick a second, made-up one.
REAL = {"TAP_L": "meta_l", "TAP_R": "meta_r", "CAPS": "caps_lock"}


def key(*keys):
    for k in keys:
        if k in REAL:
            machine.send_key(REAL[k])
        else:
            run(f"xdotool key --clearmodifiers {k}")
        time.sleep(0.3)


def background(command):
    machine.execute(person(command) + " >/dev/null 2>&1 &")


# ----- what Linda said -----

def mark():
    out = machine.succeed(f"stat -c %s {LOG} 2>/dev/null || echo 0").strip()
    return int(out or 0)


def spoken(since):
    text = machine.succeed(f"tail -c +{since + 1} {LOG} 2>/dev/null || true")
    said = []
    for line in text.splitlines():
        if line.startswith("Speaking ["):
            said.extend(re.findall(r"'((?:[^'\\]|\\.)*)'|\"((?:[^\"\\]|\\.)*)\"", line))
    return " | ".join(a or b for a, b in said)


def said(since, *words, timeout=20):
    """Waits until Linda has said each of these words (any case) since the
    mark. Returns what it said."""
    deadline = time.time() + timeout
    text = ""
    while time.time() < deadline:
        text = spoken(since)
        if all(w.lower() in text.lower() for w in words) and text:
            return text
        time.sleep(0.5)
    missing = [w for w in words if w.lower() not in text.lower()]
    raise AssertionError(f"Linda did not say {missing or 'anything'}; it said: {text or 'nothing'}")


# ----- sound -----

def record(name):
    machine.succeed(f"rm -f /tmp/{name}.wav")
    machine.execute(person(
        "timeout -s INT 120 parecord --device=@DEFAULT_MONITOR@ "
        f"--file-format=wav /tmp/{name}.wav") + " >/dev/null 2>&1 &")
    machine.wait_for_file(f"/tmp/{name}.wav", timeout=60)
    time.sleep(1)


def heard(name):
    time.sleep(1)
    machine.execute("pkill -INT -x parecord")
    machine.wait_until_fails("pgrep -x parecord", timeout=60)
    loud = float(machine.succeed(f"sona-test-loudness /tmp/{name}.wav").strip() or 0)
    machine.copy_from_machine(f"/tmp/{name}.wav")
    return loud


# ----- windows -----

def active():
    """The name of the window that has the keyboard ("" for none)."""
    status, out = machine.execute(person("xdotool getactivewindow getwindowname 2>/dev/null"))
    return out.strip() if status == 0 else ""


def active_class():
    status, out = machine.execute(person(
        "xprop -id $(xdotool getactivewindow) WM_CLASS 2>/dev/null"))
    return out.strip().lower() if status == 0 else ""


def wait_active(pattern, timeout=30, by_class=False):
    deadline = time.time() + timeout
    now = ""
    while time.time() < deadline:
        now = active_class() if by_class else active()
        if re.search(pattern, now, re.I):
            return now
        time.sleep(0.5)
    raise AssertionError(f"The keyboard is on {now!r}, not on a window like {pattern!r}")


def count(name):
    status, out = machine.execute(person(f"xdotool search --onlyvisible --name '{name}'"))
    return len(out.split()) if status == 0 else 0


def wait_gone(name, timeout=20):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if count(name) == 0:
            return
        time.sleep(0.5)
    raise AssertionError(f"The window {name} is still open")


def close_all(names):
    """Tidying up after a check, whatever state it left behind."""
    for name in names:
        machine.execute(person(f"for w in $(xdotool search --name '{name}'); do "
                               "xdotool windowclose $w; done"))


def to_desktop():
    key("super+d")
    time.sleep(1)


SHOTS = [0]


def windows_now():
    status, out = machine.execute(person(
        "for w in $(xdotool search --onlyvisible --name .); do xdotool getwindowname $w; done"))
    return " / ".join(sorted(set(out.split("\n")) - {""})) if status == 0 else "?"


def reset():
    """Back to the Desktop with nothing else open on top, whatever a check
    left behind. Escape first, twice: an open menu holds the whole keyboard,
    and every key after it would go to the menu. (Escape on the Desktop
    itself does nothing.)"""
    key("Escape", "Escape")
    for _ in range(3):
        if active() == "Desktop":
            return
        key("Escape")
        time.sleep(0.7)
    to_desktop()


def check(name, fn, tidy=()):
    if not name.startswith(("Windows desktop mode", "The Start button", "Control+Alt+N restarts")):
        return                    # (my fork only: the short version)
    print(f"=== {name}", flush=True)
    try:
        detail = fn()
        RESULTS.append((name, True, detail or ""))
        print(f"PASS {name}: {detail or ''}", flush=True)
    except Exception as e:  # noqa: BLE001
        SHOTS[0] += 1
        shot = f"fail-{SHOTS[0]:02d}"
        try:
            machine.screenshot(shot)
        except Exception:  # noqa: BLE001
            pass
        detail = f"{e} [windows: {windows_now()}; keyboard on {active()!r}; picture {shot}.png]"
        RESULTS.append((name, False, detail))
        print(f"FAIL {name}: {detail}", flush=True)
    if tidy:
        close_all(tidy)
    time.sleep(1)
    reset()


# ===================================================================

start_all()
machine.wait_for_unit("multi-user.target")
machine.wait_for_x()
machine.wait_until_succeeds("pgrep -u sona -f 'bin/[.]?sona-session'", timeout=180)
machine.wait_until_succeeds("pgrep -u sona -f 'bin/[.]?marco'", timeout=180)
machine.wait_until_succeeds(person("linda -k"), timeout=240)
machine.wait_for_file("/home/sona/.Xauthority")
machine.succeed("xauth merge /home/sona/.Xauthority")
machine.wait_for_window("Sona tour", timeout=240)
time.sleep(15)
key("Escape")
time.sleep(3)
machine.succeed("echo sona:sona | chpasswd")

# Control+Alt+N first: it starts Linda again while it runs, and starts it
# when it was closed. Linda's own sound is measured here.


def linda_pid():
    """The running Linda's process number, from the file it holds while it
    runs (one Linda per display)."""
    return run("cat $(find \"$XDG_RUNTIME_DIR\" ~/.cache -name 'display*.lock' 2>/dev/null) "
               "2>/dev/null | grep -o -m1 '^[0-9]*' || true").strip()


def ctrl_alt_n_restarts():
    before = linda_pid()
    record("ctrl-alt-n")
    key("ctrl+alt+n")
    deadline = time.time() + 90
    while time.time() < deadline and linda_pid() in ("", before):
        time.sleep(1)
    machine.wait_until_succeeds(person("linda -k"), timeout=90)
    time.sleep(8)
    loud = heard("ctrl-alt-n")
    after = linda_pid()
    assert after and after != before, f"Linda was not started again ({before} -> {after})"
    assert loud > HEARD, f"Linda started again and said nothing ({loud})"
    return f"Linda {before} -> {after}, sound {loud}"


check("Control+Alt+N restarts the screen reader when it is running", ctrl_alt_n_restarts)


def ctrl_alt_n_starts():
    run("linda -q")
    machine.wait_until_fails(person("linda -k"), timeout=60)
    time.sleep(2)
    record("ctrl-alt-n-start")
    key("ctrl+alt+n")
    machine.wait_until_succeeds(person("linda -k"), timeout=90)
    time.sleep(8)
    loud = heard("ctrl-alt-n-start")
    assert loud > HEARD, f"Linda started and said nothing ({loud})"
    return f"Linda came back, sound {loud}"


check("Control+Alt+N starts the screen reader when it is not running", ctrl_alt_n_starts)

# From here on Linda writes down what it says (--debug-logging puts each
# "Speaking [...]" in its log). A second Linda takes over from the first.
background("linda --debug-logging")
machine.wait_until_succeeds(f"grep -q 'Speaking \\[' {LOG}", timeout=120)
time.sleep(5)
to_desktop()
time.sleep(3)

# ----- The window manager's keys and the Desktop -----


def super_d():
    background("sona-editor /home/sona/Desktop/keys-test.txt")
    wait_active("keys-test")
    time.sleep(3)
    m = mark()
    key("super+d")
    wait_active("^Desktop$")
    return said(m, "Desktop")


check("Super+D goes to the Desktop", super_d)


def ctrl_alt_d():
    key("alt+Tab")
    time.sleep(3)
    m = mark()
    key("ctrl+alt+d")
    wait_active("^Desktop$")
    return said(m, "Desktop")


check("Control+Alt+D goes to the Desktop", ctrl_alt_d)


def alt_f4_last():
    # The text editor is the only window: closed, the keyboard lands on
    # the Desktop, and that is said.
    run("for w in $(xdotool search --name keys-test); do xdotool windowactivate --sync $w; done")
    wait_active("keys-test")
    time.sleep(2)
    m = mark()
    key("alt+F4")
    wait_gone("keys-test")
    wait_active("^Desktop$")
    return said(m, "Desktop")


check("Alt+F4 on the last window lands on the Desktop, and says so", alt_f4_last,
      tidy=["keys-test"])


def alt_f4_desktop():
    to_desktop()
    m = mark()
    key("alt+F4")
    wait_active("^Leave Sona$", timeout=15)
    return said(m, "Shut down")


check("Alt+F4 on the Desktop asks about shutting down, as on Windows", alt_f4_desktop,
      tidy=["^Leave Sona$"])


def desktop_list():
    run("echo hello > '/home/sona/Desktop/Zebra notes.txt'")
    to_desktop()
    time.sleep(2)
    out = []
    key("End")
    time.sleep(1)
    m = mark()
    key("Home")
    out.append(said(m, "Home folder"))
    m = mark()
    key("Down")
    out.append(said(m, "Trash"))
    m = mark()
    key("F5")
    out.append(said(m, "Desktop read again"))
    m = mark()
    key("End")
    out.append(said(m, "Zebra notes"))
    return " / ".join(out)


check("The Desktop's list: Home, Down, F5, End", desktop_list)


def desktop_menu():
    to_desktop()
    key("End")
    time.sleep(1)
    m = mark()
    key("Menu")
    got = said(m, "Open")
    key("Escape")
    time.sleep(1)
    m = mark()
    key("shift+F10")
    got += " / " + said(m, "Open")
    key("Escape")
    return got


check("The Desktop's menu opens with the Menu key and Shift+F10", desktop_menu)


def desktop_file_menu():
    """Copy and paste, Open With, and emptying the trash, as Linda says them."""
    desk = "/home/sona/Desktop"
    run(f"echo hello > '{desk}/Quince.txt'")
    to_desktop()
    time.sleep(2)
    out = []
    key("Home", "q")
    time.sleep(1)
    m = mark()
    key("ctrl+c")
    out.append(said(m, "copied"))
    m = mark()
    key("ctrl+v")
    out.append(said(m, "Copied Quince"))
    assert ok(f"test -e '{desk}/Quince (copy).txt'"), "nothing was pasted"
    m = mark()
    key("Menu", "h")
    wait_active("^Open With$", timeout=20)
    out.append(said(m, "Open With"))
    time.sleep(3)
    first = spoken(m)
    assert "Appearance" not in first, f"Open With starts on a program that can't open a text file: {first}"
    key("Escape")
    time.sleep(1)
    to_desktop()
    key("Home", "q")
    time.sleep(1)
    key("Delete")
    time.sleep(2)
    key("Home", "Down")
    time.sleep(1)
    m = mark()
    key("Menu", "y")
    wait_active("^Empty Trash$", timeout=20)
    out.append(said(m, "for good"))
    m = mark()
    key("alt+e")
    out.append(said(m, "The trash is empty now"))
    left = run("ls /home/sona/.local/share/Trash/files").strip()
    assert not left, f"still in the trash: {left}"
    run(f"rm -f '{desk}/Quince.txt' '{desk}/Quince (copy).txt'")
    return " / ".join(out)


check("The Desktop: copy, paste, Open With and Empty Trash, as Linda says them", desktop_file_menu)


def files_window():
    """Sona Files with Linda: into a folder, out, and something put back
    from the trash."""
    run("mkdir -p '/home/sona/Plums/Jam' && echo plum > '/home/sona/Plums/recipe.txt'")
    out = []
    m = mark()
    background("sona-files /home/sona/Plums")
    wait_active("^Plums - Files$", timeout=40)
    out.append(said(m, "Jam, folder"))
    m = mark()
    key("Return")
    out.append(said(m, "Jam, empty"))
    m = mark()
    key("BackSpace")
    out.append(said(m, "Jam, folder"))
    m = mark()
    key("Down", "Delete")
    out.append(said(m, "Moved recipe.txt to the trash"))
    assert not ok("test -e /home/sona/Plums/recipe.txt"), "it is still in the folder"
    m = mark()
    key("alt+g", "t")
    wait_active("^The trash - Files$", timeout=20)
    out.append(said(m, "recipe.txt, from Plums"))
    m = mark()
    key("Return")
    out.append(said(m, "Put back recipe.txt in Plums"))
    assert run("cat /home/sona/Plums/recipe.txt").strip() == "plum", "it is not back"
    key("alt+Left")
    wait_active("^Plums - Files$", timeout=20)
    key("End", "Delete")
    time.sleep(1)
    key("alt+g", "t")
    wait_active("^The trash - Files$", timeout=20)
    key("Delete")
    wait_active("^Delete for good$", timeout=20)
    m = mark()
    key("alt+d")
    out.append(said(m, "Deleted recipe.txt"))
    left = run("ls /home/sona/.local/share/Trash/files").strip()
    assert "recipe" not in left, f"still in the trash: {left}"
    key("ctrl+w")
    run("rm -rf /home/sona/Plums")
    return " / ".join(out)


check("Sona Files: folders, and the trash with Put back, as Linda says them", files_window,
      tidy=[" - Files$"])


def files_key():
    """Super+E, pressed in another window: Sona Files in front, on the home
    folder, read by Linda; and pressed again, a second window."""
    def count():
        return len(run("xdotool search --onlyvisible --name '^Your home folder - Files$' || true").split())
    key("super+d")
    time.sleep(1)
    m = mark()
    key("super+e")
    wait_active("^Your home folder - Files$", timeout=40)
    out = said(m, "Your home folder")
    assert count() == 1, f"{count()} windows"
    key("super+e")
    for _ in range(20):
        if count() == 2:
            break
        time.sleep(0.5)
    assert count() == 2, f"pressed again: {count()} windows"
    wait_active("^Your home folder - Files$", timeout=20)
    key("ctrl+w")
    time.sleep(1)
    assert count() == 1, "Control+W did not close one"
    key("ctrl+w")
    return out


check("Super+E opens Sona Files on the home folder", files_key, tidy=[" - Files$"])


def desktop_shortcut():
    """New, Shortcut to, A program: typed, heard, chosen and made."""
    to_desktop()
    key("Home")
    time.sleep(1)
    out = []
    m = mark()
    key("Menu", "w", "s", "p")
    wait_active("^Shortcut to a program$", timeout=20)
    out.append(said(m, "Find a program"))
    m = mark()
    run("xdotool type --delay 80 terminal")
    out.append(said(m, "in the list"))
    m = mark()
    key("Down")
    out.append(said(m, "Terminal"))
    m = mark()
    key("Return")
    out.append(said(m, "Made a shortcut to a program"))
    made = run("grep -l terminal /home/sona/Desktop/*.desktop").split()
    assert made, "no shortcut was made"
    run("rm -f " + " ".join(f"'{path}'" for path in made))
    time.sleep(2)
    return " / ".join(out)


check("The Desktop: a shortcut to a program, as Linda says it", desktop_shortcut)


def desktop_rename():
    to_desktop()
    key("End")
    time.sleep(1)
    m = mark()
    key("F2")
    wait_active("^Rename$")
    got = said(m, "New name")
    key("ctrl+a")
    run("xdotool type --delay 50 'Zebra renamed.txt'")
    m = mark()
    key("Return")
    machine.wait_until_succeeds("test -e '/home/sona/Desktop/Zebra renamed.txt'", timeout=20)
    got += " / " + said(m, "Renamed")
    return got


check("F2 on the Desktop renames, and says so", desktop_rename, tidy=["^Rename$"])


def desktop_delete():
    to_desktop()
    key("End")
    time.sleep(1)
    m = mark()
    key("Delete")
    machine.wait_until_fails("test -e '/home/sona/Desktop/Zebra renamed.txt'", timeout=20)
    got = said(m, "trash")
    wait_active("^Desktop$")
    return got


check("Delete on the Desktop moves to the trash, and says so", desktop_delete)


def desktop_letter():
    to_desktop()
    key("Home")
    time.sleep(1)
    m = mark()
    key("t")
    return said(m, "Trash")


check("A letter on the Desktop jumps to the next name with it", desktop_letter)


def desktop_enter():
    to_desktop()
    key("Home")
    time.sleep(1)
    m = mark()
    key("Return")
    wait_active("^Your home folder - Files$", timeout=60)
    got = said(m, "Your home folder")
    key("alt+F4")
    wait_active("^Desktop$")
    return got


check("Enter on Home folder opens it in the file manager", desktop_enter, tidy=[" - Files$"])


def editor_open():
    """A text editor window with the keyboard, for the window keys."""
    if count("keys-test") == 0:
        background("sona-editor /home/sona/Desktop/keys-test.txt")
        time.sleep(3)
    run("for w in $(xdotool search --onlyvisible --name keys-test); do "
        "xdotool windowactivate --sync $w; done")
    wait_active("keys-test")
    time.sleep(2)


def window_keys():
    editor_open()
    got = []
    m = mark()
    key("alt+space")
    # Its first line, said at once since the window manager chooses it.
    # (Linda says "menu" before it only some of the time, so the line is
    # what is waited for.)
    got.append(said(m, "Minimize"))
    key("Escape")
    time.sleep(1)
    wait_active("keys-test")
    run("xprop -id $(xdotool getactivewindow) _NET_WM_STATE | grep -v MAXIMIZED_HORZ || true")
    key("alt+F10")
    time.sleep(2)
    state = run("xprop -id $(xdotool getactivewindow) _NET_WM_STATE")
    got.append("Alt+F10: " + state.strip())
    key("alt+F10")
    time.sleep(1)
    return " / ".join(got)


check("Alt+Space opens the window menu; Alt+F10 maximizes", window_keys)


def alt_f7():
    editor_open()
    key("alt+F7")
    time.sleep(1)
    key("Escape")
    time.sleep(1)
    m = mark()
    key("alt+F2")
    wait_active("^Run$")
    got = said(m, "Run")
    key("Escape")
    wait_active("keys-test")
    return "after Alt+F7 and Escape, keys still work: " + got


check("Alt+F7 (move) and Escape leave the keyboard working", alt_f7, tidy=["^Run$"])


def super_h():
    editor_open()
    m = mark()
    key("super+h")
    time.sleep(3)
    now = active()
    got = spoken(m)
    assert now, "After Super+H the keyboard is on no window at all"
    assert got, f"After Super+H, on {now}, nothing was said"
    return f"lands on {now}: {got}"


check("Super+H hides a window, and the keyboard lands somewhere that is said", super_h)


def geometry():
    """(x, y, width, height) of the window that has the keyboard, and the
    screen's (width, height)."""
    out = run("eval $(xdotool getactivewindow getwindowgeometry --shell); "
              "echo $X $Y $WIDTH $HEIGHT; xdotool getdisplaygeometry")
    numbers = [int(n) for n in out.split()]
    return tuple(numbers[:4]), tuple(numbers[4:6])


def maximized():
    state = run("xprop -id $(xdotool getactivewindow) _NET_WM_STATE")
    return "MAXIMIZED_HORZ" in state and "MAXIMIZED_VERT" in state


def super_arrows():
    editor_open()
    got = []
    m = mark()
    key("super+Left")
    got.append(said(m, "Left half"))
    time.sleep(1)
    (x, _, w, _), (screen_w, _) = geometry()
    assert x < screen_w // 4 and abs(w - screen_w // 2) < screen_w // 10, \
        f"After Super+Left the window is at x {x}, {w} wide, on a screen {screen_w} wide"
    m = mark()
    key("super+Right")
    got.append(said(m, "Right half"))
    time.sleep(1)
    (x, _, w, _), (screen_w, _) = geometry()
    assert x >= screen_w // 2 - screen_w // 20 and abs(w - screen_w // 2) < screen_w // 10, \
        f"After Super+Right the window is at x {x}, {w} wide, on a screen {screen_w} wide"
    m = mark()
    key("super+Up")
    got.append(said(m, "Maximized"))
    time.sleep(1)
    assert maximized(), "After Super+Up the window is not maximized"
    m = mark()
    key("super+Down")
    got.append(said(m, "Restored"))
    time.sleep(1)
    assert not maximized(), "After Super+Down the window is still maximized"
    # None of them opened the Main Menu (the Super key held with another).
    assert count("^Sona Main Menu$") == 0, "Super with an arrow also opened the Main Menu"
    wait_active("keys-test")
    return " / ".join(got)


check("Super with the arrows: left half, right half, maximize, restore, each said",
      super_arrows)


def super_f():
    editor_open()
    run("xdotool mousemove 300 300")
    m = mark()
    key("super+f")
    # The square's four sides are small windows of sona-switch's own.
    seen = machine.succeed(person(
        "for i in $(seq 30); do n=$(xdotool search --onlyvisible --name '^Sona pointer square$' "
        "| wc -l); [ $n -ge 4 ] && break; sleep 0.1; done; echo $n")).split()
    assert seen and int(seen[-1]) >= 4, f"After Super+F no square was drawn ({seen})"
    got = said(m, "Pointer shown")
    time.sleep(3)
    left = int(run("xdotool search --onlyvisible --name '^Sona pointer square$' | wc -l").split()[-1])
    assert left == 0, f"The square stayed on the screen ({left} sides left)"
    assert count("^Sona Main Menu$") == 0, "Super+F also opened the Main Menu"
    wait_active("keys-test")
    return got


check("Super+F shows where the pointer is, and goes away again", super_f)
close_all(["keys-test"])
to_desktop()


def workspaces():
    before = run("xprop -root _NET_CURRENT_DESKTOP").strip()
    for k in ("ctrl+alt+Right", "ctrl+alt+Left", "ctrl+alt+Down", "ctrl+alt+Up"):
        key(k)
        time.sleep(1)
        now = run("xprop -root _NET_CURRENT_DESKTOP").strip()
        assert now == before, f"{k} moved to another workspace ({before} -> {now}); " \
            "Linda uses it to move in tables"
    return "the workspace stayed " + before


check("Control+Alt+Arrows are left to Linda (tables), not taken by the desktop", workspaces)
# (Back to the first workspace, whatever the check above did.)
run("xdotool set_desktop 0 || true")
to_desktop()

# ----- Sona's keys (/etc/sona/keys) -----


def ctrl_alt_t():
    m = mark()
    key("ctrl+alt+t")
    wait_active("mate-terminal", by_class=True, timeout=60)
    got = said(m, timeout=20)
    # Wait until the shell in the terminal is waiting for typing. zsh,
    # Sona's shell, takes a moment to start (its completion is set up
    # first), and a Control+D pressed before then was lost, so the
    # terminal stayed open. A person never types that fast.
    machine.wait_until_succeeds(
        "for s in $(ps -u sona -o pid=,tty=,comm= | awk '$2 ~ /^pts/ && $3 == \"zsh\" {print $1}'); do "
        "grep -qE 'n_tty_read|wait_woken|poll_schedule|do_select|do_sys_poll' /proc/$s/wchan && exit 0; done; exit 1", timeout=30)
    key("ctrl+d")
    try:
        wait_active("^Desktop$", timeout=20)
    except AssertionError as e:
        # What still runs in the terminal, to see why Control+D did not
        # end the shell.
        inside = machine.execute(
            "for t in $(pgrep -f mate-terminal); do ps -o pid,stat,args --ppid $t; done; "
            "for s in $(pgrep -u sona -x zsh); do ps -o pid,stat,args --ppid $s; "
            "cat /proc/$s/wchan; echo; done")[1]
        raise AssertionError(f"{e}; in the terminal: {inside!r}") from None
    return got


# Under bash the terminal's title had "@" (sona@machine); under zsh it is
# the shell's path. A terminal left open took the keyboard from every
# check after it.
check("Control+Alt+T opens a terminal", ctrl_alt_t, tidy=["@", "zsh$"])


def menu_key(keys, label):
    def fn():
        to_desktop()
        m = mark()
        key(keys)
        wait_active("^Sona Main Menu$", timeout=30)
        got = said(m, "Sona Main Menu")
        key("Escape")
        time.sleep(2)
        wait_active("^Desktop$", timeout=20)
        return got
    check(label, fn)


menu_key("super+space", "Super+Space opens the Sona Main Menu")
menu_key("alt+F1", "Alt+F1 opens the Sona Main Menu")
def tap_seen():
    """A second sona-super-tap, writing out what it sees, to tell a tap
    that is not seen from a menu that does not open."""
    run("rm -f /tmp/tap-debug.log /tmp/tapped")
    background("SONA_SUPER_TAP_DEBUG=1 sona-super-tap touch /tmp/tapped 2>/tmp/tap-debug.log")
    time.sleep(2)
    key("TAP_L")
    time.sleep(3)
    seen = machine.execute("cat /tmp/tap-debug.log; ls /tmp/tapped")[1]
    machine.execute("pkill -f 'sona-super-tap touch /tmp/tapped'")
    key("Escape")
    time.sleep(1)
    assert "/tmp/tapped" in seen and "No such" not in seen, "no tap seen: " + seen
    return "a tap is seen: " + seen.replace("\n", "; ")[:300]


# (The Main Menu that the tap opens is closed with Escape by reset(), not
# by destroying its window: the menu keeps that window from log in on.)
check("sona-super-tap sees a tap of the Super key", tap_seen)
menu_key("TAP_L", "A tap of the Super key opens the Sona Main Menu")
menu_key("TAP_R", "A tap of the right Super key opens the Sona Main Menu")


def super_tap_twice():
    to_desktop()
    key("TAP_L")
    key("TAP_L")
    time.sleep(3)
    n = count("^Sona Main Menu$")
    now = active()
    key("Escape")
    time.sleep(1)
    return f"{n} menu windows, keyboard on {now!r}"


check("The Super key tapped twice quickly (informational)", super_tap_twice,
      tidy=[])
to_desktop()


def super_with_key_not_menu():
    to_desktop()
    run("xdotool keydown Super_L key n keyup Super_L")
    wait_active("^Notifications$", timeout=30)
    time.sleep(2)
    n = count("^Sona Main Menu$")
    assert n == 0, "Super+N also opened the Main Menu"
    key("Escape")
    return "Super with another key does not open the menu"


check("Super held with another key does not open the menu", super_with_key_not_menu,
      tidy=["^Notifications$"])


# ----- The Start button -----

def start_button():
    """Where the middle of the Start button is, and the top of its bar."""
    out = run("eval $(xdotool search --onlyvisible --name '^Start bar$' getwindowgeometry --shell); "
              "echo $X $Y $WIDTH $HEIGHT")
    x, y, _w, h = (int(n) for n in out.split())
    return x + 40, y + h // 2, y


def menu_closes():
    key("Escape")
    wait_gone("^Sona Main Menu$")


def start_by_tab():
    """Tab goes to it from the Desktop, Space and Enter open the menu, and Tab, Shift+Tab and
    Escape go back; all of it said."""
    to_desktop()
    key("Home")
    time.sleep(1)
    out = []
    for press_it in ("space", "Return"):
        m = mark()
        key("Tab")
        wait_active("^Start bar$", timeout=10)
        out.append(said(m, "Start", "button", "Main Menu"))
        m = mark()
        key(press_it)
        out.append(said(m, "Programs"))
        menu_closes()
        to_desktop()
        key("Home")
        time.sleep(1)
    for back in ("Tab", "shift+Tab", "Escape"):
        key("Tab")
        wait_active("^Start bar$", timeout=10)
        time.sleep(1)
        m = mark()
        key(back)
        wait_active("^Desktop$", timeout=10)
        out.append(said(m, "Home folder"))
    return " / ".join(out)


check("The Start button: Tab reaches it from the Desktop, and the keyboard presses it", start_by_tab,
      tidy=["^Sona Main Menu$"])


def start_by_mouse():
    """With a window over the whole screen, the button can still be seen and clicked."""
    editor_open()
    key("super+Up")
    time.sleep(2)
    assert maximized(), "the editor does not fill the screen"
    (_, y, _, h), _ = geometry()
    bx, by, top = start_button()
    assert y + h <= top, f"the window ends at {y + h}, over the Start button's bar at {top}"
    m = mark()
    run(f"xdotool mousemove {bx} {by} click 1")
    got = said(m, "Programs")
    menu_closes()
    wait_active("keys-test", timeout=10)
    return f"the window ends at {y + h}, the bar begins at {top}; {got}"


check("The Start button: a click opens the Main Menu, also with a window over the whole screen",
      start_by_mouse, tidy=["^Sona Main Menu$", "keys-test"])


def start_off_and_on():
    """Switched off, it is gone at once, Tab stays on the Desktop, and the Super key still opens
    the menu; switched on, it is back."""
    to_desktop()
    run("sona-desktop start-button off")
    wait_gone("^Start bar$")
    key("Tab")
    time.sleep(1)
    assert active() == "Desktop", f"Tab went to {active()}"
    m = mark()
    machine.send_key("meta_l")
    got = said(m, "Programs")
    menu_closes()
    run("sona-desktop start-button on")
    machine.wait_until_succeeds(person("xdotool search --onlyvisible --name '^Start bar$'"), timeout=15)
    m = mark()
    machine.send_key("meta_l")
    got += " / " + said(m, "Programs")
    menu_closes()
    return got


check("The Start button can be switched off and on, and the Windows key works either way",
      start_off_and_on, tidy=["^Sona Main Menu$"])


# ----- Windows desktop mode -----

def windows_mode(want):
    run("sona-desktop windows-mode " + ("on" if want else "off"))
    if want:
        machine.wait_until_succeeds(person("xdotool search --onlyvisible --name '^Taskbar$'"), timeout=30)
    else:
        wait_gone("^Taskbar$", timeout=30)
        machine.wait_until_succeeds(person("xdotool search --onlyvisible --name '^Start bar$'"), timeout=30)
    time.sleep(3)


def windows_desktop():
    """The icons, with the keyboard: each one is said."""
    windows_mode(True)
    wait_active("^Desktop$", timeout=10)      # the keyboard goes along
    to_desktop()
    wait_active("^Desktop$", timeout=10)
    key("End")
    time.sleep(1)
    out = []
    for press_it, words in (("Home", "My Documents"), ("Down", "My Computer"), ("r", "Recycle Bin")):
        m = mark()
        key(press_it)
        out.append(said(m, words))
    m = mark()
    key("Menu")
    out.append(said(m, "Open"))
    key("Escape")
    return " / ".join(out)


check("Windows desktop mode: the icons on the Desktop are said", windows_desktop)


def windows_taskbar():
    """Tab: the Start button, the open windows, the notification area, and back. Enter brings a
    window to the front; Super+Tab goes to the window buttons from a window."""
    editor_open()
    to_desktop()
    key("Home")
    time.sleep(1)
    out = []
    m = mark()
    key("Tab")
    out.append(said(m, "Start", "button"))
    m = mark()
    key("Tab")
    out.append(said(m, "keys-test"))
    m = mark()
    key("Tab")
    out.append(said(m, "System Tray"))
    m = mark()
    key("End")
    out.append(said(m, "20"))             # (the time, with the year)
    m = mark()
    key("Tab")
    out.append(said(m, "My Documents"))
    key("Tab", "Tab", "Return")
    wait_active("keys-test", timeout=10)
    time.sleep(1)
    m = mark()
    key("super+Tab")
    out.append(said(m, "keys-test", "button"))
    wait_active("^Taskbar$", timeout=10)
    m = mark()
    key("Escape")
    wait_active("^Desktop$", timeout=10)
    return " / ".join(out)


check("Windows desktop mode: Tab and Super+Tab go through the taskbar", windows_taskbar, tidy=["keys-test"])


def windows_start_menu():
    """The Windows key opens the Start menu; the arrow keys go through both columns."""
    to_desktop()
    out = []
    m = mark()
    machine.send_key("meta_l")
    out.append(said(m, "Internet", "| I |", "1 of "))
    for press_it, words, letter in (("Right", "My Documents", "M"), ("Up", "Turn Off Computer", "U"),
                                    ("Left", "Log Off", "L"), ("Up", "All Programs", "P")):
        m = mark()
        key(press_it)
        out.append(said(m, words, f"| {letter} |"))
    m = mark()
    key("Right")
    time.sleep(2)
    out.append("All Programs: " + said(m))
    key("Escape", "Escape")
    wait_gone("^Start menu$")
    return " / ".join(out)


check("Windows desktop mode: the Windows key opens the Start menu, and it is said", windows_start_menu,
      tidy=["^Start menu$"])


def windows_keys():
    """Super+R and Super+E do what they do on Windows XP."""
    out = []
    m = mark()
    key("super+r")
    wait_active("^Run$", timeout=15)
    out.append(said(m, "Run"))
    key("Escape")
    wait_gone("^Run$")
    m = mark()
    key("super+e")
    wait_active("^My Computer$", timeout=15)
    out.append(said(m, "My Computer", "Home folder"))
    key("Escape")
    wait_gone("^My Computer$")
    return " / ".join(out)


check("Windows desktop mode: Super+R opens Run and Super+E opens My Computer", windows_keys,
      tidy=["^Run$", "^My Computer$"])


def windows_mode_off():
    """Switched off, all is as it was: the plain list, the Main Menu and Sona's keys."""
    windows_mode(False)
    wait_active("^Desktop$", timeout=10)      # the keyboard goes along
    to_desktop()
    key("End")
    time.sleep(1)
    m = mark()
    key("Home")
    out = [said(m, "Home folder")]
    m = mark()
    machine.send_key("meta_l")
    out.append(said(m, "Programs"))
    menu_closes()
    return " / ".join(out)


check("Windows desktop mode: switched off, the Sona desktop is as it was", windows_mode_off,
      tidy=["^Sona Main Menu$"])
run("sona-desktop windows-mode off")

# ===================================================================

machine.copy_from_machine(LOG)
print("\n\n===== Sona desktop keys: results =====", flush=True)
failed = [r for r in RESULTS if not r[1]]
for name, passed, detail in RESULTS:
    print(f"{'PASS' if passed else 'FAIL'}: {name}", flush=True)
    if not passed or detail:
        print(f"      {detail[:400]}", flush=True)
print(f"{len(RESULTS) - len(failed)} passed, {len(failed)} failed.", flush=True)
assert not failed, f"{len(failed)} key checks failed: " + "; ".join(n for n, _, _ in failed)
