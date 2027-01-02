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


def editor_open():
    """A text editor window with the keyboard, for the window keys."""
    if count("keys-test") == 0:
        background("sona-editor /home/sona/Desktop/keys-test.txt")
        time.sleep(3)
    run("for w in $(xdotool search --onlyvisible --name keys-test); do "
        "xdotool windowactivate --sync $w; done")
    wait_active("keys-test")
    time.sleep(2)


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


def volume_level():
    out = run("pactl get-sink-volume @DEFAULT_SINK@")
    found = re.search(r"(\d+)%", out)
    assert found, f"no volume in: {out}"
    return int(found.group(1))


def volume_keys():
    run("pactl set-sink-volume @DEFAULT_SINK@ 50%")
    run("dconf write /org/sona/desktop/sound/event-sounds true")
    time.sleep(1)
    record("volume")
    key("XF86AudioLowerVolume")
    time.sleep(2)
    low = volume_level()
    key("XF86AudioRaiseVolume")
    key("XF86AudioRaiseVolume")
    time.sleep(2)
    high = volume_level()
    loud = heard("volume")
    assert low == 45 and high == 55, f"volume went 50 -> {low} -> {high}"
    assert loud > HEARD, f"the volume keys made no sound ({loud})"
    key("XF86AudioMute")
    time.sleep(1)
    muted = run("pactl get-sink-mute @DEFAULT_SINK@").strip()
    key("XF86AudioMute")
    time.sleep(1)
    unmuted = run("pactl get-sink-mute @DEFAULT_SINK@").strip()
    assert "yes" in muted and "no" in unmuted, f"{muted} / {unmuted}"
    return f"50 -> {low} -> {high}, sound {loud}; mute {muted}, {unmuted}"


# ----- my fork only: how often -----

def count_it(name, fn, times, when):
    good = 0
    for n in range(times):
        began = time.time()
        try:
            fn()
            good += 1
            got = "ok"
        except Exception as e:  # noqa: BLE001
            got = f"FAILED: {e}"
        print(f"COUNT {name}, {when} {n}: {got[:200]} ({time.time() - began:.1f} s)", flush=True)
        reset()
        close_all(["^Run$"])
    print(f"COUNT result: {name}: {good} of {times}, {when}", flush=True)


def mute_takes(times):
    """How long it takes until the mute key has done its work."""
    took = []
    for n in range(times):
        want = "no" if n % 2 else "yes"
        key("XF86AudioMute")
        began = time.time()
        while want not in run("pactl get-sink-mute @DEFAULT_SINK@") and time.time() - began < 15:
            time.sleep(0.1)
        took.append(round(time.time() - began, 1))
        time.sleep(1)
    print(f"COUNT result: seconds until the mute key had worked: {took}", flush=True)


def all_three(when, times):
    count_it("volume keys", volume_keys, times, when)
    count_it("Alt+F7", alt_f7, times, when)
    count_it("Control+Alt+N starts", ctrl_alt_n_starts, times - 2, when)
    # Linda writes down what she says only when she is started like this.
    machine.succeed(f"rm -f {LOG}")
    background("linda --debug-logging")
    machine.wait_until_succeeds(f"grep -qF 'Speaking [' {LOG}", timeout=120)
    time.sleep(5)
    to_desktop()
    reset()
    mute_takes(4)


all_three("at first", 4)
if False:
    run("sona-desktop windows-mode on")
    time.sleep(8)
    run("sona-desktop windows-mode off")
    time.sleep(8)
# The load has a group of its own, with three times the share of the person's programs.
machine.succeed("systemctl set-property --runtime slow.slice CPUWeight=300")
machine.succeed("systemd-run --unit=slow --slice=slow.slice --setenv=PATH=/run/current-system/sw/bin "
                "/run/current-system/sw/bin/bash -c "
                "'for i in $(seq 1 $(( $(nproc) * 4 ))); do while :; do :; done & done; wait'")
time.sleep(20)
print("COUNT result: load of the computer: " + machine.succeed("cat /proc/loadavg; pgrep -c bash").replace("\n", " "), flush=True)
all_three("on a computer made slow", 10)
