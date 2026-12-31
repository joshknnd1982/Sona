# checks/telegram-pictures-test.py: Sona Telegram, as Sona builds it, reads
# the words in a picture (Alt+R).
#
#     python3 checks/telegram-pictures-test.py SONA-TELEGRAM FONT WORK
#
# The program's own tests use a stand-in for Tesseract, so they pass also
# where Tesseract is missing. That is how it was here at first: the recipe in
# team-software is a copy, and new parts of the program's own recipe must be
# added to it by hand. This one makes real pictures and reads them with the
# program's own code, in the surroundings that its start script gives it:
#   - words in a PNG, a JPEG and a WebP (still stickers are WebP);
#   - an SVG still opens (the icons of the buttons);
#   - a picture without words has none.
# It needs Pillow, to make the pictures. No window, no network, no speech.
# flake.nix runs it (checks.telegram-pictures), and so does the daily refresh
# for each new Sona Telegram (refresh.nix).

import os
import subprocess
import sys

# Its start script is a compiled one, so the test comes in as Python starts:
# Python looks for a module sitecustomize. This one lets the real one do its
# work first (it finds the program's modules), and then runs the test in the
# place of the program, which is never started.
INSIDE = """
import os, sys
here = os.path.dirname(os.path.abspath(__file__))
sys.path = [x for x in sys.path if os.path.abspath(x or ".") != here]
del sys.modules["sitecustomize"]
try:
    import sitecustomize
except ImportError:
    pass
import gi
gi.require_version("GdkPixbuf", "2.0")
from gi.repository import GdkPixbuf
from sona_telegram import ocr
failed = 0
def check(what, ok, more):
    global failed
    failed += not ok
    print(("ok   " if ok else "FAIL ") + what + ("" if ok else ": " + str(more)), flush=True)
work, icon = os.environ["TEST_WORK"], os.environ["TEST_ICON"]
check("Tesseract is there", bool(ocr.program()), "not on its PATH")
for kind in ("png", "jpeg", "webp"):
    words, wrong = ocr.read(os.path.join(work, "words." + kind))
    check("the words in a " + kind.upper() + " are read",
          not wrong and "meet me at seven" in words.lower(), (words, wrong))
words, wrong = ocr.read(os.path.join(work, "empty.png"))
check("a picture without words has none", (words, wrong) == ("", ""), (words, wrong))
try:
    icon = GdkPixbuf.Pixbuf.new_from_file(icon)
    check("an SVG icon opens", icon.get_width() > 0, icon)
except Exception as e:
    check("an SVG icon opens", False, e)
print("failed: %d" % failed, flush=True)
os._exit(1 if failed else 0)
"""


def pictures(font, work):
    from PIL import Image, ImageDraw, ImageFont
    words = Image.new("RGB", (640, 200), "white")
    ImageDraw.Draw(words).text((40, 70), "Meet me at seven", fill="black",
                               font=ImageFont.truetype(font, 48))
    words.save(os.path.join(work, "words.png"))
    words.save(os.path.join(work, "words.jpeg"), quality=92)
    words.save(os.path.join(work, "words.webp"), lossless=True)
    Image.new("RGB", (640, 200), "white").save(os.path.join(work, "empty.png"))


def main():
    program, font, work = sys.argv[1:]
    pictures(font, work)
    inside = os.path.join(work, "inside")
    os.mkdir(inside)
    with open(os.path.join(inside, "sitecustomize.py"), "w") as f:
        f.write(INSIDE)
    icon = os.path.join(program, "share/icons/hicolor/scalable/apps/sona-telegram.svg")
    # Only what the start script adds: nothing of this computer's.
    done = subprocess.run([os.path.join(program, "bin", "sona-telegram")], timeout=300,
                          stdout=subprocess.PIPE, text=True,
                          env={"HOME": work, "PATH": "/no-programs", "LC_ALL": "C.UTF-8",
                               "PYTHONPATH": inside, "TEST_WORK": work, "TEST_ICON": icon})
    print(done.stdout, end="")
    if done.returncode or "failed: 0" not in done.stdout:
        sys.exit("Sona Telegram does not read pictures.")
    print("Sona Telegram reads the words in pictures.")


if __name__ == "__main__":
    main()
