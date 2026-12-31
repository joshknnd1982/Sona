#!/usr/bin/env python3
"""checks/tutorials-page-test.py: the page of Sona's audio tutorials
(tutorials-server/sona-tutorials-page), with made-up uploads.

    python3 checks/tutorials-page-test.py SONA
"""

import html.parser
import os
import re
import subprocess
import sys
import tempfile
import time
import urllib.parse
from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec, spec_from_loader

sys.dont_write_bytecode = True
HERE = os.path.join(sys.argv[1], "tutorials-server")
PROGRAM = os.path.join(HERE, "sona-tutorials-page")
loader = SourceFileLoader("tutorials_page", PROGRAM)
tp = module_from_spec(spec_from_loader("tutorials_page", loader))
loader.exec_module(tp)
failed = 0


def check(ok, what):
    global failed
    failed += not ok
    print(("ok: " if ok else "FAILED: ") + what)


class Page(html.parser.HTMLParser):
    def __init__(self, text):
        super().__init__()
        self.headings, self.players, self.links, self.tags, self.now = [], [], [], set(), None
        self.feed(text)

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        self.tags.add(tag)
        if tag in ("h1", "h2", "h3"):
            self.now = tag
            self.headings.append((tag, ""))
        elif tag == "audio":
            self.players.append((a["src"], a["aria-label"]))
        elif tag == "a" and "download" in a:
            self.links.append(a["href"])

    def handle_endtag(self, tag):
        self.now = None if tag == self.now else self.now

    def handle_data(self, data):
        if self.now:
            tag, text = self.headings[-1]
            self.headings[-1] = (tag, text + data)


def put(folder, name, size=2_500_000, mode=0o644):
    path = os.path.join(folder, name)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.truncate(size)
    os.chmod(path, mode)


with tempfile.TemporaryDirectory() as top:
    up = os.path.join(top, "up")
    os.mkdir(up)
    later = time.time() + 3600
    empty = Page(tp.page(tp.find(up, later)))
    check(not empty.players and empty.headings == [("h1", "Sona audio tutorials")],
          "with no uploads there is a page, and no player")

    evil = '<img src=x onerror="alert(1)">&.mp3'
    for name in ("10 Last.mp3", "2 Second_part.MP3", "1 First.ogg", evil,
                 "Linda/Keys #1 50%.m4a", "Linda/Deep/One.flac"):
        put(up, name)
    put(up, "notes.txt")
    put(up, "page.html")
    put(up, ".hidden.mp3")
    put(up, "sending.mp3.filepart")
    put(up, "empty.mp3", size=0)
    put(up, "locked.mp3", mode=0o600)
    put(up, "a/b/c/d/too deep.mp3")
    put(up, "two\nlines.mp3")
    put(top, "outside/secret.mp3")
    os.symlink(os.path.join(top, "outside/secret.mp3"), os.path.join(up, "link.mp3"))
    os.symlink(os.path.join(top, "outside"), os.path.join(up, "linked"))

    text = tp.page(tp.find(up, later))
    page = Page(text)
    check([t for _, t in page.headings] == [
        "Sona audio tutorials", "1 First", "2 Second part", "10 Last", evil[:-4],
        "Linda", "Keys #1 50%", "Linda, Deep", "One"],
        "only finished sounds are listed, in order, folders as headings")
    check("img" not in page.tags and "script" not in page.tags,
          "a file name can't put anything of its own on the page")
    names = [urllib.parse.unquote(link) for link in page.links]
    check(all(os.path.isfile(os.path.join(up, n.removeprefix("files/"))) for n in names)
          and [s for s, _ in page.players] == page.links and len(names) == 6,
          "every player and download leads to its file")
    check(all(label for _, label in page.players), "every player has a name")
    check("Download 1 First</a> (Ogg, 2.5 MB, added " in text, "kind, size and day are said")

    # Sent with its old date kept, and still coming in.
    os.utime(os.path.join(up, "1 First.ogg"), (1, 1))
    check(not tp.find(up, time.time()), "a file still being sent waits, whatever its date says")

    out = os.path.join(top, "index.html")
    run = [sys.executable, "-I", PROGRAM, up, out]
    first = subprocess.run(run, capture_output=True, text=True)
    before = os.stat(out)
    again = subprocess.run(run, capture_output=True, text=True)
    check(first.returncode == again.returncode == 0 and "new" in first.stdout
          and not again.stdout and os.stat(out).st_ino == before.st_ino
          and before.st_mode & 0o777 == 0o644 and len(os.listdir(top)) == 3,
          "the page is only written when it changes, and nothing is left behind")
    gone = subprocess.run([*run[:3], up + "-gone", out], capture_output=True, text=True)
    check(gone.returncode != 0 and os.path.getsize(out) == before.st_size,
          "without the folder the page stays as it is")

with open(os.path.join(HERE, "nginx-location.conf"), encoding="utf-8") as f:
    kinds = re.search(r"\(\?:(mp3[a-z0-9|]*)\)\)\$", f.read())[1]
check({"." + k for k in kinds.split("|")} == set(tp.KINDS),
      "the web server gives out the same kinds as the page lists")

sys.exit(bool(failed))
