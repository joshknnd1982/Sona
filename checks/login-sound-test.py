# checks/login-sound-test.py: the log in sound (sona-sounds login) is heard
# at every login, also when it comes before the sound system is ready.
#
#     python3 checks/login-sound-test.py [FOLDER]
#
# FOLDER is Sona's source (the default: the folder above this one).
#
# At login the sound system is still starting. On December 30, 2026 the log
# in sound was missing on a quick computer, two starts in a row: there was no
# output to play on yet, and the player gave up ("Stream error: No such
# entity") about a quarter of a second before there was one.
#
# 1. With a stand-in for the player, which fails as often as it is told to:
#    - the log in sound is tried again until it plays, and plays once;
#    - also when the first try waits for long before it fails, as on a slow
#      computer (on that quick one it waited more than a second);
#    - it is given up in the end, so that nothing runs for ever;
#    - only what the sound system did not take is tried again: a sound that
#      was cut off (somebody stopped the player or ended its sound in a mixer,
#      or the sound system stopped) is not played again from the beginning;
#    - other sounds are not tried again: the sound for a USB stick must not
#      come seconds later, nor the log out sound hold up the log out;
#    - Event sounds off, or the log in sound switched off: not one try;
#    - its caption is shown once, however many tries it takes.
# 2. With the real player, in a private PipeWire that has no output at first:
#    - the player gives up as it did on that computer;
#    - an output that comes a second later gets the log in sound, once;
#    - refused in the sound manager's other way (its link to an output that has
#      just gone fails), it is tried again;
#    - ended in the middle, as in a mixer, and with the sound system stopped in
#      the middle, it is not played again. The program tells these apart by the
#      player's words, and new versions may change them.
#    Never the person's own sound: where a computer has sound cards
#    (/dev/snd), bwrap hides them from the test.
#
# Needs on PATH: pipewire, pipewire-pulse, pw-cli, wireplumber, wpexec, pactl,
# paplay, parecord and dbus-run-session.

import array
import contextlib
import importlib.machinery
import importlib.util
import io
import json
import math
import os
import shutil
import signal
import struct
import subprocess
import sys
import tempfile
import time
import wave

RATE = 48000
SECONDS = 3		# how long the made-up log in sound is
NEEDED = ("pipewire", "pipewire-pulse", "pw-cli", "wireplumber", "wpexec", "pactl", "paplay",
          "parecord", "dbus-run-session")
REFUSED = "Stream error: No such entity"
NOWHERE = 0xffffffff		# the output of a sound that has none yet
# What WirePlumber does when its link fails (scripts/linking/link-target.lua).
LINK_FAILS = """
om = ObjectManager { Interest { type = "client" }, Interest { type = "node",
  Constraint { "application.name", "=", "paplay" } } }
om:connect ("installed", function (om)
  local node = om:lookup { type = "node" }
  local client = om:lookup { type = "client",
    Constraint { "bound-id", "=", node.properties ["client.id"], type = "gobject" } }
  client:send_error (node ["bound-id"], -32, "link failed")
  Core.sync (function () Core.quit () end)
end)
om:activate ()
"""
failed = 0


def check(what, ok, more=""):
    global failed
    if ok:
        print(f"ok   {what}", flush=True)
    else:
        failed += 1
        print(f"FAIL {what}{': ' + str(more) if more != '' else ''}", flush=True)


def write(path, text, mode=0o644):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        f.write(text)
    os.chmod(path, mode)
    return path


def lines(path):
    try:
        with open(path) as f:
            return f.read().splitlines()
    except FileNotFoundError:
        return []


def tone(path, seconds):
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(b"".join(struct.pack("<h", int(9000 * math.sin(2 * math.pi * 440 * i / RATE)))
                               for i in range(RATE * seconds)))


