"""Sona Manager without its window: which system it runs on, sona find, support-key, the notices
at login (sona notify), what it says of versions that wait, and the drives inside the computer.
No package manager runs."""
import contextlib
import http.client
import io
import json
import platform
import runpy
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from unittest.mock import patch, Mock

# No test reads the internet.
patch("urllib.request.urlopen", side_effect=OSError("no network in tests")).start()
root = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[1]
cli = runpy.run_path(str(root / "sona-tools/sona"))["cli"]
manager = cli.__globals__


def invoke(distro, args, output="", code=0, error=""):
    with patch.object(platform, "freedesktop_os_release", return_value={"ID": distro}):
        manager["backend"] = manager["detect_backend"]()
    stream = io.StringIO()
    with contextlib.redirect_stdout(stream), \
            patch("shutil.which", side_effect=lambda name: name if name == "checkupdates" else None), \
            patch("subprocess.run", return_value=subprocess.CompletedProcess(
                [], code, output, error)) as run, \
            patch.dict(manager, {"as_root": lambda *a: sys.exit("unexpected privilege request")}):
        status = cli(args)
    return status, stream.getvalue(), [call.args[0] for call in run.call_args_list]


# Any other system is told so, and nothing is run.
for other in ("unknown", "arch"):
    status, text, commands = invoke(other, ["find", "vim"])
    assert status == 1 and "does not yet support" in text and commands == [], (other, text)
status, text, commands = invoke("nixos", ["find", "kate"],
    '{"legacyPackages.x.kdePackages.kate":{"description":"Editor"},'
    '"legacyPackages.x.pythonPackages.kate":{}}')
assert status == 0 and "kdePackages.kate: Editor" in text and "pythonPackages" not in text
# The system's own nixpkgs (nixpkgs_ref: the registry's store path), or "nixpkgs".
searches = [c for c in commands if c[:2] == ["nix", "search"]]
assert len(searches) == 1 and searches[0][3:] == ["kate", "--json"] and (
    searches[0][2] == "nixpkgs" or searches[0][2].startswith("path:/")), commands

with patch.dict(manager, {"run_gui": Mock(return_value=0)}):
    assert cli([]) == 0 and cli(["gui"]) == 0
    assert manager["run_gui"].call_count == 2
    # MATE runs "sona support-key" for Control+Alt+H. Exercise the real shortcut
    # handler with a private timestamp and without launching an assist session.
    with tempfile.TemporaryDirectory() as runtime, \
            patch.dict("os.environ", {"XDG_RUNTIME_DIR": runtime}), \
            patch("shutil.which", return_value=None):
        assert cli(["support-key"]) == 0
        manager["run_gui"].assert_called_with(tab="support")


class Enough(Exception):
    """The first five minutes are over."""


def notify(**parts):
    """sona notify, up to its first look at the news of the apps."""
    def nap(seconds):
        if seconds == 300:
            raise Enough
    done = {name: Mock(return_value=[]) for name in (
        "clear_interrupted_assist", "note_session_system", "cloud_accounts", "old_help_key_once",
        "google_notice_once", "show_whats_new_after_update", "guest_tools_offer", "app_update_notice")}
    done["toast"] = Mock(return_value=True)
    done["flake"] = Mock(return_value="/etc/nixos#sona")
    done.update(parts)
    with patch.dict(manager, done), patch("time.sleep", side_effect=nap):
        try:
            assert cli(["notify"]) == 0
        except Enough:
            pass
    return done


# Between its looks it only sleeps, until it has shown a window. From then on the accessibility
# bus asks it things. So whatever takes long is done beside GLib's main loop, which answers.
with patch("time.sleep") as sleep, patch.dict(sys.modules):
    answering, here = manager["answering"], threading.current_thread()
    sys.modules.pop("gi.repository.Gtk", None)
    assert answering(threading.current_thread) is here
    glib = Mock()
    sys.modules.update({"gi": Mock(), "gi.repository": Mock(GLib=glib), "gi.repository.Gtk": Mock()})
    loop = glib.MainLoop.return_value
    assert answering(threading.current_thread) is not here
    loop.run.assert_called_once_with()
    glib.idle_add.assert_called_once_with(loop.quit)
    manager["rest"](300)
    sleep.assert_called_once_with(300)
    for trouble in (RuntimeError("no internet"), SystemExit("no flake")):
        try:
            answering(Mock(side_effect=trouble))
        except (RuntimeError, SystemExit) as e:
            assert e is trouble
        else:
            raise AssertionError("the trouble was swallowed")
    assert glib.idle_add.call_count == 4  # it never waits for good
