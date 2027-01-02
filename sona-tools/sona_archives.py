"""Archive browsing, extraction, and creation for Sona Files and the Desktop.

Supports zip and tar (.tar, .tar.gz, .tgz, .tar.bz2, .tbz2, .tar.xz, .txz)
with Python's standard library alone, plus .tar.zst, .7z, and .rar through
bsdtar, 7zz, or unrar when available. Every extraction runs through a private
staging folder inside the destination and rejects path traversal and escaping
symlinks so a crafted archive cannot write outside the chosen folder.
"""

import os
import posixpath
import shutil
import stat
import subprocess
import tarfile
import tempfile
import time
import zipfile
from urllib.parse import quote, unquote

ARCHIVE_SUFFIXES = (
    ".tar.gz", ".tar.bz2", ".tar.xz", ".tar.zst",
    ".tgz", ".tbz2", ".txz", ".zip", ".7z", ".rar", ".tar",
)
TAR_PY_SUFFIXES = (".tar", ".tar.gz", ".tgz", ".tar.bz2", ".tbz2", ".tar.xz", ".txz")
ARCHIVE_DIR_PREFIX = "archive://"
ARCHIVE_FILE_PREFIX = "archive-file://"

FORMATS = (
    ("zip", "Zip (.zip)", ".zip"),
    ("tar.gz", "Tar gzip (.tar.gz)", ".tar.gz"),
    ("7z", "7-Zip (.7z)", ".7z"),
)


def _sevenz():
    return shutil.which("7zz") or shutil.which("7z")


def available_formats():
    """Formats that can be created on this computer: [(id, label, ext)]."""
    out = [f for f in FORMATS if f[0] != "7z"]
    if _sevenz():
        out.append(FORMATS[2])
    return out


def is_archive_name(name):
    """Whether a filename ends with a supported archive suffix."""
    low = (name or "").lower()
    return any(low.endswith(ext) for ext in ARCHIVE_SUFFIXES)


def is_archive(path):
    """Whether path is an existing regular file with a supported archive suffix."""
    return bool(path) and is_archive_name(path) and os.path.isfile(path)


def strip_archive_suffix(name):
    """Remove a known archive suffix, keeping the base name."""
    low = name.lower()
    for ext in ARCHIVE_SUFFIXES:
        if low.endswith(ext) and len(name) > len(ext):
            return name[:-len(ext)]
    return os.path.splitext(name)[0] or name


def make_dir_uri(archive_path, inner_dir=""):
    inner = inner_dir.strip("/")
    return f"{ARCHIVE_DIR_PREFIX}{quote(os.path.abspath(archive_path), safe='/')}#{quote(inner, safe='/')}"


def make_file_uri(archive_path, inner_path):
    inner = inner_path.strip("/")
    return f"{ARCHIVE_FILE_PREFIX}{quote(os.path.abspath(archive_path), safe='/')}#{quote(inner, safe='/')}"


def parse_uri(uri):
    """Parse an archive URI into (kind, archive_path, inner_path), or None."""
    if not isinstance(uri, str):
        return None
    if uri.startswith(ARCHIVE_DIR_PREFIX):
        kind, rest = "dir", uri[len(ARCHIVE_DIR_PREFIX):]
    elif uri.startswith(ARCHIVE_FILE_PREFIX):
        kind, rest = "file", uri[len(ARCHIVE_FILE_PREFIX):]
    else:
        return None
    if "#" in rest:
        arch, inner = rest.split("#", 1)
    else:
        arch, inner = rest, ""
    return kind, unquote(arch), unquote(inner).strip("/")


def is_archive_uri(uri):
    return isinstance(uri, str) and (
        uri.startswith(ARCHIVE_DIR_PREFIX) or uri.startswith(ARCHIVE_FILE_PREFIX)
    )


def clean_member_path(raw):
    """Normalize an archive member path, or return None if unsafe."""
    if not raw:
        return None
    path = raw.replace("\\", "/")
    if path.startswith("/") or (len(path) >= 2 and path[1] == ":"):
        return None
    parts = []
    for part in path.split("/"):
        if not part or part == ".":
            continue
        if part == "..":
            return None
        parts.append(part)
    if not parts:
        return None
    return "/".join(parts)


