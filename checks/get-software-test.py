# checks/get-software-test.py: Sona Manager's Get Software on NixOS (the app
# store that took the place of All Software, Find New Software and Community
# Programs), in a virtual machine nobody sees, with Linda reading it: it opens
# in its search box, Games lists Sona's picks first and then nixpkgs' games,
# read from this system's own nixpkgs without the internet, a search finds
# programs, Enter opens a window whose words Linda reads, with its buttons,
# and Advanced shows what is installed.
#
#     nix build -L .#sona-get-software-test

import re
import time

LOG = "/home/sona/.local/state/linda/nvda.log"
RESULTS = []


def person(command):
    return "sona-test-as " + "'" + command.replace("'", "'\\''") + "'"


def run(command, timeout=60):
    return machine.succeed(person(command), timeout=timeout)


def key(*keys):
    for k in keys:
        run(f"xdotool key --clearmodifiers {k}")
        time.sleep(0.5)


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


def said(since, pattern, timeout=60):
    deadline = time.time() + timeout
    text = ""
    while time.time() < deadline:
        text = spoken(since)
        if re.search(pattern, text, re.I):
            return text[-400:]
        time.sleep(0.5)
    raise AssertionError(f"Linda did not say {pattern!r}; it said: {text[-600:] or 'nothing'}")


def check(name, fn):
    print(f"=== {name}", flush=True)
    try:
        detail = fn()
        RESULTS.append((name, True))
        print(f"PASS {name}: {detail or ''}", flush=True)
    except Exception as e:  # noqa: BLE001
        shot = f"fail-{len(RESULTS):02d}"
        try:
            machine.screenshot(shot)
        except Exception:  # noqa: BLE001
            pass
        RESULTS.append((name, False))
        print(f"FAIL {name}: {e} [picture {shot}.png]", flush=True)
    time.sleep(1)


start_all()
machine.wait_for_unit("multi-user.target")
machine.wait_for_x()
machine.wait_until_succeeds(person("linda -k"), timeout=240)
machine.wait_for_file("/home/sona/.Xauthority")
machine.succeed("xauth merge /home/sona/.Xauthority")
machine.wait_for_window("Sona tour", timeout=240)
time.sleep(10)
key("Escape")
time.sleep(3)
machine.execute(person("linda --debug-logging") + " >/dev/null 2>&1 &")
machine.wait_until_succeeds(f"grep -q 'Speaking \\[' {LOG}", timeout=120)
time.sleep(8)


def opens_in_search():
    m = mark()
    machine.execute(person("sona gui --tab get-software") + " >/dev/null 2>&1 &")
    machine.wait_for_window("Sona Manager", timeout=120)
    said(m, r"Get Software, search for a program", timeout=90)
    time.sleep(2)
    m = mark()
    key("Tab")
    return said(m, r"Kinds of software.*Recommended", timeout=60)


check("Get Software opens in its search box, and Tab reaches Kinds of software",
      opens_in_search)


def browse_games():
    m = mark()
    # Recommended, Made by the Sona team, Community, Games.
    key("Down", "Down", "Down")
    text = said(m, r"Made by the Sona team.*not checked by the Sona team.*Games", timeout=30)
    m = mark()
    key("Return")
    # The first time, nixpkgs is read from this system's own copy (no internet
    # here) and where each program belongs is worked out.
    deadline = time.time() + 400
    while time.time() < deadline and not re.search(r"\d+ programs", spoken(m)):
        assert not re.search(r"Error", spoken(m)), spoken(m)[-400:]
        time.sleep(2)
    # The first is one of Sona's picks, marked Recommended, read when it gets the keyboard.
    return text[-150:] + " ... " + said(m, r"\d+ programs.*Recommended", timeout=30)[-300:]


check("Down to Games, Enter: how many is said, and the first, a pick of Sona's, is read",
      browse_games)


def search_finds():
    m = mark()
    key("ctrl+f")
    run("xdotool type --delay 60 'supertux'")
    key("Return")
    # The first program found gets the keyboard and is read.
    return said(m, r"\d+ programs?\..*supertux", timeout=180)[-250:]


check("A search: Linda says how many programs, and reads the first", search_finds)


def window_reads():
    m = mark()
    key("Return")
    text = said(m, r"You don't have it.*Install", timeout=60)
    time.sleep(1)
    m = mark()
    key("Tab")
    said(m, r"Try it", timeout=20)
    m = mark()
    key("Tab")
    said(m, r"Close", timeout=20)
    m = mark()
    key("Return")
    said(m, r"supertux", timeout=20)    # and back on the program
    return text


check("Enter on a program: Linda reads what it is and that you don't have it, then "
      "Install, Try it and Close; Close goes back to the program", window_reads)


def show_installed():
    for _ in range(4):
        key("Tab")
    m = mark()
    key("Tab")
    key("shift+Tab")
    said(m, r"Advanced", timeout=20)
    m = mark()
    key("Return")
    said(m, r"What .* needs, and what needs it", timeout=30)
    m = mark()
    key("Down", "Down", "Down")
    said(m, r"Installed: all of it", timeout=30)
    m = mark()
    key("Return")
    return said(m, r"\d+ programs", timeout=120)[-200:]


check("Advanced, Installed: all of it, Enter: Linda says how many", show_installed)


def community_without_internet():
    m = mark()
    key("ctrl+f")
    key("Tab")
    for _ in range(4):
        key("Up")
    key("Down", "Down")
    m = mark()
    key("Return")
    return said(m, r"couldn't be downloaded|doesn't come", timeout=60)[-250:]


check("Community without the internet says why it is empty", community_without_internet)

failed = [n for n, ok in RESULTS if not ok]
print(f"{len(RESULTS) - len(failed)} passed, {len(failed)} failed.", flush=True)
assert not failed, f"failed: {failed}"