with tempfile.TemporaryDirectory() as tmp, \
        patch.dict(manager, {"STATE_DIR": tmp, "LAST_CHECK": str(Path(tmp) / "last"),
                             "PENDING_UPDATES": str(Path(tmp) / "pending"),
                             "weekly_waiting": lambda: None}), \
        patch.object(manager["NixOSBackend"], "updates", staticmethod(lambda: [])):
    # While the window with what is new is open, nothing talks over it, for ten minutes at most.
    for closed, looks in (([None, None, 0], 3), ([None] * 400, 300)):
        window, told = Mock(poll=Mock(side_effect=closed)), []
        notify(show_whats_new_after_update=Mock(return_value=window),
               app_update_notice=lambda window=window, told=told: told.append(window.poll.call_count))
        assert told == [looks], told
    assert notify()["toast"].call_args.args[0] == "Sona is up to date"
    # Where updates come by themselves, nobody is asked, and no window comes.
    with patch.object(manager["NixOSBackend"], "updates", staticmethod(lambda: ["Linda"])), \
            patch.dict(sys.modules, {"gi": None}):
        said = notify(updates_come_by_themselves=lambda: True)["toast"].call_args.args
        assert said[0] == "Updates are available for Sona" and "by itself" in said[1], said
    # What was found and not installed is kept for the button of the Updates page.
    pending = Path(tmp) / "pending"
    assert manager["pending_updates"]() == ""
    manager["set_pending_updates"]("Linda, Sona Studio")
    assert manager["pending_updates"]() == "Linda, Sona Studio"
    pending.write_text('["Linda", "Sona Studio"]')  # as Sona wrote it before
    assert manager["pending_updates"]() == "Linda, Sona Studio"
    manager["set_pending_updates"]("")
    assert manager["pending_updates"]() == "" and not pending.exists()

waiting = [(["hello b"], "Sona Community has a newer version of hello.", False)]
said = waiting[0][1]
backend = Mock(waits_for_you=Mock(return_value=waiting), what_moved=Mock(return_value={}))
with patch.dict(manager, {"backend": backend}), tempfile.TemporaryDirectory() as tmp:
    with patch.dict(manager, {"WAITS_TOLD": str(Path(tmp) / "told"), "toast": Mock(return_value=True)}):
        def told():
            """What the notice says now, or None."""
            manager["toast"].reset_mock()
            manager["tell_what_waits"]()
            return manager["toast"].call_args and manager["toast"].call_args.args[1]
        manager["toast"].return_value = False
        assert told() == said and manager["tell_what_waits"]() is False
        manager["toast"].return_value = True  # nobody saw it until now
        assert told() == said and told() is None and manager["tell_what_waits"]() is True
        backend.waits_for_you.return_value = [(["hello c"], said, False)]
        assert told() is None  # a newer one still, in the same week
        week = json.loads((Path(tmp) / "told").read_text())
        (Path(tmp) / "told").write_text(json.dumps(dict(week, time=week["time"] - 8 * 86400)))
        assert told() == said and told() is None
        backend.waits_for_you.return_value = []
        assert told() is None
    # Whatever goes wrong with asking, an update that worked isn't said to have failed.
    for trouble in (RuntimeError("no internet"), KeyError("rev"), http.client.IncompleteRead(b"")):
        backend.waits_for_you.side_effect = trouble
        assert manager["what_waits"]() == "", trouble


# The newer versions of Sona Community's programs are never brought by themselves, so they are
# said: in Check for updates, after an update, and in a notice once for each version, once a week
# at most. It looks at any moment, so it must forget nothing (installed).
shop = Mock(installed=Mock(return_value={"hello": {"rev": "a"}}),
            waiting=Mock(return_value=[(["hello b"], "Sona Community has a newer version of hello.", False)]))