def unique_path(dest_dir, name):
    """Return a non-colliding path in dest_dir, adding (2), (3), ... if needed."""
    candidate = os.path.join(dest_dir, name)
    if not os.path.lexists(candidate):
        return candidate
    low = name.lower()
    stem, ext = name, ""
    for suf in ARCHIVE_SUFFIXES:
        if low.endswith(suf) and len(name) > len(suf):
            stem, ext = name[:-len(suf)], name[-len(suf):]
            break
    else:
        if "." in name and not name.startswith("."):
            stem, ext = os.path.splitext(name)
    n = 2
    while True:
        candidate = os.path.join(dest_dir, f"{stem} ({n}){ext}")
        if not os.path.lexists(candidate):
            return candidate
        n += 1


def _archive_kind(path):
    low = path.lower()
    if low.endswith(".zip"):
        return "zip"
    if any(low.endswith(ext) for ext in TAR_PY_SUFFIXES):
        return "tar"
    return "external"


def _list_all_members(archive_path):
    """Return [(clean_path, is_dir, size, mtime)] for all safe entries."""
    kind = _archive_kind(archive_path)
    entries = []
    if kind == "zip":
        try:
            with zipfile.ZipFile(archive_path, "r") as zf:
                for info in zf.infolist():
                    clean = clean_member_path(info.filename)
                    if not clean:
                        continue
                    try:
                        mtime = time.mktime((*info.date_time, 0, 0, -1))
                    except (OverflowError, ValueError):
                        mtime = 0.0
                    entries.append((clean, info.is_dir(), info.file_size, mtime))
        except zipfile.BadZipFile as e:
            raise OSError(f"this zip file can't be read ({e})") from e
        return entries

    if kind == "tar":
        try:
            with tarfile.open(archive_path, "r:*") as tf:
                for member in tf.getmembers():
                    clean = clean_member_path(member.name)
                    if not clean:
                        continue
                    entries.append((clean, member.isdir(), member.size, float(member.mtime or 0)))
        except (tarfile.TarError, EOFError) as e:
            raise OSError(f"this archive can't be read ({e})") from e
        return entries

    # External archive (.tar.zst, .7z, .rar)
    sevenz = _sevenz()
    bsdtar = shutil.which("bsdtar")
    if archive_path.lower().endswith(".tar.zst") and bsdtar:
        return _list_with_bsdtar(bsdtar, archive_path)
    if sevenz and not archive_path.lower().endswith(".tar.zst"):
        return _list_with_7z(sevenz, archive_path)
    if bsdtar:
        return _list_with_bsdtar(bsdtar, archive_path)
    if archive_path.lower().endswith(".rar") and shutil.which("unrar"):
        return _list_with_unrar(shutil.which("unrar"), archive_path)
    raise OSError("no tool is installed to open this kind of archive")


def _list_with_bsdtar(bsdtar, archive_path):
    res = subprocess.run(
        [bsdtar, "-tf", archive_path],
        capture_output=True, text=True, check=False,
    )
    if res.returncode != 0:
        raise OSError((res.stderr or res.stdout or "could not list archive").strip().splitlines()[0])
    out = []
    for line in res.stdout.splitlines():
        is_dir = line.endswith("/")
        clean = clean_member_path(line)
        if clean:
            out.append((clean, is_dir, 0, 0.0))
    return out


def _list_with_7z(sevenz, archive_path):
    res = subprocess.run(
        [sevenz, "l", "-slt", "-ba", archive_path],
        capture_output=True, text=True, check=False,
    )
    if res.returncode != 0:
        raise OSError((res.stderr or res.stdout or "could not list archive").strip().splitlines()[0])
    out = []
    cur = {}
    for line in res.stdout.splitlines() + [""]:
        if not line.strip():
            if "Path" in cur:
                clean = clean_member_path(cur["Path"])
                if clean:
                    is_dir = cur.get("Folder") == "+" or "D" in cur.get("Attributes", "")
                    try:
                        size = int(cur.get("Size", "0") or "0")
                    except ValueError:
                        size = 0
                    out.append((clean, is_dir, size, 0.0))
            cur = {}
        elif " = " in line:
            k, v = line.split(" = ", 1)
            cur[k.strip()] = v.strip()
    return out


def _list_with_unrar(unrar, archive_path):
    res = subprocess.run(
        [unrar, "lb", archive_path],
        capture_output=True, text=True, check=False,
    )
    if res.returncode != 0:
        raise OSError((res.stderr or res.stdout or "could not list rar archive").strip().splitlines()[0])
    out = []
    for line in res.stdout.splitlines():
        clean = clean_member_path(line)
        if clean:
            out.append((clean, line.endswith("/"), 0, 0.0))
    return out


