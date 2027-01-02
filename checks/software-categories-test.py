#!/usr/bin/env python3
"""checks/software-categories-test.py: Get Software's categories in Sona Manager
(sona-tools/sona), without a window and without nix.

    python3 checks/software-categories-test.py [FOLDER]

FOLDER is the Sona folder (this one if left out). It needs Python only.

What it proves:
- known nixpkgs packages land in the right category, from what
  software-categories.nix says about them (the folder of their recipe, their
  menu entry's Categories, whether they run a program and open a window) and
  their description: Audacity in Sound and Music, Firefox in Internet, and so
  on, also by-name packages with no folder to go by;
- a menu entry installed on this computer wins over the rest;
- programming libraries (libpng, python3Packages.requests) are in no category,
  and a search still finds them, after the programs;
- a category lists Sona's own picks first, marked Recommended or Made by the
  Sona team, then the rest by name, each once; Recommended has the picks and
  not the parts that come with Sona; the old Popular Software groups all have
  a place in the new categories;
- every category but Included with Sona is in one kind of software, there are
  a dozen kinds at most, and Included with Sona is behind Advanced;
- a community program is in Community and in its own kind, and its line says
  that the Sona team didn't check it; one of Sona's or the community's called
  just what was typed comes first in a search, and Sona's core parts after the other programs;
- the window about a program says whether you have it, and has the right
  buttons;
- Control+J's words app store, store, software, popular and community lead to
  Get Software, as the old --tab names do, and the help names none of the
  pages it took the place of;
- software-categories.nix is installed with Sona Manager.
"""

import importlib.machinery
import importlib.util
import json
import os
import sys
import tempfile

TOP = os.path.abspath(sys.argv[1] if len(sys.argv) > 1
                      else os.path.join(os.path.dirname(__file__), ".."))
scratch = tempfile.mkdtemp(prefix="software-categories-test-")
os.environ.update(HOME=scratch, XDG_CONFIG_HOME=os.path.join(scratch, ".config"),
                  XDG_CACHE_HOME=os.path.join(scratch, ".cache"))

failures = []


def check(what, ok, detail=""):
    print(("ok    " if ok else "FAIL  ") + what + (f" ({detail})" if detail and not ok else ""))
    if not ok:
        failures.append(what)


loader = importlib.machinery.SourceFileLoader("sona_manager", os.path.join(TOP, "sona-tools", "sona"))
spec = importlib.util.spec_from_loader("sona_manager", loader)
m = importlib.util.module_from_spec(spec)
loader.exec_module(m)

