# checks/file-systems-test.py: a drive with any kind of file system opens
# in Files, for the person at the desktop (sona.nix,
# boot.supportedFilesystems).
#
#     nix build -L .#sona-file-systems-test
#
# A whole Sona in a virtual machine nobody sees, with a USB stick. For each
# kind the stick is emptied, gets that file system and a file on it, and is
# opened the way Files opens it (gio mount, through gvfs and udisks), as
# the person, with no administrator's password. The file must be readable;
# where it says "write", a new file must be written too. Locked drives (LUKS
# from Linux, BitLocker from Windows) must open with their password.

import shlex
import subprocess

TOOLS = "/etc/make-file-systems/bin"
FILES = "rm -rf /tmp/files && mkdir /tmp/files && echo hello > /tmp/files/hello.txt && rm -f /tmp/image && "
PUT = " && dd if=/tmp/image of={d} bs=1M conv=fsync status=none"

# kind: (how to make it, "write" or "read")
KINDS = {
    # Linux
    "ext2": ("mkfs.ext2 -q -F -L STICK {d}", "write"),
    "ext3": ("mkfs.ext3 -q -F -L STICK {d}", "write"),
    "ext4": ("mkfs.ext4 -q -F -L STICK {d}", "write"),
    "btrfs": ("mkfs.btrfs -q -f -L STICK {d}", "write"),
    "xfs": ("{t}/mkfs.xfs -q -f -L STICK {d}", "write"),
    "f2fs": ("{t}/mkfs.f2fs -q -f -l STICK {d}", "write"),
    "bcachefs": ("{t}/bcachefs format -q -f --fs_label=STICK {d}", "write"),
    "jfs": ("{t}/mkfs.jfs -q -L STICK {d}", "write"),
    "nilfs2": ("{t}/mkfs.nilfs2 -q -f -L STICK {d}", "write"),
    "minix": ("mkfs.minix {d}", "write"),
    # Windows, cameras, phones
    "vfat": ("mkfs.vfat -n STICK {d}", "write"),
    "exfat": ("mkfs.exfat -q -L STICK {d}", "write"),
    "ntfs": ("mkfs.ntfs -Q -F -L STICK {d}", "write"),
    # Macs. The kernel only reads a journaled Mac OS Extended, which is what a
    # Mac makes, and only reads APFS. The files on an old Mac OS Standard
    # (HFS, before 1998) are the administrator's, so it can be read only.
    "apfs": ("{t}/mkapfs -L STICK {d}", "read"),
    "hfsplus": ("{t}/mkfs.hfsplus -v STICK {d}", "write"),
    "hfsplus, journaled": ("{t}/mkfs.hfsplus -J -v STICK {d}", "read"),
    "hfs": ("{t}/hformat -f -l STICK {d}", "read"),
    # Discs, and images written to a stick
    "udf": ("{t}/mkudffs -b 512 -l STICK {d}", "write"),
    "iso9660": (FILES + "{t}/genisoimage -quiet -R -J -V STICK -o /tmp/image /tmp/files" + PUT, "read"),
    "squashfs": (FILES + "{t}/mksquashfs /tmp/files /tmp/image -quiet -no-progress" + PUT, "read"),
    "erofs": (FILES + "{t}/mkfs.erofs --quiet -L STICK /tmp/image /tmp/files" + PUT, "read"),
}

# Marks an NTFS drive as not closed: a bit in its file $Volume.
NOT_CLOSED = """
import os, struct, sys
f = open(sys.argv[1], "r+b")
b = f.read(512)
cluster = struct.unpack_from("<H", b, 11)[0] * b[13]
mft = struct.unpack_from("<Q", b, 48)[0] * cluster
n = struct.unpack_from("b", b, 64)[0]
size = 1 << -n if n < 0 else n * cluster
f.seek(mft + 3 * size)
rec = f.read(size)
o = struct.unpack_from("<H", rec, 20)[0]
while struct.unpack_from("<I", rec, o)[0] != 0x70:
    o += struct.unpack_from("<I", rec, o + 4)[0]
f.seek(mft + 3 * size + o + struct.unpack_from("<H", rec, o + 20)[0] + 10)
f.write(b"\\x01\\x00")
f.flush()
os.fsync(f.fileno())
"""


