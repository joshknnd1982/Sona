# checks/claude-desktop-test.py: Claude Desktop (claude-desktop.nix, for those
# who add it) by keyboard, in a virtual machine nobody sees, while Linda runs.
#
# Every Sona computer had this app from December 4 to 6, 2026. It was taken
# out, because it was unstable and buggy with a screen reader. So each key is
# typed on the machine's own keyboard here (kernel, X server, Linda, app), and
# what Linda spoke is looked for in Linda's log ("Speaking [...]"). At the end
# there must be no crash, and Linda must still be the one from the beginning.
#
#     nix build -L .#sona-claude-desktop-test
#
# What it can't see: the app gets its pages from claude.ai, and a build has no
# internet. So this has the app's own page that says so, its menu, its window
# and its keyring, and nothing of Chat or Claude Code, which come after signing
# in. Run outside of a build (LESSONS.md, "To try a changed test script
# without rebuilding the machine") it has the internet, and goes on to the
# page to sign in. Nobody signs in, and nothing is sent.
#
# Every step is tried even when one before it failed; the list of what
# passed and what failed is printed at the end, and the test fails if
# anything did.

import datetime
import re
import time

LOG = "/home/sona/.local/state/linda/nvda.log"
APP_LOG = "/home/sona/.config/Claude/logs/main.log"
APP = "lib/claude-desktop/claude-desktop"      # what all its processes have in their command
RESULTS = []


def secs(n):
    return datetime.timedelta(seconds=n)


def person(command):
    return "sona-test-as " + "'" + command.replace("'", "'\\''") + "'"


def background(command):
    machine.execute(person(command) + " >/dev/null 2>&1 &")


def answer(command):
    return machine.execute(command + " || true")[1].strip()


def press(*keys, pause=0.6):
    for k in keys:
        machine.send_key(k, log=False)
        time.sleep(pause)


def spoken(start):
    said = []
    for line in answer(f"tail -c +{start + 1} {LOG}").splitlines():
        if line.startswith("Speaking ["):
            said.extend(re.findall(r"'((?:[^'\\]|\\.)*)'|\"((?:[^\"\\]|\\.)*)\"", line))
    return " | ".join(a or b for a, b in said if not re.fullmatch(r"[a-z]{2,3}_[A-Z]{2}", a or b))


def result(name, good, detail):
    RESULTS.append((name, good, detail))
    print(f"{'PASS' if good else 'FAIL'} {name}: {detail}", flush=True)
    if not good:
        try:
            machine.screenshot(f"fail-{sum(not g for _, g, _ in RESULTS):02d}")
        except Exception:  # noqa: BLE001
            pass


def step(name, do, *wanted, timeout=15):
    """Does something (keys, or a function), and Linda must speak each of
    the wanted words after it (any case)."""
    start = int(answer(f"stat -c %s {LOG}") or 0)
    press(*do) if isinstance(do, (tuple, list)) else do()
    deadline = time.time() + timeout
    while True:
        said = spoken(start)
        missing = [w for w in wanted if w.lower() not in said.lower()]
        if not missing or time.time() > deadline:
            break
        time.sleep(0.4)
    result(name, not missing, (f"Linda did not say {', '.join(map(repr, missing))}. " if missing else "")
           + f"Linda: {said[:300] or 'nothing'}")


def windows():
    return answer(person("xdotool search --onlyvisible --class claude getwindowname %@"))


def main_process():
    """The app's first process, and how many it has."""
    return answer(f"pgrep -o -u sona -f {APP}"), int(answer(f"pgrep -c -u sona -f {APP}") or 0)


def from_the_menu():
    background("gtk-launch com.anthropic.Claude")


# The app gives the web browser it opens a shorter search path than the menu
# has. A menu entry whose program is not in one of these folders does not
# count for that browser, and then signing in never comes back to the app.
BROWSER_PATH = ("/usr/bin:/bin:/usr/sbin:/sbin:/snap/bin:"
                "/run/current-system/sw/bin:/run/current-system/profile/bin")


def from_the_browser():
    """A link of the app's own, as the web browser that the app opened hands
    it over. After signing in with Google, such a link leads back to the app."""
    background(f"env PATH={BROWSER_PATH} xdg-open claude://claude.ai/new")


# ===================================================================

start_all()
machine.wait_for_unit("multi-user.target")
machine.wait_for_x()
machine.wait_until_succeeds("pgrep -u sona -f 'bin/[.]?sona-session'", timeout=secs(180))
machine.wait_until_succeeds("pgrep -u sona -f 'bin/[.]?marco'", timeout=secs(180))
machine.wait_until_succeeds(person("linda -k"), timeout=secs(240))
machine.wait_for_file("/home/sona/.Xauthority")
machine.succeed("xauth merge /home/sona/.Xauthority")
machine.wait_for_window("Sona tour", timeout=secs(240))
time.sleep(12)
press("esc")
time.sleep(3)