with patch.dict(manager, {"community_module": lambda: shop}):
    assert manager["what_waits"]() == "Sona Community has a newer version of hello."
    shop.installed.assert_called_once_with(forget=False)
    shop.waiting.assert_called_once_with(shop.load_catalog.return_value, shop.installed.return_value)
    shop.installed.return_value = {}  # nobody asks GitHub for a computer that has none
    assert manager["what_waits"]() == "" and shop.load_catalog.call_count == 1


def asked_after(hours, *answers):
    """The hours of a login that long in which it is asked what waits, when the first times go so."""
    start, clock, asked, answers = time.time(), [0], [], list(answers)

    def nap(seconds):
        clock[0] += seconds
        if clock[0] > hours * 3600:
            raise Enough

    def tell():
        asked.append(round(clock[0] / 3600))
        answer = answers.pop(0) if answers else True
        if isinstance(answer, Exception):
            raise answer
        return answer
    quiet = {name: Mock(return_value=[]) for name in (
        "clear_interrupted_assist", "cloud_accounts", "old_help_key_once", "google_notice_once",
        "show_whats_new_after_update", "app_update_notice", "check_once", "guest_tools_offer",
        "note_session_system")}
    quiet["flake"] = Mock(return_value="/etc/nixos#sona")
    with patch.dict(manager, quiet | {"tell_what_waits": tell}), patch("time.sleep", nap), \
            patch("time.time", lambda: start + clock[0]), patch("time.monotonic", lambda: clock[0]), \
            contextlib.redirect_stderr(io.StringIO()):
        try:
            cli(["notify"])
        except Enough:
            return asked


# Once a day while the person is logged in, and in the next hour again if it didn't work.
assert asked_after(50) == [0, 20, 40], asked_after(50)
assert asked_after(50, OSError("no internet"), False) == [0, 1, 2, 22, 42]

# Disk Space, Drives.
with tempfile.TemporaryDirectory() as tmp:
    fstab = Path(tmp) / "fstab"
    # What is never erased or used, from lsblk's tree alone: a drive that is wholly a RAID
    # member (an md device on it), a Btrfs over two drives that is not open, a BIOS boot
    # part; and a line in /etc/fstab with a quoted UUID counts as one.
    fstab.write_text('UUID="7777" /data ext4 defaults 0 2\n')
    disk = lambda name, **kw: dict({"name": name, "path": f"/dev/{name}", "type": "disk",
                                    "size": 1000, "rm": False, "tran": "sata"}, **kw)
    tree = [disk("sdb", fstype="linux_raid_member", uuid="5555",
                 children=[{"name": "md127", "path": "/dev/md127", "type": "raid1",
                            "fstype": "ext4", "mountpoints": ["/srv"]}]),
            disk("sdc", fstype="btrfs", uuid="6666"), disk("sdd", fstype="btrfs", uuid="6666"),
            disk("sde", children=[{"name": "sde1", "path": "/dev/sde1", "type": "part",
                                   "parttype": "21686148-6449-6E6F-744E-656564454649"}]),
            disk("sdf", children=[{"name": "sdf1", "path": "/dev/sdf1", "type": "part",
                                   "fstype": "ext4", "uuid": "7777"}]),
            disk("sdg", serial="S1", wwn="0x5000", size=2000),
            # The old mark of an installer on the whole drive, and the drive's real parts.
            disk("sdh", fstype="iso9660", uuid="2026", label="Debian", children=[
                {"name": "sdh1", "path": "/dev/sdh1", "type": "part"},
                {"name": "sdh2", "path": "/dev/sdh2", "type": "part", "fstype": "exfat",
                 "label": "server", "uuid": "8888"}])]
    with patch.dict(manager, {"FSTAB": str(fstab)}):
        found = {d["name"]: d for d in manager["inside_drives"](tree)}
    assert "part of a RAID" in found["sdb"]["busy"], found["sdb"]
    assert "Empty" not in manager["inside_drive_words"](found["sdb"])
    assert "shares its file system" in found["sdc"]["busy"], found["sdc"]
    assert "shares its file system" in found["sdd"]["busy"], found["sdd"]
    assert "BIOS boot" in found["sde"]["busy"], found["sde"]
    assert "set to open at every start, at /data" in found["sdf"]["busy"], found["sdf"]
    assert found["sdg"]["busy"] == "" and found["sdg"]["identity"] == "S1-0x5000-2000"
    assert [p["name"] for p in found["sdh"]["parts"]] == ["sdh1", "sdh2"], found["sdh"]
    assert manager["drive_use_problem"](found["sdh"]["parts"][1], found["sdh"]) is None
    # exFAT takes 11 letters at most (mkfs.exfat refuses more, after the erase).
    assert manager["drive_label_problem"]("exfat", "Backup Drive")
    assert manager["drive_label_problem"]("exfat", "Backup 2024") is None
    # Every drive opened at every start: nosuid and nodev, as udisks does.
    for kind in ("ext4", "btrfs", "ntfs3", "exfat", "vfat"):
        assert {"nosuid", "nodev", "nofail"} <= set(manager["drive_options"](kind, 1000, 100))
    entries = manager["fstab_entries"]("# mine\nUUID=\"7777\" /data ext4 defaults 0 2\nLABEL=x /media/My\\040Music exfat nofail 0 0\n")
    assert [(e["what"], e["where"]) for e in entries] == [
        ("UUID=7777", "/data"), ("LABEL=x", "/media/My Music")], entries