def sound_pack(scratch):
    """A scratch sound pack whose sounds are a tone. Returns the folder for
    XDG_DATA_DIRS and a stand-in for dconf that says it is the one chosen."""
    share = os.path.join(scratch, "share")
    pack = os.path.join(share, "sounds", "testpack")
    write(os.path.join(pack, "index.theme"),
          "[Sound Theme]\nName=Test pack\nDirectories=stereo\n")
    os.makedirs(os.path.join(pack, "stereo"))
    for event in ("desktop-login", "desktop-logout", "device-added"):
        tone(os.path.join(pack, "stereo", event + ".wav"), SECONDS)
    dconf = write(os.path.join(scratch, "bin", "dconf"),
                  "#!/bin/sh\ncase \"$2\" in\n"
                  "  */event-sounds) echo \"$TEST_EVENT_SOUNDS\" ;;\n"
                  "  */theme-name) echo \"'testpack'\" ;;\nesac\n", 0o755)
    return share, dconf


# ---------- 1. with a stand-in for the player ----------

def with_a_stand_in(root, scratch):
    share, dconf = sound_pack(scratch)
    home = os.path.join(scratch, "home")
    tries, played, shown, fails, waits, says = (
        os.path.join(scratch, name) for name in ("tries", "played", "shown", "fails", "waits", "says"))
    # Fails as many times as the file "fails" says, each time after the
    # seconds in the file "waits", with the words in the file "says", as the
    # real one does without an output. Like the real one it says them in the
    # person's language, unless it is asked for English (LC_ALL=C).
    # "stopped" in the file "waits": it is ended from outside instead.
    player = write(os.path.join(scratch, "bin", "player"),
                   f"#!/bin/sh\necho \"$1\" >> '{tries}'\n"
                   f"if [ \"$(wc -l < '{tries}')\" -le \"$(cat '{fails}')\" ]; then\n"
                   f"  [ \"$(cat '{waits}')\" = stopped ] && kill -KILL $$\n"
                   f"  sleep \"$(cat '{waits}')\"\n"
                   f"  if [ \"$LC_ALL\" = C ]; then cat '{says}' >&2; else echo Fehler >&2; fi\n"
                   "  exit 1\nfi\n"
                   f"echo \"$1\" >> '{played}'\n", 0o755)
    notify = write(os.path.join(scratch, "bin", "notify-send"),
                   f"#!/bin/sh\necho \"$*\" >> '{shown}'\n", 0o755)
    for name in [n for n in os.environ if n.startswith(("XDG_", "SONA_"))]:
        del os.environ[name]
    os.environ.update(HOME=home, XDG_DATA_HOME=os.path.join(home, ".local", "share"),
                      XDG_DATA_DIRS=share, SONA_SOUND_PLAYER=player, SONA_DCONF=dconf,
                      SONA_NOTIFY_SEND=notify, SONA_MOO_DATE="12-30")
    loader = importlib.machinery.SourceFileLoader("sona_sounds", os.path.join(root, "sona-sounds.py"))
    m = importlib.util.module_from_spec(importlib.util.spec_from_loader("sona_sounds", loader))
    loader.exec_module(m)
    switches = os.path.join(home, ".config", "sona", "sounds.json")

    def sona_sounds(*args, fail=0, wait=0, say=REFUSED, patience=10, event_sounds="true", **switched):
        """Runs "sona-sounds ARGS". Returns how often the player was tried,
        how often it played, and how many seconds all of it took."""
        for path in (tries, played, shown):
            if os.path.exists(path):
                os.remove(path)
        write(fails, str(fail))
        write(waits, str(wait))
        write(says, say + "\n")
        write(switches, json.dumps(switched))
        os.environ["TEST_EVENT_SOUNDS"] = event_sounds
        # Quicker than for a person.
        m.LOGIN_PATIENCE, m.TRY_AGAIN = patience, 0.05
        sys.argv = ["sona-sounds", *args]
        began = time.monotonic()
        with contextlib.redirect_stderr(io.StringIO()):		# (the player's words)
            m.main()
        return len(lines(tries)), len(lines(played)), time.monotonic() - began

    got = sona_sounds("login")
    check("the log in sound plays at once when it can", got[:2] == (1, 1), got)
    got = sona_sounds("login", fail=3)
    check("no output yet: it is tried again until it plays, and plays once", got[:2] == (4, 1), got)
    got = sona_sounds("login", fail=1, wait=1.5, patience=1)
    check("also when the first try alone took longer than it is tried again for", got[:2] == (2, 1), got)
    got = sona_sounds("login", fail=9999, patience=1)
    check("no output at all: it is given up in the end",
          got[0] > 1 and got[1] == 0 and 1 <= got[2] < 8, got)
    # The real player's words (seen with PipeWire 1.6.12): first when the sound
    # system did not take the sound, then in all other cases.
    for what, why in (("there is no sound system yet", "Connection failure: Connection refused"),
                      ("its output has just gone", "Connection failure: Protocol error"),
                      ("the sound manager's link fails", "Stream error: Connection terminated")):
        got = sona_sounds("login", fail=1, say=why)
        check(f"{what} ({why}): it is tried again", got[:2] == (2, 1), got)
    for what, why in (("somebody ends the sound in a mixer", "Stream error: Entity killed"),
                      ("the same in its last moments", "Failed to drain stream: No such entity"),
                      ("the sound system stops", "Connection failure: Connection terminated\n"
                                                 "Stream error: Connection terminated"),
                      ("the sound can't be read", "Failed to open audio file.")):
        got = sona_sounds("login", fail=1, say=why)
        check(f"{what} ({why.splitlines()[0]}): it is not tried again", got[:2] == (1, 0), got)
    got = sona_sounds("login", fail=1, wait="stopped")
    check("somebody stops the player: it is not started again", got[:2] == (1, 0), got)
    got = sona_sounds("play", "device-added", fail=1)
    check("the sound for a USB device is not tried again", got[:2] == (1, 0), got)
    for path in (tries, played):
        if os.path.exists(path):
            os.remove(path)
    with contextlib.redirect_stderr(io.StringIO()):
        m.play(m.LOGOUT)		# as "sona-sounds session" plays it
    check("the log out sound is not tried again", (len(lines(tries)), len(lines(played))) == (1, 0),
          lines(tries))
    got = sona_sounds("login", fail=1, event_sounds="false")
    check("Event sounds off: not one try", got[:2] == (0, 0), got)
    got = sona_sounds("login", fail=1, login=False)
    check("the log in sound switched off: not one try", got[:2] == (0, 0), got)
    sona_sounds("login", fail=3, captions=True)
    time.sleep(0.5)		# (nobody waits for notify-send)
    check("its caption is shown once, however many tries it takes", len(lines(shown)) == 1,
          lines(shown))


