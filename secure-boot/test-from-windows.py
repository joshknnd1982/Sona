#!/usr/bin/env python3
"""Installs Sona the way the Sona Linux Installer for Windows does, without
Windows: a hidden PC (machine.py) gets a disk as that program leaves it, with
the disc's files on the partition SONAWIN, and is started from it.

    nix build .#sona-iso -o /tmp/disc
    python3 secure-boot/test-from-windows.py /tmp/disc/iso/sona.iso NEW-FOLDER [next|replace] [start]

The disc itself says which of the three it is: the Secure Boot disc's PC is one
as sold in 2014 with Secure Boot on, the others' has it off. The full disc's PC
has no network at all. "start" stops when the installer has said what it is
going to do, before anything is installed, and listens to the recording of it.

GitHub is cut off, so that the disc's own Sona is installed and not a newer one.
What this computer's Nix store has comes from there (nix-serve). One PC of 4 GB
runs at a time, and the disk's file takes about twice the disc's size.
"""

import contextlib
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time

import machine

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("disc", HERE.parent / "tools/test-install-disc.py")
disc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(disc)
MIB, SECTOR = 1 << 20, 512
UBUNTU = r"\d+\.\d+\.\d+-\d+-generic"
ESP, MSR, DATA, RECOVERY, XBOOTLDR = (
    "C12A7328-F81F-11D2-BA4B-00A0C93EC93B", "E3C9E316-0B5C-4DB8-817D-F92DF00215AE",
    "EBD0A0A2-B9E5-4433-87C0-68B6B72699C7", "DE94BBA4-06D1-4D40-A16A-BFD50179D6AC",
    "BC13C2FF-59E6-4262-A352-B275FD6F7172")
DISK, ESP_ID = "11111111-2222-3333-4444-555555555555", "aaaaaaaa-2222-3333-4444-555555555555"
ROOM = 45 * 1024        # MiB for Sona
good = True


def check(ok, what, more=""):
    global good
    good = good and bool(ok)
    print(f"{'ok  ' if ok else 'FAIL'} {what}" + ("" if ok or not more else f"\n{more}"), flush=True)
    return ok


def tool(*command, **options):
    return subprocess.run([str(c) for c in command], check=True, **options)