# What software-categories.nix said about these on the nixpkgs of December
# 2026: [folder, menu Categories, has a main program, has a window].
INDEX = {
    "audacity": ["pkgs/by-name", "", True, True],
    "firefox": ["pkgs/applications/networking", "", True, False],
    "gimp": ["pkgs/applications/graphics", "", True, True],
    "vlc": ["pkgs/by-name", "", True, True],
    "libreoffice": ["pkgs/applications/office", "", True, False],
    "supertux": ["pkgs/by-name", "", True, False],
    "espeak-ng": ["pkgs/by-name", "", True, False],
    "orca": ["pkgs/by-name", "", True, True],
    "brltty": ["pkgs/by-name", "", False, False],
    "git": ["pkgs/by-name", "", True, False],
    "thunderbird": ["pkgs/applications/networking", "", True, False],
    "mumble": ["pkgs/applications/networking", "", True, True],
    "signal-desktop": ["pkgs/by-name", "Network;InstantMessaging;Chat", True, True],
    "tor-browser": ["pkgs/by-name", "Network;WebBrowser;Security", True, True],
    "kdePackages.kdenlive": ["pkgs/kde/gear", "", True, True],
    "keepassxc": ["pkgs/by-name", "", True, True],
    "qbittorrent": ["pkgs/by-name", "", True, True],
    "noto-fonts": ["pkgs/by-name", "", False, False],
    "anki-bin": ["pkgs/by-name", "", True, False],
    "gcc": ["pkgs/build-support/cc-wrapper", "", True, False],
    "htop": ["pkgs/by-name", "", True, False],
    "steam": ["pkgs/by-name", "", True, False],
    "hello": ["pkgs/by-name", "", True, False],
    "libpng": ["pkgs/by-name", "", False, False],
    "openssl": ["pkgs/development/libraries", "", True, False],
    "glibc": ["pkgs/development/libraries", "", False, False],
    "my-new-player": ["pkgs/by-name", "", True, False],
    "httpie": ["pkgs/by-name", "", True, False],
}
ABOUT = {
    "audacity": "Sound editor with graphical UI",
    "firefox": "Web browser built from Firefox source tree",
    "gimp": "GNU Image Manipulation Program",
    "vlc": "Cross-platform media player and streaming server",
    "libreoffice": "Comprehensive, professional-quality productivity suite",
    "supertux": "Classic 2D jump'n run sidescroller game",
    "espeak-ng": "Speech synthesizer that supports more than hundred languages and accents",
    "orca": "Screen reader",
    "brltty": "Access software for a blind person using a braille display",
    "git": "Distributed version control system",
    "thunderbird": "Full-featured e-mail client",
    "mumble": "Low-latency, high quality voice chat software",
    "signal-desktop": "Private, simple, and secure messenger",
    "tor-browser": "Privacy-focused browser routing traffic through the Tor network",
    "kdePackages.kdenlive": "Free and open source video editor, based on MLT Framework and KDE Frameworks",
    "keepassxc": "Offline password manager with many features",
    "qbittorrent": "Featureful free software BitTorrent client",
    "noto-fonts": "Beautiful and free fonts for many languages",
    "anki-bin": "Spaced repetition flashcard program",
    "gcc": "GNU Compiler Collection",
    "htop": "Interactive process viewer",
    "steam": "Digital distribution platform",
    "hello": "Program that produces a familiar, friendly greeting",
    "libpng": "Official reference implementation for the PNG file format with animation patch",
    "openssl": "Cryptographic library that implements the SSL and TLS protocols",
    "glibc": "GNU C Library",
    "my-new-player": "Plays your music collection",
    "httpie": "Command line HTTP client",
    "python3Packages.requests": "HTTP library for Python",
}
WANT = {
    "audacity": "Sound and Music", "firefox": "Internet", "gimp": "Graphics", "vlc": "Video",
    "libreoffice": "Office", "supertux": "Games", "espeak-ng": "Speech and voices",
    "orca": "Accessibility", "brltty": "Accessibility", "git": "Programming",
    "thunderbird": "Internet", "mumble": "Chat and calls", "signal-desktop": "Chat and calls",
    "tor-browser": "Internet", "kdePackages.kdenlive": "Video",
    "keepassxc": "Passwords and security", "qbittorrent": "Files and cloud",
    "noto-fonts": "Fonts and themes", "anki-bin": "Education", "gcc": "Programming",
    "htop": "System", "steam": "Other", "hello": "Other",
    "my-new-player": "Sound and Music", "httpie": "Utilities",
}
HIDDEN = ["libpng", "openssl", "glibc", "python3Packages.requests"]


def nix_rows():
    rows = []
    for name, about in ABOUT.items():
        library = "." in name and name.split(".")[0] not in m.NixOSBackend.PROGRAM_GROUPS
        rows.append({"repo": "nixpkgs, library" if library else "nixpkgs", "name": name,
                     "version": "1", "about": about, "installed": False})
    return rows


rows = m.categorize_rows(nix_rows(), INDEX, {})
got = {r["name"]: r["category"] for r in rows}
for name, want in WANT.items():
    check(f"{name} is in {want}", got[name] == want, f"it is in {got[name]}")
for name in HIDDEN:
    check(f"{name}, a library, is in no category", got[name] is None, f"it is in {got[name]}")
check("every category found is one of Get Software's",
      {c for c in got.values() if c} <= set(m.SOFTWARE_CATEGORIES))

# A menu entry on this computer wins: steam's own says it is a game.
rows = m.categorize_rows(nix_rows(), INDEX, {"steam": "Network;FileTransfer;Game;"})
check("an installed menu entry decides (steam's: Game)",
      {r["name"]: r["category"] for r in rows}["steam"] == "Games")

# With no index (it could not be read), the descriptions decide, and the
# libraries still stay out.
rows = m.categorize_rows(nix_rows(), {}, {})
got_no = {r["name"]: r["category"] for r in rows}
check("without the index, a program still finds its category by its words",
      got_no["thunderbird"] == "Internet" and got_no["orca"] == "Accessibility",
      repr((got_no["thunderbird"], got_no["orca"])))
check("without the index, libraries still stay out",
      got_no["libpng"] is None and got_no["python3Packages.requests"] is None,
      repr((got_no["libpng"], got_no["python3Packages.requests"])))

# The pieces.
check("freedesktop: AudioVideo;Audio; is Sound and Music",
      m.desktop_category("AudioVideo;Audio;") == "Sound and Music")