# ---------- 2. with the real player, in a private PipeWire ----------

def sh(*cmd):
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
    return (r.stdout + r.stderr).strip()


def playing(waiting=False):
    """The number of the player's sound in PipeWire, or None. waiting: also
    when it waits for an output."""
    try:
        streams = json.loads(sh("pactl", "-f", "json", "list", "sink-inputs"))
    except ValueError:
        return None
    return next((s["properties"]["object.id"] for s in streams
                 if s["properties"].get("application.name") == "paplay"
                 and (waiting or s["sink"] != NOWHERE)), None)


def outputs():
    return [line.split("\t")[1] for line in sh("pactl", "list", "short", "sinks").splitlines()
            if "\t" in line]


def wait_for(fn, seconds=30):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if fn():
            return True
        time.sleep(0.1)
    return bool(fn())


def seconds_heard(path):
    """How many seconds of a recording are not silent."""
    with wave.open(path) as w:
        heard = array.array("h", w.readframes(w.getnframes()))
    step = RATE // 20
    return sum(max(map(abs, heard[i:i + step])) > 1000 for i in range(0, len(heard), step)) / 20


def inside(root, scratch):
    """Runs in the private message bus, with the environment from below."""
    server = os.environ["PULSE_SERVER"]
    assert server == f"unix:{scratch}/run/pulse/native", server
    assert not (os.path.isdir("/dev/snd") and os.listdir("/dev/snd")), "sound cards can be seen"
    started = []

    def background(*cmd):
        started.append(subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=log, stderr=log))
        return started[-1]

    def log_in():
        """The log in sound, as at a login. What it says is in the file said."""
        for path in (tries, said):
            if os.path.exists(path):
                os.remove(path)
        with open(said, "w") as f:
            # (A group of its own, to end the player together with it.)
            started.append(subprocess.Popen(
                [sys.executable, os.path.join(root, "sona-sounds.py"), "login"],
                stdin=subprocess.DEVNULL, stdout=f, stderr=f, start_new_session=True))
        return started[-1]

    def end(login):
        """Ends it together with its player."""
        if login.poll() is None:
            os.killpg(login.pid, signal.SIGTERM)
            wait_for(lambda: not playing(waiting=True), 5)

    tries, said = os.path.join(scratch, "tries"), os.path.join(scratch, "said")

    with open(os.path.join(scratch, "sound.log"), "w") as log:
        try:
            background("pipewire")
            assert wait_for(lambda: os.path.exists(f"{scratch}/run/pipewire-0")), "no PipeWire"
            pulse = background("pipewire-pulse")
            assert wait_for(lambda: f"Server String: {server}" in sh("pactl", "info")), "not the private one"

            login = log_in()		# (With no sound manager yet, it waits for an output.)
            assert wait_for(lambda: playing(waiting=True), 10), "no sound to refuse"
            sh("wpexec", write(os.path.join(scratch, "link-fails.lua"), LINK_FAILS))
            check("the sound manager's link fails: it is tried again",
                  wait_for(lambda: len(lines(tries)) == 2, 15), (len(lines(tries)), lines(said)))
            check("the player's only words then: \"Stream error: Connection terminated\"",
                  lines(said) == ["Stream error: Connection terminated"], lines(said))
            end(login)

            background("wireplumber", "-p", "policy")
            # The stand-in output that PipeWire makes when there is no other
            # is taken away: on that computer the player found none either.
            wait_for(lambda: outputs() == ["auto_null"], 10)
            sh("pactl", "unload-module", "module-always-sink")
            check("the private sound system has no output", wait_for(lambda: not outputs()), outputs())
            sound = os.path.join(scratch, "share", "sounds", "testpack", "stereo", "desktop-login.wav")
            r = subprocess.run(["paplay", sound], capture_output=True, text=True, timeout=30)
            check("without an output the player gives up, as it did on that computer",
                  r.returncode > 0 and REFUSED in r.stderr, (r.returncode, r.stderr))

            login = log_in()
            time.sleep(1)
            sh("pactl", "load-module", "module-null-sink", "sink_name=speakers", f"rate={RATE}")
            assert wait_for(lambda: outputs() == ["speakers"]), outputs()
            recording = os.path.join(scratch, "heard.wav")
            recorder = background("parecord", "--latency-msec=100", "--device=speakers.monitor",
                                  "--file-format=wav", "--format=s16le", f"--rate={RATE}",
                                  "--channels=1", recording)
            check("the log in sound ends by itself", wait_for(lambda: login.poll() is not None))
            time.sleep(0.5)
            recorder.terminate()
            recorder.wait(10)
            heard = seconds_heard(recording)
            # (The recorder starts a moment after the output is there, so it
            # can miss the beginning.)
            check("an output that comes a second later gets the log in sound, once",
                  SECONDS / 2 <= heard <= SECONDS + 0.3, f"{heard} of {SECONDS} seconds")
            check("what the player said can still be read (in the journal)",
                  REFUSED in "\n".join(lines(said)), lines(said))

            tone(sound, 10)		# (The player hands over two seconds in advance.)
            for what, cut_off in (
                    ("somebody ends it in the middle, as in a mixer",
                     lambda: sh("pw-cli", "destroy", str(playing()))),
                    ("the sound system stops in the middle", pulse.terminate)):
                login = log_in()
                assert wait_for(playing, 10), "it does not play"
                time.sleep(1)
                cut_off()
                ended = wait_for(lambda: login.poll() is not None, 15)
                check(f"{what}: it is not played again", ended and len(lines(tries)) == 1,
                      f"ended: {ended}, tries: {len(lines(tries))}, said: {lines(said)}")
                end(login)
        finally:
            for p in reversed(started):
                if p.poll() is None:
                    p.terminate()
                    try:
                        p.wait(5)
                    except subprocess.TimeoutExpired:
                        p.kill()