def list_dir(archive_path, inner_dir="", hidden=False, sort="name", folders_first=True):
    """List immediate children of inner_dir inside archive_path as [(label, uri)]."""
    prefix = inner_dir.strip("/")
    members = _list_all_members(archive_path)
    children = {}  # name -> (is_dir, size, mtime)
    for rel, is_dir, size, mtime in members:
        if prefix:
            if not rel.startswith(prefix + "/"):
                continue
            rest = rel[len(prefix) + 1:]
        else:
            rest = rel
        if not rest:
            continue
        if "/" in rest:
            name = rest.split("/", 1)[0]
            prev = children.get(name)
            # Implied parent directory takes precedence over any non-dir entry
            children[name] = (True, 0, max(mtime, prev[2]) if prev else mtime)
        else:
            prev = children.get(rest)
            if prev is None or (is_dir and not prev[0]):
                children[rest] = (is_dir, size, mtime)

    rows = []
    for name, (is_dir, size, mtime) in children.items():
        if not hidden and name.startswith("."):
            continue
        rel = f"{prefix}/{name}" if prefix else name
        if is_dir:
            label = f"{name}, folder"
            uri = make_dir_uri(archive_path, rel)
            ext = ""
        else:
            label = name
            uri = make_file_uri(archive_path, rel)
            ext = os.path.splitext(name)[1].lower()
        rows.append((is_dir, name, size, mtime, ext, label, uri))

    def key(item):
        is_dir, name, size, mtime, ext, _label, _uri = item
        group = 0 if (folders_first and is_dir) else (1 if folders_first else 0)
        low = name.lower()
        if sort == "date":
            return (group, -mtime, low)
        if sort == "size":
            return (group, -size, low)
        if sort == "kind":
            return (group, "" if is_dir else (ext or "\xff"), low)
        return (group, low)

    rows.sort(key=key)
    return [(label, uri) for *_meta, label, uri in rows]


def _check_staging_safe(staging_dir):
    """Ensure nothing extracted inside staging_dir escapes via symlinks."""
    real_root = os.path.realpath(staging_dir)
    for dirpath, dirnames, filenames in os.walk(staging_dir, followlinks=False):
        for name in list(dirnames) + list(filenames):
            full = os.path.join(dirpath, name)
            st = os.lstat(full)
            if stat.S_ISLNK(st.st_mode):
                target = os.path.realpath(full)
                if target != real_root and not target.startswith(real_root + os.sep):
                    raise OSError(f"refused unsafe link in archive ({name})")
            elif stat.S_ISFIFO(st.st_mode) or stat.S_ISBLK(st.st_mode) or stat.S_ISCHR(st.st_mode):
                raise OSError(f"refused special file in archive ({name})")


def _count_files(root):
    total = 0
    for _dp, _dn, fns in os.walk(root, followlinks=False):
        total += len(fns)
    return total