check("freedesktop: AudioVideo;Video; is Video", m.desktop_category("AudioVideo;Video;") == "Video")
check("freedesktop: Game;ArcadeGame; is Games", m.desktop_category("Game;ArcadeGame;") == "Games")
check("freedesktop: Utility;Accessibility; is Accessibility",
      m.desktop_category("Utility;Accessibility;") == "Accessibility")
check("freedesktop: nothing known is no category", m.desktop_category("X-Foo;") is None)
check("nixpkgs folder: pkgs/applications/audio is Sound and Music",
      m.path_category("pkgs/applications/audio") == "Sound and Music")
check("nixpkgs folder: pkgs/games/foo is Games", m.path_category("pkgs/games/foo") == "Games")
check("nixpkgs folder: pkgs/development/tools is Programming",
      m.path_category("pkgs/development/tools") == "Programming")
check("nixpkgs folder: by-name says nothing", m.path_category("pkgs/by-name") == "")

# The page's lists, with Sona's picks.
PICKS = [
    ("Games", "steam", "Steam", "games from the Steam store", "not installed"),
    ("Games", "sona-papa-sangre", "Papa Sangre", "audio horror game, played by ear with headphones",
     "not installed; Enter picks it to install"),
    ("Music and video", "vlc", "VLC", "plays almost any video or music file", "not installed"),
    ("Making audio and video", "audacity", "Audacity", "record and edit audio", "not installed"),
    ("Speech and voices", "dectalk-pc", "DECtalk PC, by Josh", "the DECtalk PC card",
     "not installed; Enter picks it to install"),
    (m.TEAM_CATEGORY, "dectalk-pc", "DECtalk PC, by Josh", "the DECtalk PC card",
     "not installed; Enter picks it to install"),
    (m.TEAM_CATEGORY, "nfl-football-4", "NFL Football 4, by Josh",
     "audio football game by Josh: seasons, a franchise and a radio crew",
     "not installed; Enter picks it to install"),
    (m.SONA_CATEGORY, "linda", "Linda", "the screen reader", m.CORE_LABEL),
    (m.SONA_CATEGORY, "firefox", "Firefox", "Mozilla's web browser", m.REMOVABLE),
]
m.popular = lambda include_core=False: list(PICKS)
curated = m.curated_software()
catalog = m.categorize_rows(nix_rows(), INDEX, {})
search = m.NixSoftware.search


def names(view, words=()):
    return [r["name"] for r, _ in m.software_page_rows(view, list(words), curated, catalog,
                                                      search)]


def texts(view, words=()):
    return [t for _, t in m.software_page_rows(view, list(words), curated, catalog, search)]


games = names("cat:Games")
check("Games lists Sona's picks first, then the others by name",
      games[:2] == ["steam", "sona-papa-sangre"] and games[2:] == sorted(games[2:]) and
      "supertux" in games and "nfl-football-4" in games, repr(games))
check("Steam, also in nixpkgs, is listed once", games.count("steam") == 1, repr(games))
check("a pick is marked Recommended, and nothing is said of one not installed",
      texts("cat:Games")[0] == "Steam, Recommended: games from the Steam store"
      and "install" not in texts("cat:Games")[1], repr(texts("cat:Games")[:2]))
check("one that is installed says so",
      "Firefox, installed: Mozilla's web browser" in texts("cat:" + m.SONA_CATEGORY),
      repr(texts("cat:" + m.SONA_CATEGORY)))
check("a program of nixpkgs says its name and what it is, and no more",
      any(t.startswith("supertux: ") for t in texts("cat:Games")), repr(texts("cat:Games")))
team = names("cat:" + m.TEAM_CATEGORY)
check("Made by the Sona team has the team's programs", team == ["dectalk-pc", "nfl-football-4"],
      repr(team))
check("a team program is marked Made by the Sona team",
      "Made by the Sona team" in texts("cat:" + m.TEAM_CATEGORY)[0])
check("DECtalk PC is under Speech and voices too, first",
      names("cat:Speech and voices")[:2] == ["dectalk-pc", "espeak-ng"],
      repr(names("cat:Speech and voices")))
check("VLC (Music and video) is under Video", names("cat:Video")[0] == "vlc",
      repr(names("cat:Video")))
check("Audacity (Making audio and video) is under Sound and Music, once",
      names("cat:Sound and Music").count("audacity") == 1 and
      names("cat:Sound and Music")[0] == "audacity", repr(names("cat:Sound and Music")))