def person(command):
    return "sona-test-as " + shlex.quote(command)


def empty_stick():
    machine.succeed(f"dd if=/dev/zero of={STICK} bs=4M oflag=direct status=none || true; "
                    f"udevadm trigger --action=change {STICK}; udevadm settle")


def open_it(kind, device, password=None):
    """Open it as Files does; say (what went wrong or "", the folder)."""
    machine.succeed(f"udevadm trigger --action=change {STICK}; udevadm settle; sleep 1")
    ask = f"echo {shlex.quote(password)} | " if password else ""
    status, said = machine.execute(person(f"{ask}timeout 60 gio mount -d {device} 2>&1"))
    folder = machine.execute("findmnt -rno TARGET | grep '^/run/media/' | head -n 1")[1].strip()
    folder = folder.encode().decode("unicode_escape")
    if status or not folder:
        return f"it did not open: {said.strip()[-300:]}", folder
    return "", folder


def close_it(folder):
    if folder:
        machine.succeed(person(f"gio mount -u {shlex.quote(folder)}"))
        machine.fail(f"findmnt {shlex.quote(folder)}")


def written(folder):
    return machine.execute(person(
        f"cd {shlex.quote(folder)} && echo new > new.txt && cat new.txt") + " 2>&1")


subprocess.run(["truncate", "-s", "400M", str(machine.state_dir / "stick.img")], check=True)
start_all()
machine.wait_for_unit("display-manager.service", timeout=600)
machine.wait_until_succeeds("pgrep -u sona -f sona-desktop", timeout=300)
machine.sleep(25)   # (in the first 20 seconds the Desktop says nothing of drives)
STICK = machine.succeed("lsblk -dno PATH,TRAN | awk '$2 == \"usb\" { print $1 }'").strip()
failed = []


def result(kind, wrong, folder):
    print(f"RESULT {'FAIL' if wrong else 'ok  '} {kind}: {wrong or folder}")
    if wrong:
        failed.append(f"{kind} ({wrong})")


for kind, (make, access) in KINDS.items():
    empty_stick()
    machine.succeed("(" + make.format(d=STICK, t=TOOLS) + ") 2>&1")
    if access == "write" and kind not in ("vfat", "exfat", "ntfs", "udf", "hfsplus"):
        # These keep who owns what: the stick is the person's, as one that
        # they filled on their own computer is.
        machine.succeed(f"mkdir -p /tmp/m && mount {STICK} /tmp/m && chown sona /tmp/m && umount /tmp/m")
    wrong, folder = open_it(kind, STICK)
    if not wrong:
        if access == "write":
            status, said = written(folder)
            if status or "new" not in said:
                wrong = f"nothing could be written: {said.strip()[-300:]}"
        elif machine.execute(person(f"ls {shlex.quote(folder)}"))[0]:
            wrong = "its files can't be listed"
        elif "/tmp/files" in make and machine.execute(
                person(f"cat {shlex.quote(folder)}/hello.txt"))[1].strip() != "hello":
            wrong = "its file can't be read"
        close_it(folder)
    result(kind, wrong, folder)

# A Windows drive that Windows did not close (pulled out, or Fast Startup) has
# a mark, and the kernel's first driver refuses it: it must open all the
# same, to read only, and the Desktop must say why.
empty_stick()
machine.succeed("cat > /tmp/not-closed.py <<'END'\n" + NOT_CLOSED + "\nEND")
machine.succeed(f"mkfs.ntfs -Q -F -L STICK {STICK} && mkdir -p /tmp/m && mount -t ntfs3 {STICK} /tmp/m && "
                f"echo hello > /tmp/m/hello.txt && umount /tmp/m && python3 /tmp/not-closed.py {STICK}")