def from_disc(iso, names, folder):
    """Files of the disc, by their names on it."""
    pairs = [x for name in names for x in ("-extract", name, folder / name.lstrip("/"))]
    tool("xorriso", "-osirrox", "on", "-indev", iso, *pairs, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def make_disk(iso, folder, mode):
    """The disk as the Windows program leaves it. (its file, boot.json)"""
    files = folder / "files"
    files.mkdir()
    from_disc(iso, ["/sona-wininst"], files)
    boot = json.loads((files / "sona-wininst/boot.json").read_text())
    store = boot["squashfs"]
    from_disc(iso, [store], files)
    whole = files / store.lstrip("/")
    signed = boot["format"] == 3
    esp_files = boot["esp_files"] if signed else [
        {"from": boot["loader"], "to": "EFI/sona-installer/BOOTX64.EFI"}]

    sona_win = 12 * 1024 if whole.stat().st_size > 6 << 30 else 6 * 1024
    sizes = [("esp", 100, ESP), ("msr", 16, MSR), ("windows", 1024, DATA), (None, ROOM, None),
             ("sonawin", sona_win, XBOOTLDR), ("recovery", 500, RECOVERY)]
    at, start, lines = 1, {}, [f"label: gpt\nlabel-id: {DISK}\n"]
    for name, size, kind in sizes:
        start[name] = at
        if name:
            lines.append(f"start={at * MIB // SECTOR}, size={size * MIB // SECTOR}, type={kind}"
                         + (f", uuid={ESP_ID}" if name == "esp" else ""))
        at += size
    path = folder / "disk.raw"
    with open(path, "wb") as f:
        f.truncate((at + 1) * MIB)
    tool("sfdisk", "-q", path, input="\n".join(lines) + "\n", text=True)

    answers = json.dumps({
        "format": 1, "mode": "alongside" if mode == "next" else "replace",
        "disk": {"gpt_guid": DISK, "description": "the pretend disk"},
        "free_region": {"start_bytes": start[None] * MIB, "end_bytes": start["sonawin"] * MIB} if mode == "next" else None,
        "esp": {"guid": ESP_ID}, "boot_entry": "", "username": "tester", "full_name": "Pat Smith",
        "hostname": "pats-pc", "keymap": "us", "timezone": "Europe/London", "locale": "en_US.UTF-8", "wifi": None,
        # (The password is "secret".)
        "password_hash": tool("openssl", "passwd", "-6", "-salt", "abcdefgh", "secret", capture_output=True, text=True).stdout.strip(),
        "cancel_seconds": 90}).encode()
    entry = (f"title Sona installer\nsort-key 0-sona-installer\nlinux {boot['kernel']}\ninitrd {boot['initrd']}\n"
             f"options {boot['options']}\n").encode()

    def fat(name, size, label, *more):
        tool("mkfs.vfat", "-F", "32", "-n", label, "--offset", start[name] * MIB // SECTOR, *more, path,
             size * 1024, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return f"{path}@@{start[name] * MIB}"

    def put(image, to, *what, data=None):
        for up in reversed(Path(to).parents):
            if str(up) != ".":
                subprocess.run(["mmd", "-D", "s", "-i", image, f"::{up}"], stdin=subprocess.DEVNULL,
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        tool("mcopy", "-i", image, *(what or ["-"]), f"::{to}", input=data)

    esp = fat("esp", 100, "SYSTEM", "-s", "1")
    put(esp, "EFI/Microsoft/Boot/bootmgfw.efi", data=b"a pretend Windows")
    for f in esp_files:
        put(esp, f["to"], files / f["from"].lstrip("/"))
    win = fat("sonawin", sona_win, "SONAWIN")
    # What the Windows program copies: DiscImage.Whole in its source.
    for name in [boot["kernel"], boot["initrd"], "/sona-wininst/boot.json", *(f["from"] for f in esp_files if signed)]:
        put(win, name.lstrip("/"), files / name.lstrip("/"))
    size, parts, number = whole.stat().st_size, boot["squashfs_parts"], 0
    with open(whole, "rb") as f:
        while f.tell() < size:
            piece = files / "piece"
            with open(piece, "wb") as out:
                left = min(parts["bytes"], size - f.tell())
                while left:
                    left -= out.write(f.read(min(left, 16 * MIB)))
                out.write(bytes(-out.tell() % 4096))
            put(win, f"{parts['prefix'].lstrip('/')}{number:0{parts['digits']}}", piece)
            piece.unlink()
            number += 1
    put(win, "sona-answers.json", data=answers)
    put(win, "sona-answers.sha256", data=f"{hashlib.sha256(answers).hexdigest()}  sona-answers.json\n".encode())
    put(win, "loader/entries/sona-installer.conf", data=entry)
    tool("chmod", "-R", "u+w", files)       # read-only, as on the disc
    shutil.rmtree(files)
    return path, boot


SAID = "cat /run/sona-from-windows/said.txt"
STATE = "cut -d' ' -f1 /run/sona-from-windows/state 2>/dev/null"


def until_state(m, wanted, limit):
    end, now, answered = time.monotonic() + limit, "", time.monotonic()
    while time.monotonic() < end:
        try:
            now = m.run(STATE)[1].strip()
            answered = time.monotonic()
        except (TypeError, TimeoutError):
            # A PC of 4 GB that works out a whole Sona can be too busy to answer.
            if time.monotonic() - answered > 600:
                raise TimeoutError("the PC has not answered for ten minutes") from None
        if now in wanted:
            return now
        time.sleep(3)
    return now


def installed(m, name, signed, mode):
    m.wait_for_firmware()
    seconds = m.wait_for_system()
    linda = machine.linda_runs(m, "tester", limit=180)
    found = machine.state(m)
    check(linda and found["Desktop"] == "active" and bool(re.fullmatch(UBUNTU, found["Kernel"])) == signed
          and found.get("SecureBoot", "0") == str(int(signed)),
          f"{name}: the installed Sona starts, the desktop and Linda run (kernel {found['Kernel']}, "
          f"Secure Boot {found.get('SecureBoot')}, {seconds} seconds)", found)
    broken = m.run("systemctl --failed --no-legend --plain")[1].strip()
    check(not broken, f"{name}: nothing failed to start", broken)
    for _ in range(40):
        disk = m.run("lsblk -bnro NAME,SIZE,PARTLABEL,LABEL,MOUNTPOINTS /dev/sda; efibootmgr; "
                     "find /efi /boot -iname '*sona-installer*' 2>/dev/null; cat /boot/grub/x86_64-efi/grub.cfg /efi/boot/grub/x86_64-efi/grub.cfg 2>/dev/null")[1]
        if "SONAWIN" not in disk:
            break
        time.sleep(3)
    check("SONAWIN" not in disk and "sona-installer" not in disk, f"{name}: the installer's partition and start files are gone", disk)
    if mode == "next":
        kept = m.run("cat /efi/EFI/Microsoft/Boot/bootmgfw.efi")[1]
        check(kept == "a pretend Windows", f"{name}: Windows' start file is as it was", kept[:200])
    return disk


def main():
    if len(sys.argv) < 3 or set(sys.argv[3:]) - {"next", "replace", "start"}:
        print(__doc__)
        return 2
    mode = "replace" if "replace" in sys.argv[3:] else "next"
    iso, out = Path(sys.argv[1]).resolve(strict=True), Path(sys.argv[2])
    machine.TOOLS |= {"nix-serve": "nix-serve-ng", "xorriso": "xorriso", "mcopy": "mtools", "mkfs.vfat": "dosfstools"}
    machine.with_tools()
    os.environ["SONA_OVMF"] = str(machine.ovmf())
    out.mkdir()
    began = time.monotonic()
    with socket.socket() as one:
        one.bind(("127.0.0.1", 0))
        port = one.getsockname()[1]
    with tempfile.TemporaryDirectory(prefix="fw-", dir="/tmp") as folder, contextlib.ExitStack() as after:
        folder = Path(folder)
        disk, boot = make_disk(iso, folder, mode)
        signed, offline = boot["format"] == 3, boot.get("offline", False)
        name = f"{'signed' if signed else 'full' if offline else 'regular'}-{mode}"
        print(f"     {name}: the disk is ready ({time.monotonic() - began:.0f} seconds)", flush=True)
        settings = machine.firmware(folder, "2014", secure_boot=signed)
        tool("virt-fw-vars", "-l", "warning", "--inplace", settings, "--append-boot-filepath", "\\EFI\\sona-installer\\BOOTX64.EFI")
        store = subprocess.Popen(["nix-serve", "--listen", f"127.0.0.1:{port}"], stdin=subprocess.DEVNULL,
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        after.callback(store.wait)
        after.callback(store.terminate)
        after.callback(lambda: [shutil.copy(f, out) for f in folder.glob(f"{name}*")])

        def pc(step, **options):
            return machine.Machine(folder, f"{name}-{step}", machine.disk(disk), settings=settings, network=not offline, **options)

        with pc("installer", record=True) as m:
            m.wait_for_firmware()
            seconds = m.wait_for_system()
            found = machine.state(m)
            check(found.get("SecureBoot", "0") == str(int(signed)) and bool(re.fullmatch(UBUNTU, found["Kernel"])) == signed
                  and "/iso vfat" in m.run("findmnt -no TARGET,FSTYPE /iso")[1].replace("  ", " "),
                  f"{name}: the installer starts from SONAWIN (kernel {found['Kernel']}, Secure Boot {found.get('SecureBoot')}, "
                  f"{seconds} seconds)", found)
            now = until_state(m, {"countdown", "unchanged", "failed"}, 180)
            said = m.run(SAID)[1]
            wanted = "needs no internet" if offline else "must be online"
            if not check(now == "countdown" and wanted in said, f"{name}: it says what it will do, and counts down", f"{now}\n{said}"):
                return 1
            if "start" not in sys.argv[3:]:
                # With the name that the Windows program gives it, by which the installer finds it again.
                m.run(r"""old=$(efibootmgr | sed -n 's/^BootCurrent: //p'); efibootmgr -q -b "$old" -B
efibootmgr -q -c -d /dev/sda -p 1 -L 'Sona installer' -l '\EFI\sona-installer\BOOTX64.EFI'""")
                if not offline:
                    m.run(f"(cat /etc/nix/nix.conf; echo 'extra-substituters = http://10.0.2.2:{port}?trusted=1&priority=1') > /tmp/nix.conf; "
                          "mount --bind /tmp/nix.conf /etc/nix/nix.conf; systemctl restart nix-daemon")
                    if "GITHUB-CUT-OFF" not in m.run(disc.GITHUB)[1]:
                        raise RuntimeError("GitHub could not be cut off")
                now = until_state(m, {"done", "failed", "unchanged"}, 3000)
                said = m.run(SAID)[1]
                (out / f"{name}.said").write_text(said)
                (out / f"{name}.log").write_text(m.run("tail -n 300 /run/sona-from-windows/tools.log")[1])
                if not check(now == "done", f"{name}: Sona is installed ({(time.monotonic() - m.began) / 60:.0f} minutes)", said[-3000:]):
                    return 1
                m.process.wait(timeout=120)      # it restarts by itself, which ends QEMU here
        if "start" not in sys.argv[3:]:
            with pc("first") as m:
                (out / f"{name}.disk").write_text(installed(m, name, signed, mode))
                m.turn_off()
            with pc("second") as m:
                installed(m, f"{name}, second start", signed, mode)
        # (Not after an installation: the restart ends QEMU before it has finished the recording.)
        heard = machine.heard(folder / f"{name}-installer.wav") if "start" in sys.argv[3:] else None
        if heard is not None:
            (out / f"{name}.txt").write_text(heard + "\n")
            check(re.search("windows", heard, re.I), f"{name}: it is heard: {heard[:200]}")
    print(f"{'ALL PASSED' if good else 'FAILED'} ({(time.monotonic() - began) / 60:.0f} minutes)")
    return 0 if good else 1


if __name__ == "__main__":
    sys.exit(main())