# The folder a drive opens in: a name with odd letters is refused.
assert manager["drive_folder_problem"]("My Photos-2") is None
for odd in ("a;b", "", "../x", "x ", "a/b"):
    assert "letters and numbers" in (manager["drive_folder_problem"](odd) or ""), odd

# On NixOS, a program that people add can come in a newer version than Sona's own NixOS has
# (newest-programs.nix). That one is tried and looked at, by its own command. Without internet it
# can't be looked at, but the other one is still there.
with tempfile.TemporaryDirectory() as tmp:
    Path(tmp, "newest.json").write_text(json.dumps({"releases": {"c" * 40: {
        "narHash": "sha256-a+b=", "of": "2026-12-24", "programs": {"editor": "2.0"}}}}))
    online, asked = True, []
    release = f"github:NixOS/nixpkgs/{'c' * 40}?narHash=sha256-a%2Bb%3D#"

    def nix(command, **how):
        ref = command[-1]
        asked.append(ref)
        knows = {"own#editor.outPath": "/nix/store/1-editor-1.0", "own#editor.meta.mainProgram": "edit",
                 "own#player.meta.mainProgram": "play"}
        if online:
            knows.update({release + "editor.outPath": "/nix/store/2-editor-2.0",
                          release + "editor.meta.mainProgram": "editor2"})
        if command[1] == "path-info":
            return subprocess.CompletedProcess(command, 0 if online else 1, json.dumps({ref: {}}),
                                               "" if online else "error: unable to download 'https://cache.nixos.org'")
        return subprocess.CompletedProcess(command, 0 if ref in knows else 1, knows.get(ref, ""), "")
    with patch.dict(manager, {"NEWEST_FILE": tmp + "/newest.json", "nixpkgs_ref": lambda: "own"}), \
            patch("subprocess.run", side_effect=nix):
        assert manager["program_ref"]("editor") == release + "editor"
        assert manager["program_ref"]("player") == "own#player"
        assert [manager["main_program"](name) for name in ("editor", "player")] == ["editor2", "play"]
        look = manager["NixSoftware"]._closure
        assert look("editor") == ("/nix/store/2-editor-2.0", {"/nix/store/2-editor-2.0": {}})
        online = False
        for name, words in (("editor", "Is the internet on?"), ("no-such-program", "no package called")):
            try:
                look(name)
            except RuntimeError as e:
                assert words in str(e), e
            else:
                raise AssertionError("nothing was said")
        assert asked[-4:-1] == [release + "editor.outPath", "own#editor.outPath", "/nix/store/1-editor-1.0"], asked

print("Sona Manager tests passed.")