# Linda writes down what it says (--debug-logging). A second Linda takes over
# from a first (inside this machine only).
background("linda --debug-logging")
machine.wait_until_succeeds(f"grep -q 'Speaking \\[' {LOG}", timeout=secs(120))
time.sleep(5)
linda = answer("pgrep -o -u sona -f 'debug-logging'")
online = "claude.ai" in answer("getent hosts claude.ai")
print("With the internet" if online else "Without the internet", flush=True)

# The first page.
if online:
    step("It opens from the menu, and Linda reads its first page", from_the_menu,
         "Claude", "The fastest way to talk with Claude", "Get started", "button", timeout=60)
    step("Get started: the page to sign in", ["tab", "ret"], "Sign In", "heading", timeout=40)
    step("Tab: signing in with Google", ["tab"], "Continue with Google", "button")
    step("Tab: the box for the email address", ["tab"], "Email", "edit", "Enter your email")
    step("What is typed there is heard", ["h", "e", "l", "l", "o"], "h", "e", "l", "o")
    step("The line is read again", ["insert-up"], "hello")
    step("It can be emptied", ["ctrl-a", "delete"], "hello selected", "selection removed")
    step("Escape and H: by headings, as on a web page", ["esc", "ctrl-home", "h", "shift-h"], "heading", "Sign In")
else:
    step("It opens from the menu, and Linda reads that there is no connection", from_the_menu,
         "Claude", "Couldn't connect to Claude", "Check your network connection", "Reload", timeout=60)
    step("Tab: its button", ["tab"], "Reload", "button")
    step("Linda+B reads the whole window", ["insert-b"], "Couldn't connect to Claude", "Menu", "button")
    step("Control+Home and Down: line by line, as on a web page", ["ctrl-home", "down", "down"], "heading",
         "Couldn't connect to Claude")

# The menu.
step("F10: the menu", ["f10"], "File", "subMenu")
step("Right: what is in it", ["right"], "New Chat")
step("Down: Settings, with its key", ["down", "down", "down"], "Settings", "Ctrl+Comma")
step("Escape: back in the window", ["esc", "esc"], "Claude", "document")

# The window goes and comes back; the app stays.
first, _ = main_process()
step("Alt+F4: the desktop", ["alt-f4"], "Desktop")
time.sleep(2)
result("The window is gone, and the app stays ready", not windows() and main_process()[0] == first,
       f"windows: {windows() or 'none'}; process {first}, now {main_process()[0]}")
for way, do in (("From the menu again", from_the_menu), ("From the web browser, by a link", from_the_browser)):
    step(f"{way}: the window is back", do, "Claude", "document", timeout=30)
    result("It is the same app, not a second one", main_process()[0] == first and windows() == "Claude",
           f"windows: {windows() or 'none'}; process {first}, now {main_process()[0]}")
    if do == from_the_menu:
        press("alt-f4")
        time.sleep(3)

# It stays that way: for a minute more, with keys now and then.
silent = 0
for _ in range(4):
    time.sleep(8)
    for _ in range(6):
        start = int(answer(f"stat -c %s {LOG}") or 0)
        press("tab", pause=1.2)
        silent += not spoken(start)
result("For a minute more, Linda answers each Tab", not silent, f"{silent} of 24 were silent")
result("Nothing crashed", main_process()[0] == first and "No coredumps" in answer("coredumpctl list --no-pager 2>&1"),
       answer("coredumpctl list --no-pager 2>&1 | tail -5"))

# The app says it in its log when it finds no keyring: then a person would
# have to sign in again each time, and what it keeps would not be locked.
unlocked = answer(f"grep -F 'session will not persist' {APP_LOG}")
result("The sign-in is kept in the keyring", not unlocked and "Starting app" in answer(f"cat {APP_LOG}"),
       unlocked[:300] or "no complaint in the app's log")

step("Control+Q: the desktop", ["ctrl-q"], "Desktop")
time.sleep(4)
result("Nothing of the app is left", main_process()[1] == 0, f"{main_process()[1]} processes")
result("Linda is the one from the beginning", linda and answer("pgrep -o -u sona -f 'debug-logging'") == linda, linda)
step("And it speaks", ["insert-t"], "Desktop")

machine.copy_from_machine(LOG)
machine.copy_from_machine(APP_LOG)

print("\n===== Claude Desktop with Linda =====")
for name, good, detail in RESULTS:
    print(("PASS " if good else "FAIL ") + name + (f": {detail}" if detail else ""))
failed = [name for name, good, _ in RESULTS if not good]
print(f"{len(RESULTS) - len(failed)} passed, {len(failed)} failed")
if failed:
    raise Exception("Failed: " + "; ".join(failed))
