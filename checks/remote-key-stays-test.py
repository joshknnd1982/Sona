"""A Linda Remote connection the person set up themselves is the same after every login.

Until January 2027 Sona Manager took any automatic connection to Sona's server (or to one Sona
used before) for a help session that was left on, at each login: it replaced the key, switched
connecting by itself off and restarted Linda. People set it up again after every restart.

    python3 checks/remote-key-stays-test.py [SONA]

What runs here is the start of notify_at_login, as at a real login. No Linda runs: a stand-in
starts and quits, and the settings are in a folder of the test's own."""
import os
import runpy
import sys
import tempfile
from pathlib import Path

root = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[1]
home = tempfile.mkdtemp(prefix="remote-key-")
os.environ.update(HOME=home, XDG_CONFIG_HOME=home + "/.config")
manager = runpy.run_path(str(root / "sona-tools/sona"))["cli"].__globals__
ini = Path(home, ".config/linda/nvda.ini")
ini.parent.mkdir(parents=True)
assert manager["LINDA_INI"] == str(ini), "the test must never touch real settings"
restarts = []


def restart(change, log):
    restarts.append(1)
    change()
    return True


# A login goes as far as looking for updates, which a system without Sona's flake does not do.
manager.update(restart_linda=restart, read_word=lambda *a: "linda", assist_session_active=lambda: False,
               note_session_system=lambda: None, cloud_accounts=lambda: [], flake=lambda: None)
failed = 0
for server in (manager["HELP_SERVER"], *manager["FORMER_HELP_SERVERS"], "my.example"):
    for key in ("MyOwnKey", "sona-55556666"):
        for mode in (0, 1):
            before = (f"[remote]\n\tenabled = True\n\t[[controlServer]]\n\t\tautoconnect = True\n"
                      f"\t\tselfHosted = False\n\t\tconnectionMode = {mode}\n\t\thost = {server}\n"
                      f"\t\tport = 6837\n\t\tkey = {key}\n")
            ini.write_text(before)
            restarts.clear()
            for _login in range(3):
                manager["notify_at_login"]()
            ok = ini.read_text() == before and not restarts
            failed += not ok
            print(("ok   " if ok else "FAIL ") + f"{server}, key {key}, mode {mode}: the same after three logins"
                  + ("" if ok else f" (Linda restarted {len(restarts)} times; now "
                     + "; ".join(ln.strip() for ln in ini.read_text().splitlines() if "auto" in ln or "key" in ln)
                     + ")"))
print("Linda Remote stays as it was set up: " + ("passed" if not failed else f"{failed} failed"))
sys.exit(bool(failed))
