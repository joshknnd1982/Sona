# checks/magic-wormhole-window-test.py: the Magic Wormhole window
# (magic-wormhole-window.nix) opens and stays open, shows the code of a
# file it sends, saves what it receives in the chosen folder, remembers
# that folder, and says so when nothing was received.
#
#     dbus-run-session -- python3 checks/magic-wormhole-window-test.py XVFB SCRIPT PROGRAM XDOTOOL FOLDER
#
# XVFB, XDOTOOL and PROGRAM are programs (PROGRAM the finished
# magic-wormhole-window), SCRIPT its wormhole.py, FOLDER an empty scratch
# folder. Everything runs on a hidden display of its own (Xvfb picks a free
# number), with a HOME and XDG_RUNTIME_DIR of its own, no accessibility
# bus, and a stand-in wormhole that needs no network. flake.nix runs it in
# the build's sandbox (checks.magic-wormhole-window).

import importlib.util
import os
import subprocess
import sys
import time

XVFB, SCRIPT, PROGRAM, XDOTOOL, WORK = sys.argv[1:6]
HOME, RUN, BIN = (os.path.join(WORK, d) for d in ("home", "run", "bin"))
for folder in (HOME, RUN, BIN):
    os.makedirs(folder, exist_ok=True)
os.chmod(RUN, 0o700)
with open(os.path.join(BIN, "wormhole"), "w") as f:
    f.write(f"#!{sys.executable}\n" '''import sys
if sys.argv[1] == "send":
    print("Sending", sys.argv[2])
    print("Wormhole code is: 7-test-words")
elif sys.stdin.readline().strip() == "7-test-words":
    open("got.txt", "w").write("hello")
    print("Received file written to got.txt")
else:
    sys.exit("wrong code")
''')
os.chmod(os.path.join(BIN, "wormhole"), 0o755)

read_end, write_end = os.pipe()
xvfb = subprocess.Popen([XVFB, "-displayfd", str(write_end), "-screen", "0", "1024x768x24",
                         "-nolisten", "tcp"], pass_fds=(write_end,),
                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
os.close(write_end)
os.environ.update({
    "DISPLAY": ":" + os.read(read_end, 16).decode().strip(), "HOME": HOME,
    "XDG_CONFIG_HOME": os.path.join(HOME, ".config"), "XDG_RUNTIME_DIR": RUN,
    "NO_AT_BRIDGE": "1", "GTK_A11Y": "none", "GDK_BACKEND": "x11",
    "PATH": BIN + ":" + os.environ.get("PATH", "")})
os.environ.pop("WAYLAND_DISPLAY", None)
failed = []


def check(what, good):
    print(("ok    " if good else "FAIL  ") + what, flush=True)
    if not good:
        failed.append(what)


program = None
try:
    program = subprocess.Popen([PROGRAM], stdin=subprocess.DEVNULL)
    found = False
    for _ in range(60):
        time.sleep(0.5)
        found = subprocess.run([XDOTOOL, "search", "--onlyvisible", "--name", "^Magic Wormhole"],
                               capture_output=True).returncode == 0
        if found or program.poll() is not None:
            break
    time.sleep(1)
    check("the finished program opens its window and stays open", found and program.poll() is None)
    program.terminate()
    program.wait()

    spec = importlib.util.spec_from_file_location("wormhole_window", SCRIPT)
    w = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(w)
    window = w.WormholeGUI()
    window.show_info = lambda message: None    # its message box waits for a key
    window.show_all()

    def progress():
        b = window.progress_buffer
        return b.get_text(b.get_start_iter(), b.get_end_iter(), False)

    def wait(until):
        end = time.time() + 20
        while time.time() < end and not until():
            w.Gtk.main_iteration_do(False)
            time.sleep(0.01)
        return until()

    window.send_file(os.path.join(HOME, "a.txt"))
    check("sending shows the code", wait(lambda: window.code_display.get_text() == "7-test-words"))
    check("the box with the code has a name for the screen reader",
          window.code_display.get_accessible().get_name() == "Wormhole code")

    folder = os.path.join(HOME, "received")
    window.dir_entry.set_text(folder)
    window.on_save_settings(None)
    window.receive_file("7-test-words")
    check("receiving says where the file is", wait(lambda: "File saved to: " + folder in progress()))
    check("the file is in the chosen folder", os.path.exists(os.path.join(folder, "got.txt")))
    window.receive_file("1-wrong-code")
    check("a wrong code: it says the file was not received",
          wait(lambda: "The file was not received." in progress()))
    check("the chosen folder is remembered", w.WormholeGUI().download_dir == folder)
finally:
    if program and program.poll() is None:
        program.kill()
    xvfb.terminate()
    xvfb.wait()
if failed:
    sys.exit(f"{len(failed)} failed: " + "; ".join(failed))
print("The Magic Wormhole window works.")