wrong, folder = open_it("ntfs, not closed by Windows", STICK)
if not wrong:
    if machine.succeed(person(f"cat {shlex.quote(folder)}/hello.txt")).strip() != "hello":
        wrong = "its file can't be read"
    elif written(folder)[0] == 0:
        wrong = "it was written to, which Windows may lose files by"
    else:
        machine.sleep(3)
        if "Windows did not close it" not in machine.succeed(
                "cat /home/sona/.local/state/sona/notifications.json"):
            wrong = "nothing says why it can only be read"
    close_it(folder)
result("ntfs, not closed by Windows", wrong, folder)

empty_stick()
machine.succeed(f"printf secret | {TOOLS}/cryptsetup luksFormat -q --pbkdf-memory 65536 {STICK} - && "
                f"printf secret | {TOOLS}/cryptsetup open {STICK} made - && mkfs.ext4 -q /dev/mapper/made && "
                "mkdir -p /tmp/m && mount /dev/mapper/made /tmp/m && echo hello > /tmp/m/hello.txt && umount /tmp/m && "
                f"{TOOLS}/cryptsetup close made")
for kind, password in (("LUKS", "secret"), ("BitLocker", "anaconda")):
    if kind == "BitLocker":
        empty_stick()
        # The file system in cryptsetup's test drive is not whole (its test
        # needs only the lock): a new one goes in, through the lock.
        machine.succeed(f"dd if=/etc/bitlocker.img of={STICK} bs=1M conv=fsync status=none && "
                        f"printf anaconda | {TOOLS}/cryptsetup open --type bitlk {STICK} made - && "
                        "mkfs.ntfs -Q -F -L LOCKED /dev/mapper/made && mount -t ntfs3 /dev/mapper/made /tmp/m && "
                        f"echo hello > /tmp/m/hello.txt && umount /tmp/m && {TOOLS}/cryptsetup close made")
    wrong, folder = open_it(kind, STICK, password)
    if not wrong:
        if machine.succeed(person(f"cat {shlex.quote(folder)}/hello.txt")).strip() != "hello":
            wrong = "its file can't be read"
        close_it(folder)
    result(kind + ", locked with a password", wrong, folder)
    machine.execute(f"for m in $(lsblk -rno NAME,TYPE {STICK} | awk '$2 == \"crypt\" {{ print $1 }}'); do "
                    f"{TOOLS}/cryptsetup close $m; done")

empty_stick()
machine.succeed(f"{TOOLS}/lvm vgcreate -qq stickgroup {STICK} && {TOOLS}/lvm lvcreate -qq -y -l 100%FREE -n part stickgroup && "
                "mkfs.ext4 -q -L STICK /dev/stickgroup/part && udevadm settle")
# udisks counts LVM as a part of the computer, like a drive inside it: Files
# asks for the administrator's password. So here the administrator opens it.
part = machine.succeed("readlink -f /dev/stickgroup/part").strip()
system = machine.succeed("busctl get-property org.freedesktop.UDisks2 "
                         f"/org/freedesktop/UDisks2/block_devices/{part.removeprefix('/dev/').replace('-', '_2d')} "
                         "org.freedesktop.UDisks2.Block HintSystem").strip()
status, said = machine.execute(f"udisksctl mount --no-user-interaction -b {part} 2>&1")
result("LVM, opened by the administrator", "" if status == 0 and system == "b true" else f"{system}, {said.strip()}",
       said.strip())
machine.execute(f"udisksctl unmount --no-user-interaction -b {part}")

print(machine.succeed("journalctl -k --no-pager | grep -iE 'apfs|bcachefs|taint|unknown' | tail -n 20 || true"))
if failed:
    raise Exception(f"{len(failed)} did not work: " + "; ".join(failed))
print("Every kind of drive opens.")