rec = names("recommended")
check("Recommended has the picks and not what comes with Sona",
      "steam" in rec and "dectalk-pc" in rec and "linda" not in rec and "firefox" not in rec,
      repr(rec))
check("Recommended says each one's category",
      any(t.endswith("(Games)") for t in texts("recommended")), repr(texts("recommended")))
check("Included with Sona has what came with Sona",
      names("cat:" + m.SONA_CATEGORY) == ["linda", "firefox"], repr(names("cat:" + m.SONA_CATEGORY)))
check("Firefox, which came with Sona, is under Internet as well",
      "firefox" in names("cat:Internet"), repr(names("cat:Internet")))
every = [r["name"] for r in catalog] + [r["name"] for r in curated]
in_cats = {n for c in m.SOFTWARE_CATEGORIES for n in names("cat:" + c)}
for name in HIDDEN:
    check(f"{name} is in no category's list", name not in in_cats)
found = names("", ["libpng"])
check("a search still finds libpng", found[:1] == ["libpng"], repr(found))
found = names("", ["requests"])
check("a search still finds python3Packages.requests", "python3Packages.requests" in found,
      repr(found))
found = names("cat:Games", ["audio"])
check("a search goes through everything, whatever category is chosen",
      "audacity" in found and "sona-papa-sangre" in found and "orca" not in found, repr(found))
check("a search lists Sona's picks first", found[0] in ("audacity", "sona-papa-sangre",
                                                         "nfl-football-4", "dectalk-pc"),
      repr(found))
found = names("", ["http"])
check("in a search, programs come before libraries of the same words",
      found == ["httpie", "python3Packages.requests"], repr(found))
check("Other holds programs with no better place", "hello" in names("cat:Other"))
check("only Sona's picks need no package lists",
      not m.software_view_needs_catalog("recommended")
      and not m.software_view_needs_catalog("cat:" + m.TEAM_CATEGORY)
      and m.software_view_needs_catalog("cat:Games"))

# The kinds of software, and the community's programs among them.
in_kinds = [c for _, _, cats in m.SOFTWARE_KINDS for c in cats]
check("every category is in one kind of software, but for Included with Sona",
      sorted(in_kinds) == sorted(set(m.SOFTWARE_CATEGORIES) - {m.SONA_CATEGORY}
                                 | {m.COMMUNITY_CATEGORY}), repr(in_kinds))
check("Included with Sona is behind Advanced",
      "cat:" + m.SONA_CATEGORY in dict(m.ADVANCED_VIEWS))
check("there are a dozen kinds at most", len(m.SOFTWARE_KINDS) <= 12)
C = m.community_module()
C.team_programs = lambda: []
shop = C.Catalog({"catalogRev": "1" * 40, "programs": [
    {"name": "berry-quest", "about": "Audio adventure game about berries", "author": "Pat",
     "homepage": "https://github.com/pat/berry-quest", "rev": "a" * 40},
    {"name": "hello", "about": "Says hello in a warm voice", "author": "Pat", "rev": "b" * 40}]},
    {"takedowns": []})
community = m.community_rows(shop, {})


def listed(view, words=()):
    return m.software_page_rows(view, list(words), curated, catalog, search, community,
                                [{"repo": "Flathub", "name": "flatpak:org.example.Tux", "version": "",
                                  "about": "Tux Quest, from Flathub: a racing game",
                                  "installed": False}] if words else [])


check("Community has the community's programs",
      [r["name"] for r, _ in listed("community")] == ["community:berry-quest", "community:hello"])
kind = listed("kind:games")
order = [r["name"] for r, _ in kind]
check("Games: Sona's picks, then the community's, then the others",
      order.index("nfl-football-4") < order.index("community:berry-quest") < order.index("supertux"),
      repr(order))
check("a community program's line says that the Sona team didn't check it, wherever it is",
      all("not checked by the Sona team" in t for r, t in kind + listed("community")
          + listed("", ["berries"]) if r.get("community")) and listed("", ["berries"]))
check("Sound, music and video has both", {"vlc", "audacity"} <= {
    r["name"] for r, _ in listed("kind:sound")})
found = [r["name"] for r, _ in listed("", ["quest"])]
check("a search finds the community's programs and Flathub's",
      found[:2] == ["community:berry-quest", "flatpak:org.example.Tux"], repr(found))
found = [r["name"] for r, _ in listed("", ["hello"])]
check("one of the community's called just what was typed comes first",
      found[:2] == ["community:hello", "hello"], repr(found))