def with_the_real_player(root, scratch):
    global failed
    missing = [n for n in NEEDED if not shutil.which(n)]
    check("the sound system's programs are there", not missing, missing)
    if missing:
        return
    share, dconf = sound_pack(scratch)
    run = os.path.join(scratch, "run")
    os.makedirs(run, mode=0o700)
    # The real player, and a count of how often it is started.
    player = write(os.path.join(scratch, "bin", "player"),
                   f"#!/bin/sh\necho \"$1\" >> '{scratch}/tries'\n"
                   f"exec '{shutil.which('paplay')}' \"$@\"\n", 0o755)
    # Nothing here speaks, and nothing here may.
    write(os.path.join(scratch, "bin", "spd-say"), "#!/bin/sh\nexit 1\n", 0o755)

    def own_settings(program, name):
        """A program's own settings, not this computer's in /etc."""
        prefix = os.path.dirname(os.path.dirname(os.path.realpath(shutil.which(program))))
        return os.path.join(prefix, "share", *name)

    env = {
        "PATH": os.path.join(scratch, "bin") + ":" + os.environ["PATH"], "LC_ALL": "C",
        "HOME": os.path.join(scratch, "home"), "XDG_RUNTIME_DIR": run,
        "PIPEWIRE_RUNTIME_DIR": run, "PULSE_SERVER": f"unix:{run}/pulse/native",
        "PIPEWIRE_CONFIG_DIR": own_settings("pipewire", ["pipewire"]),
        "WIREPLUMBER_CONFIG_DIR": own_settings("wireplumber", ["wireplumber"]),
        "DBUS_SYSTEM_BUS_ADDRESS": f"unix:path={run}/no-system-bus", "GIO_USE_VFS": "local",
        "XDG_DATA_DIRS": share, "SONA_SOUND_PLAYER": player, "SONA_DCONF": dconf,
        "SONA_MOO_DATE": "12-30", "TEST_EVENT_SOUNDS": "true",
    }
    os.makedirs(env["HOME"], exist_ok=True)
    # (A build box has no /etc/dbus-1.)
    conf = own_settings("dbus-run-session", ["dbus-1", "session.conf"])
    cmd = ["dbus-run-session", *([f"--config-file={conf}"] if os.path.exists(conf) else []), "--",
           sys.executable, os.path.abspath(__file__), "--inside", root, scratch]
    if os.path.isdir("/dev/snd") and os.listdir("/dev/snd"):
        if not shutil.which("bwrap"):
            check("bwrap is there to hide this computer's sound cards", False)
            return
        cmd = ["bwrap", "--dev-bind", "/", "/", "--tmpfs", "/dev/snd", "--die-with-parent", "--"] + cmd
    if subprocess.run(cmd, env=env, timeout=300).returncode != 0:
        failed += 1
        print("--- the private sound system's log (last lines)")
        print("\n".join(lines(os.path.join(scratch, "sound.log"))[-30:]))


def main():
    if len(sys.argv) == 4 and sys.argv[1] == "--inside":
        inside(sys.argv[2], sys.argv[3])
        return 1 if failed else 0
    root = os.path.abspath(sys.argv[1] if len(sys.argv) > 1
                           else os.path.join(os.path.dirname(__file__), ".."))
    # A short folder: a socket's whole path may be 108 characters at most.
    scratch = tempfile.mkdtemp(prefix="login-", dir="/tmp")
    try:
        # (The second first: the first changes this program's environment.)
        with_the_real_player(root, os.path.join(scratch, "real"))
        with_a_stand_in(root, os.path.join(scratch, "stand-in"))
    finally:
        shutil.rmtree(scratch, ignore_errors=True)
    if failed:
        print(f"{failed} FAILED")
        return 1
    print("The log in sound: all checks passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