def _extract_to_staging(archive_path, staging_dir, selected=None):
    """Extract whole archive (selected=None) or selected inner paths into staging_dir."""
    kind = _archive_kind(archive_path)
    want = [p.strip("/") for p in selected] if selected else None

    def matches(clean):
        if want is None:
            return True
        return any(clean == w or clean.startswith(w + "/") for w in want)

    if kind == "zip":
        try:
            with zipfile.ZipFile(archive_path, "r") as zf:
                for info in zf.infolist():
                    clean = clean_member_path(info.filename)
                    if not clean:
                        if info.filename and info.filename not in ("./", "/"):
                            raise OSError(f"refused unsafe path in archive: {info.filename}")
                        continue
                    if not matches(clean):
                        continue
                    # Reject symlinks inside zip files (POSIX external_attr)
                    mode = (info.external_attr >> 16) & 0o170000
                    if mode == stat.S_IFLNK:
                        raise OSError(f"refused unsafe link in archive ({clean})")
                    target = os.path.join(staging_dir, *clean.split("/"))
                    if info.is_dir():
                        os.makedirs(target, exist_ok=True)
                    else:
                        os.makedirs(os.path.dirname(target), exist_ok=True)
                        with zf.open(info, "r") as src, open(target, "wb") as dst:
                            shutil.copyfileobj(src, dst)
                        perm = (info.external_attr >> 16) & 0o777
                        if perm:
                            os.chmod(target, perm & 0o755 | 0o600)
        except zipfile.BadZipFile as e:
            raise OSError(f"this zip file can't be read ({e})") from e
        _check_staging_safe(staging_dir)
        return

    if kind == "tar":
        try:
            with tarfile.open(archive_path, "r:*") as tf:
                for member in tf.getmembers():
                    clean = clean_member_path(member.name)
                    if not clean:
                        if member.name not in (".", "./", ""):
                            raise OSError(f"refused unsafe path in archive: {member.name}")
                        continue
                    if not matches(clean):
                        continue
                    if member.issym() or member.islnk():
                        # Check link target stays inside staging_dir
                        base = posixpath.dirname(clean) if member.issym() else ""
                        joined = posixpath.normpath(posixpath.join(base, member.linkname))
                        if member.linkname.startswith("/") or joined.startswith("..") or joined == "..":
                            raise OSError(f"refused unsafe link in archive ({clean})")
                    if member.isdev() or member.isfifo():
                        raise OSError(f"refused special file in archive ({clean})")
                    target = os.path.join(staging_dir, *clean.split("/"))
                    if member.isdir():
                        os.makedirs(target, exist_ok=True)
                    elif member.isfile():
                        os.makedirs(os.path.dirname(target), exist_ok=True)
                        src = tf.extractfile(member)
                        if src is not None:
                            with src, open(target, "wb") as dst:
                                shutil.copyfileobj(src, dst)
                        if member.mode:
                            os.chmod(target, (member.mode & 0o755) | 0o600)
                    elif member.issym():
                        os.makedirs(os.path.dirname(target), exist_ok=True)
                        os.symlink(member.linkname, target)
                    elif member.islnk():
                        link_clean = clean_member_path(member.linkname)
                        if not link_clean:
                            raise OSError(f"refused unsafe link in archive ({clean})")
                        link_target = os.path.join(staging_dir, *link_clean.split("/"))
                        if os.path.exists(link_target):
                            os.makedirs(os.path.dirname(target), exist_ok=True)
                            os.link(link_target, target)
        except (tarfile.TarError, EOFError) as e:
            raise OSError(f"this archive can't be read ({e})") from e
        _check_staging_safe(staging_dir)
        return

    # External extraction: validate member paths first!
    for rel, *_ in _list_all_members(archive_path):
        if clean_member_path(rel) is None:
            raise OSError(f"refused unsafe path in archive: {rel}")

    bsdtar = shutil.which("bsdtar")
    sevenz = _sevenz()
    unrar = shutil.which("unrar")

    if archive_path.lower().endswith(".tar.zst") and bsdtar:
        cmd = [bsdtar, "-xf", archive_path, "-C", staging_dir, "--no-same-owner"]
        if want:
            cmd += ["--", *want]
    elif sevenz and not archive_path.lower().endswith(".tar.zst"):
        cmd = [sevenz, "x", "-y", f"-o{staging_dir}", archive_path]
        if want:
            cmd += ["--", *want]
    elif bsdtar:
        cmd = [bsdtar, "-xf", archive_path, "-C", staging_dir, "--no-same-owner"]
        if want:
            cmd += ["--", *want]
    elif archive_path.lower().endswith(".rar") and unrar:
        cmd = [unrar, "x", "-o+", archive_path, *(want or []), staging_dir + os.sep]
    else:
        raise OSError("no tool is installed to extract this kind of archive")

    res = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if res.returncode != 0:
        raise OSError((res.stderr or res.stdout or "extraction failed").strip().splitlines()[0])
    _check_staging_safe(staging_dir)


def extract_all(archive_path, dest_dir):
    """Extract archive_path safely into dest_dir. Returns (extracted_path, file_count)."""
    os.makedirs(dest_dir, exist_ok=True)
    staging = tempfile.mkdtemp(prefix=".sona-extract-", dir=dest_dir)
    try:
        _extract_to_staging(archive_path, staging)
        top = sorted(os.listdir(staging))
        count = _count_files(staging)
        if len(top) == 1:
            final = unique_path(dest_dir, top[0])
            shutil.move(os.path.join(staging, top[0]), final)
            shutil.rmtree(staging, ignore_errors=True)
            return final, max(count, 1)
        folder_name = strip_archive_suffix(os.path.basename(archive_path))
        final = unique_path(dest_dir, folder_name)
        os.chmod(staging, 0o755)
        shutil.move(staging, final)
        return final, count
    except Exception:
        shutil.rmtree(staging, ignore_errors=True)
        raise