tool = {"repo": "nixpkgs", "name": "audio", "version": "1", "about": "Small tool", "installed": False}
found = [r["name"] for r, _ in m.software_page_rows("", ["audio"], curated, [tool], search, community)]
check("a tool of nixpkgs with that name doesn't come before Sona's picks",
      found.index("audacity") < found.index("community:berry-quest") < found.index("audio"),
      repr(found))
found = [r["name"] for r, _ in listed("", ["r"])]
check("Sona's core parts come after the other programs, before the libraries",
      found.index("supertux") < found.index("linda") < found.index("python3Packages.requests"),
      repr(found))

# The window that Enter opens.
about = {r["name"]: m.software_about(r) for r, _ in listed("", ["e"])}
check("the window: a pick you don't have can be installed or tried",
      "You don't have it." in about["steam"][0] and about["steam"][1] == ["install", "try"],
      repr(about["steam"]))
check("the window: a team program says so, and has no trial",
      "Made by the Sona team." in about["nfl-football-4"][0]
      and about["nfl-football-4"][1] == ["install"], repr(about["nfl-football-4"]))
check("the window: one that came with Sona can be removed",
      "You have it." in about["firefox"][0] and about["firefox"][1] == ["remove"],
      repr(about["firefox"]))
check("the window: a core part of Sona is recommended to keep",
      "recommends keeping it" in about["linda"][0] and about["linda"][1] == ["remove"],
      repr(about["linda"]))
check("the window: a program of nixpkgs", about["supertux"][1] == ["install", "try"]
      and "NixOS's own collection" in about["supertux"][0], repr(about["supertux"]))
check("the window: a library has no trial",
      about["python3Packages.requests"][1] == ["install"], repr(about["python3Packages.requests"]))
gone = {"repo": "Sona", "installed": False, "popular": (
    m.SONA_CATEGORY, "yaru", "Yaru", "sounds", "removed; Enter picks it to put it back")}
check("the window: one that was removed can be put back", m.software_about(gone)[1] == ["back"])
vpn = {"repo": "Recommended", "installed": True, "popular": (
    "Internet", "service:mullvad-vpn", "Mullvad VPN", "a VPN", "on")}
check("the window: a service is switched", m.software_about(vpn)[1] == ["switch"]
      and "it is on now" in m.software_about(vpn)[0])

# Every old Popular Software group has a place, and every pick a home.
popular_json = json.load(open(os.path.join(TOP, "sona-tools", "popular.json")))
missing = sorted({cat for cat, _, _, _ in popular_json if cat not in m.POPULAR_HOME})
check("every popular.json group has a category", not missing, repr(missing))
check("the categories are each named once", len(set(m.SOFTWARE_CATEGORIES)) ==
      len(m.SOFTWARE_CATEGORIES))
check("every home is a category",
      set(m.POPULAR_HOME.values()) | set(m.POPULAR_ITEM_HOME.values()) <= set(m.SOFTWARE_CATEGORIES))

# Control+J and the help.
for words in ("app store", "store", "software", "popular", "popular software", "all software",
              "find new software", "community programs", "submit a program"):
    first = (m.search_manager_topics(words) or [("", "", "")])[0][0]
    check(f"Control+J {words!r} goes to Get Software", first == "get-software", first)
OLD = {"popular", "all-software", "find", "community"}
check("no Control+J topic is one of the old pages",
      not OLD & {tid for tid, _, _ in m.MANAGER_TOPICS})
check("the old --tab names lead to Get Software",
      set(m.OLD_TABS) == OLD and set(m.OLD_TABS.values()) == {"get-software"})
check("the keyboard help names Get Software and none of the old pages",
      "Get Software" in m.HELP and not any(old in m.HELP for old in (
          "Popular Software", "All Software", "Find New Software", "Community Programs")))
check("the keyboard help gives Get Software Alt+L", "Alt+L Get Software" in m.HELP)

# Installed with Sona Manager (NixOS), where Sona Manager looks for it.
nix = open(os.path.join(TOP, "sona-tools.nix")).read()
check("software-categories.nix is installed in share/sona",
      "software-categories.nix $out/share/sona/software-categories.nix" in nix)
check("software-categories.nix is there", os.path.exists(
    os.path.join(TOP, "sona-tools", "software-categories.nix")))

if failures:
    print(f"{len(failures)} FAILED: " + "; ".join(failures))
    sys.exit(1)
print("Get Software category checks passed.")
