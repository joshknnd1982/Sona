"""A help session uses Linda Remote with a key of its own. What the person had set up there before
(their key, their server, connecting by itself) is kept, and put back exactly when help stops.
No Linda runs: a stand-in starts and quits, and the settings are in a folder of the test's own."""
import os
import runpy
import stat
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

root = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[1]
home = tempfile.mkdtemp(prefix="assist-remote-")
os.environ.update(HOME=home, XDG_CONFIG_HOME=home + "/.config")
manager = runpy.run_path(str(root / "sona-tools/sona"))["cli"].__globals__
ini = Path(home, ".config/linda/nvda.ini")
ini.parent.mkdir(parents=True)
kept = Path(home, ".config/sona/assist-remote-before")
note = Path(home, ".config/sona/assist-remote")
assert manager["LINDA_INI"] == str(ini), "the test must never touch real settings"
restarts = []


def restart(change, log):
    restarts.append(1)
    change()
    return True


manager.update(restart_linda=restart, read_word=lambda *a: "linda",
               assist_session_active=lambda: False)


def settings(server, cert="", enabled="True"):
    return ("schemaVersion = 13\r\n[remote]\r\n\tenabled = " + enabled + "\r\n\t[[connections]]\r\n"
            "\t\tlastConnected = my.example:6837,\r\n\t[[controlServer]]\r\n"
            + "".join(f"\t\t{line}\r\n" for line in server)
            + "\t[[trustedCertificates]]\r\n\t\tmy.example = abc\r\n" + cert
            + "\t[[ui]]\r\n\t\tmuteOnLocalControl = False\r\n[speech]\r\n\tsynth = openevv\r\n")


def write(text):
    ini.write_bytes(text.encode())


def read():
    return ini.read_bytes().decode()


def lines(text):
    """What the settings say, whatever the order of the lines in a section."""
    where = manager["ini_sections"](text.splitlines())
    return sorted((tuple(sec), line.strip()) for (sec, _), line in zip(where, text.splitlines()))


def helped(on, key="sona-12345678"):
    return manager["get_help"](on, lambda line: None, key if on else None)


cert = f"\t\t{manager['HELP_SERVER']} = {manager['HELP_CERT']}\r\n"
own = ["autoconnect = True", "selfHosted = False", "connectionMode = 1", "host = my.example",
       "port = 7000", 'key = "my own, key"']
cases = {
    "another server": settings(own),
    "Sona's server, with a key of their own": settings(
        [x.replace("my.example", manager["HELP_SERVER"]) for x in own], cert),
    "a key, but not connecting by itself": settings(["autoconnect = False"] + own[1:]),
    "this computer's own server": settings(["autoconnect = True", "selfHosted = True", "key = mine"]),
    "an old help key, now their own": settings([x.replace('"my own, key"', "sona-55556666")
                                                for x in own]),
    "Linda Remote off, and no key": settings([], enabled="False"),
}
for name, before in cases.items():
    write(before)
    helped(True)
    now = read()
    assert "key = sona-12345678" in now and "autoconnect = True" in now, (name, now)
    assert "my own, key" not in now and "key = mine" not in now, name
    assert stat.S_IMODE(kept.stat().st_mode) == 0o600, "the kept key is for its owner only"
    helped(True, "sona-87654321")  # the helper asks again: the help key is not kept as theirs
    helped(False)
    assert lines(read()) == lines(before), (name, read())
    assert not kept.exists(), name

    # The power went during help: the next login puts it back.
    helped(True)
    note.write_text("1\n")
    manager["clear_interrupted_assist"]()
    assert lines(read()) == lines(before), (name, "login", read())
    assert not kept.exists() and not note.exists(), name

    # Nothing left over from a session: a login leaves the person's own connection alone.
    count = len(restarts)
    manager["clear_interrupted_assist"]()
    assert read() != "" and lines(read()) == lines(before) and len(restarts) == count, (name, "alone")

    # Help never got as far as Linda's settings, and is then switched off.
    helped(False)
    assert lines(read()) == lines(before) and len(restarts) == count, (name, "never on")

# The person set a new key of their own during the session: that one stays.
write(cases["another server"])
helped(True)
newer = settings(["autoconnect = False", "key = newer"])
write(newer)
helped(False)
assert lines(read()) == lines(newer) and not kept.exists()

# Left on by a session of a Sona from before this change: its note is there, but nothing was
# kept. Off, and the key no longer works.
left = settings(["autoconnect = True", f"host = {manager['HELP_SERVER']}", "key = sona-11112222"], cert)
write(left)
note.write_text("1\n")
manager["clear_interrupted_assist"]()
assert "autoconnect = False" in read() and "sona-11112222" not in read(), read()

# A kept file that is damaged, or holds something else, never gets into Linda's settings.
for bad in ("", "[1]", '[[["speech"], "synth", "x"]]'):
    write(cases["another server"])
    helped(True)
    kept.write_text(bad)
    helped(False)
    assert "autoconnect = False" in read() and "sona-12345678" not in read(), bad
    assert "synth = openevv" in read() and not kept.exists(), bad

# The settings can't be kept: help doesn't start, and nothing of theirs is lost.
write(cases["another server"])
with patch.dict(manager, {"REMOTE_BEFORE": "/proc/nowhere/kept"}):
    try:
        helped(True)
        raise SystemExit("help started without keeping the person's settings")
    except OSError:
        pass
assert read() == cases["another server"]

# A setup saved during help holds the person's own settings, not the help key.
helped(True)
copy = Path(home, "copy.ini")
copy.write_bytes(ini.read_bytes())
assert manager["help_not_carried"](str(copy))
assert lines(copy.read_bytes().decode()) == lines(cases["another server"])
assert kept.exists(), "the session still needs what was kept"
helped(False)
write(cases["Sona's server, with a key of their own"])
assert not manager["help_not_carried"](str(ini))

# During help, a person's own key that looks like one of Sona's is theirs too: put back.
write(left)
note.write_text("1\n")
helped(True)
helped(False)
assert lines(read()) == lines(left) and not kept.exists() and not note.exists(), read()
print("Sona Assist puts Linda Remote back: passed")