def extract_members(archive_path, inner_paths, dest_dir):
    """Extract specific inner paths (files or folders) into dest_dir.
    Returns (list_of_extracted_paths, total_file_count)."""
    os.makedirs(dest_dir, exist_ok=True)
    clean_list = []
    for p in inner_paths:
        c = clean_member_path(p)
        if c:
            clean_list.append(c)
    if not clean_list:
        raise OSError("nothing selected to extract")
    staging = tempfile.mkdtemp(prefix=".sona-extract-", dir=dest_dir)
    try:
        _extract_to_staging(archive_path, staging, selected=clean_list)
        count = _count_files(staging)
        moved = []
        for c in clean_list:
            src = os.path.join(staging, *c.split("/"))
            if not os.path.lexists(src):
                continue
            final = unique_path(dest_dir, os.path.basename(src))
            shutil.move(src, final)
            moved.append(final)
        shutil.rmtree(staging, ignore_errors=True)
        if not moved:
            raise OSError("the selected items were not found in the archive")
        return moved, max(count, len(moved))
    except Exception:
        shutil.rmtree(staging, ignore_errors=True)
        raise


def extract_to_temp(archive_path, inner_path):
    """Extract one file to a private temp directory so it can be opened."""
    temp_dir = tempfile.mkdtemp(prefix="sona-archive-")
    try:
        moved, _ = extract_members(archive_path, [inner_path], temp_dir)
        return moved[0]
    except Exception:
        shutil.rmtree(temp_dir, ignore_errors=True)
        raise


def compress(sources, dest_path, fmt="zip"):
    """Compress one or more files/folders into dest_path. Returns (dest_path, count)."""
    sources = [os.path.abspath(s) for s in sources]
    if not sources:
        raise OSError("nothing to compress")
    for s in sources:
        if not os.path.lexists(s):
            raise FileNotFoundError(f"not found: {s}")
    parent = os.path.dirname(os.path.abspath(dest_path)) or "."
    os.makedirs(parent, exist_ok=True)
    fd, tmp_path = tempfile.mkstemp(prefix=".sona-compress-", suffix="." + fmt, dir=parent)
    os.close(fd)
    os.unlink(tmp_path)
    count = 0
    try:
        if fmt == "zip":
            with zipfile.ZipFile(tmp_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
                for src in sources:
                    base = os.path.basename(src.rstrip(os.sep))
                    if os.path.isdir(src) and not os.path.islink(src):
                        any_added = False
                        for dirpath, dirnames, filenames in os.walk(src):
                            rel_dir = os.path.relpath(dirpath, src)
                            arc_dir = base if rel_dir == "." else f"{base}/{rel_dir.replace(os.sep, '/')}"
                            if not dirnames and not filenames:
                                zf.writestr(arc_dir + "/", "")
                                any_added = True
                            for fn in filenames:
                                full = os.path.join(dirpath, fn)
                                if os.path.islink(full):
                                    continue
                                zf.write(full, f"{arc_dir}/{fn}")
                                count += 1
                                any_added = True
                        if not any_added:
                            zf.writestr(base + "/", "")
                    else:
                        zf.write(src, base)
                        count += 1
        elif fmt == "tar.gz":
            with tarfile.open(tmp_path, "w:gz") as tf:
                for src in sources:
                    base = os.path.basename(src.rstrip(os.sep))
                    tf.add(src, arcname=base)
                    if os.path.isdir(src) and not os.path.islink(src):
                        count += _count_files(src)
                    else:
                        count += 1
        elif fmt == "7z":
            sevenz = _sevenz()
            if not sevenz:
                raise OSError("7-Zip (7zz) is not installed")
            # Run from common parent when all sources share one, else add paths directly
            dirs = {os.path.dirname(s) for s in sources}
            if len(dirs) == 1:
                cwd = next(iter(dirs))
                names = [os.path.basename(s) for s in sources]
            else:
                cwd = None
                names = sources
            res = subprocess.run([sevenz, "a", "-y", tmp_path, *names],
                                 cwd=cwd, capture_output=True, text=True, check=False)
            if res.returncode != 0:
                raise OSError((res.stderr or res.stdout or "compression failed").strip().splitlines()[0])
            for src in sources:
                count += _count_files(src) if (os.path.isdir(src) and not os.path.islink(src)) else 1
        else:
            raise OSError(f"unsupported archive format: {fmt}")

        os.chmod(tmp_path, 0o644)
        os.replace(tmp_path, dest_path)
        return dest_path, count
    except Exception:
        if os.path.exists(tmp_path):
            os.unlink(tmp_path)
        raise
