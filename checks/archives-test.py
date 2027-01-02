"""Unit tests for sona_archives.py: listing, browsing, extracting, compressing,
and refusing unsafe paths (Zip Slip / escaping symlinks)."""

import importlib.machinery
import importlib.util
import io
import os
import shutil
import sys
import tarfile
import tempfile
import zipfile

ROOT = os.path.abspath(sys.argv[1])
path = os.path.join(ROOT, "sona-tools", "sona_archives.py")
loader = importlib.machinery.SourceFileLoader("sona_archives", path)
spec = importlib.util.spec_from_loader("sona_archives", loader)
m = importlib.util.module_from_spec(spec)
loader.exec_module(m)

failures = []


def check(ok, what, got=None):
    if ok:
        print(f"PASS {what}")
    else:
        failures.append(what)
        print(f"FAIL {what}" + ("" if got is None else f": {got!r}"))


WORK = tempfile.mkdtemp(prefix="sona-archives-test-")
try:
    # ----- URI and helper checks -----
    check(m.is_archive_name("music.zip") and m.is_archive_name("backup.TAR.GZ")
          and not m.is_archive_name("notes.txt"), "archive suffixes recognized")
    check(m.strip_archive_suffix("backup.tar.gz") == "backup"
          and m.strip_archive_suffix("music.zip") == "music", "archive suffixes stripped cleanly")
    u = m.make_dir_uri("/tmp/my pack.zip", "Rock/Live")
    check(m.parse_uri(u) == ("dir", "/tmp/my pack.zip", "Rock/Live"), "dir URI round-trips", m.parse_uri(u))
    fu = m.make_file_uri("/tmp/my pack.zip", "Rock/song 1.mp3")
    check(m.parse_uri(fu) == ("file", "/tmp/my pack.zip", "Rock/song 1.mp3"), "file URI round-trips", m.parse_uri(fu))
    check(m.clean_member_path("a/b.txt") == "a/b.txt"
          and m.clean_member_path("./a//b.txt") == "a/b.txt"
          and m.clean_member_path("../evil.txt") is None
          and m.clean_member_path("a/../../evil.txt") is None
          and m.clean_member_path("/etc/passwd") is None
          and m.clean_member_path("C:\\evil.txt") is None,
          "unsafe member paths rejected")

    # ----- Create source files and compress into zip and tar.gz -----
    src_dir = os.path.join(WORK, "src")
    os.makedirs(os.path.join(src_dir, "Album", "Bonus"))
    os.makedirs(os.path.join(src_dir, "Album", "Empty"))
    with open(os.path.join(src_dir, "Album", "track1.txt"), "w") as f:
        f.write("track one")
    with open(os.path.join(src_dir, "Album", ".hidden.txt"), "w") as f:
        f.write("secret")
    with open(os.path.join(src_dir, "Album", "Bonus", "live.txt"), "w") as f:
        f.write("live track")
    with open(os.path.join(src_dir, "readme.txt"), "w") as f:
        f.write("hello world")

    zip_path = os.path.join(WORK, "pack.zip")
    out_path, count = m.compress([os.path.join(src_dir, "Album"), os.path.join(src_dir, "readme.txt")],
                                 zip_path, "zip")
    check(out_path == zip_path and os.path.isfile(zip_path) and count == 4,
          "zip compression creates archive with all files", (out_path, count))

    tgz_path = os.path.join(WORK, "pack.tar.gz")
    out_path, count = m.compress([os.path.join(src_dir, "Album"), os.path.join(src_dir, "readme.txt")],
                                 tgz_path, "tar.gz")
    check(out_path == tgz_path and os.path.isfile(tgz_path) and count == 4,
          "tar.gz compression creates archive with all files", (out_path, count))

    # ----- Listing and browsing nested folders -----
    for label, arch in (("zip", zip_path), ("tar.gz", tgz_path)):
        top = m.list_dir(arch, "", hidden=False, sort="name", folders_first=True)
        check([name for name, _ in top] == ["Album, folder", "readme.txt"],
              f"{label} top-level listing puts folders first", top)
        sub = m.list_dir(arch, "Album", hidden=False, sort="name", folders_first=True)
        check([name for name, _ in sub] == ["Bonus, folder", "Empty, folder", "track1.txt"],
              f"{label} subfolder hides dotfiles when hidden=False", sub)
        sub_h = m.list_dir(arch, "Album", hidden=True, sort="name", folders_first=True)
        check(".hidden.txt" in [name for name, _ in sub_h],
              f"{label} subfolder shows dotfiles when hidden=True", sub_h)
        deep = m.list_dir(arch, "Album/Bonus")
        check([name for name, _ in deep] == ["live.txt"], f"{label} deep folder lists its files", deep)

    # ----- Extracting multi-root archive into stem folder + collision handling -----
    ext_dir = os.path.join(WORK, "ext")
    final1, c1 = m.extract_all(zip_path, ext_dir)
    check(os.path.basename(final1) == "pack" and c1 == 4
          and open(os.path.join(final1, "Album", "Bonus", "live.txt")).read() == "live track",
          "multi-root zip extracts into a clean stem folder", (final1, c1))
    final2, _ = m.extract_all(zip_path, ext_dir)
    check(os.path.basename(final2) == "pack (2)",
          "second extraction does not overwrite the first", final2)

    # Single-root archive extracts its single item directly
    single_zip = os.path.join(WORK, "single.zip")
    m.compress([os.path.join(src_dir, "readme.txt")], single_zip, "zip")
    sf1, sc1 = m.extract_all(single_zip, ext_dir)
    check(os.path.basename(sf1) == "readme.txt" and sc1 == 1 and open(sf1).read() == "hello world",
          "single-file zip extracts the file directly", (sf1, sc1))
    sf2, _ = m.extract_all(single_zip, ext_dir)
    check(os.path.basename(sf2) == "readme (2).txt",
          "single-file extraction avoids overwriting existing file", sf2)

    # ----- Extracting selected members and extracting to temp -----
    sel_dir = os.path.join(WORK, "sel")
    moved, mc = m.extract_members(tgz_path, ["Album/Bonus", "readme.txt"], sel_dir)
    check(len(moved) == 2 and os.path.isfile(os.path.join(sel_dir, "Bonus", "live.txt"))
          and open(os.path.join(sel_dir, "readme.txt")).read() == "hello world",
          "extract_members extracts selected folder and file", (moved, mc))

    tmp_file = m.extract_to_temp(zip_path, "Album/track1.txt")
    try:
        check(os.path.basename(tmp_file) == "track1.txt" and open(tmp_file).read() == "track one",
              "extract_to_temp extracts a single file for opening", tmp_file)
    finally:
        shutil.rmtree(os.path.dirname(tmp_file), ignore_errors=True)

    # ----- Zip Slip and escaping symlink defense -----
    evil_zip = os.path.join(WORK, "evil.zip")
    with zipfile.ZipFile(evil_zip, "w") as zf:
        zf.writestr("../escape.txt", "bad")
    try:
        m.extract_all(evil_zip, os.path.join(WORK, "evil_out"))
        check(False, "zip path traversal must be refused")
    except OSError as e:
        check("unsafe" in str(e) and not os.path.exists(os.path.join(WORK, "escape.txt")),
              "zip path traversal refused", str(e))

    evil_tar = os.path.join(WORK, "evil.tar.gz")
    with tarfile.open(evil_tar, "w:gz") as tf:
        info = tarfile.TarInfo("link")
        info.type = tarfile.SYMTYPE
        info.linkname = "../../etc/passwd"
        tf.addfile(info)
        data = b"ok"
        finfo = tarfile.TarInfo("good.txt")
        finfo.size = len(data)
        tf.addfile(finfo, io.BytesIO(data))
    try:
        m.extract_all(evil_tar, os.path.join(WORK, "evil_tar_out"))
        check(False, "tar escaping symlink must be refused")
    except OSError as e:
        check("unsafe" in str(e), "tar escaping symlink refused", str(e))
finally:
    shutil.rmtree(WORK, ignore_errors=True)

print(f"\n{len(failures)} failed" if failures else "\nall passed")
sys.exit(1 if failures else 0)
