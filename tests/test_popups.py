"""Nothing of the desktop's own pops up over the content (cmx/popups.py)."""

import asyncio
import re
import subprocess

from cmx import player as player_module
from cmx import popups


class Runner:
    """Records commands; answers like the real tools on a stock Ubuntu desktop."""

    def __init__(self, running=(), units=""):
        self.calls = []
        self.running = list(running)       # command lines of processes on the desktop
        self.units = units                 # `systemctl --user list-unit-files` output

    def __call__(self, cmd, **kw):
        self.calls.append(cmd)
        out, code = "", 0
        if cmd[0] == "pkill":
            if cmd[1] == "-x":
                code = 0 if any(line.split()[0].rsplit("/", 1)[-1] == cmd[2] for line in self.running) else 1
            else:
                code = 0 if any(re.search(cmd[2], line) for line in self.running) else 1
        elif cmd[:3] == ["systemctl", "--user", "list-unit-files"]:
            out = self.units
        return subprocess.CompletedProcess(cmd, code, stdout=out, stderr="")


# --- kill_popups ---------------------------------------------------------------

def test_the_ubuntu_upgrade_dialog_is_closed():
    # A Python script: its process name is "python3" / truncated, so an exact-name
    # pkill never matched it (the 26.04 upgrade offer stayed over the content).
    run = Runner(running=["/usr/bin/python3 /usr/lib/ubuntu-release-upgrader/check-new-release-gtk"])
    assert popups.kill_popups(run=run) == ["check-new-release-gtk"]


def test_crash_and_update_dialogs_are_closed():
    run = Runner(running=["/usr/bin/python3 /usr/share/apport/apport-gtk",
                          "/usr/bin/python3 /usr/bin/update-manager --no-update",
                          "update-notifier"])
    assert set(popups.kill_popups(run=run)) == {"apport-gtk", "update-manager", "update-notifier"}


def test_script_patterns_do_not_match_other_programs():
    for pattern in popups.SCRIPTS.values():
        for innocent in ("/opt/signage-player/venv/bin/python3 /opt/signage-player/main.py",
                         "/snap/chromium/3604/usr/lib/chromium-browser/chrome --kiosk http://127.0.0.1:8090/",
                         "vim /home/dvsi/notes-about-apport-gtk-config.txt"):
            assert not re.search(pattern, innocent), (pattern, innocent)


def test_nothing_running_closes_nothing():
    assert popups.kill_popups(run=Runner()) == []


def test_kill_popups_survives_a_missing_pkill():
    def no_pkill(cmd, **kw):
        raise FileNotFoundError("pkill")
    assert popups.kill_popups(run=no_pkill) == []


# --- disable_sources ---------------------------------------------------------

UNITS = """\
update-notifier-crash.path                  enabled  enabled
update-notifier-release.path                enabled  enabled
update-notifier-release.service             static   -
snap.firmware-updater.firmware-notifier.timer enabled enabled
update-notifier-livepatch.path              masked   enabled
"""


def make_autostart(tmp_path):
    etc = tmp_path / "etc-xdg-autostart"
    etc.mkdir()
    (etc / "update-notifier.desktop").write_text("[Desktop Entry]\nExec=update-notifier\n")
    return etc


def test_sources_are_switched_off_for_the_desktop_user(tmp_path):
    home, etc = tmp_path / "home", make_autostart(tmp_path)
    home.mkdir()
    run = Runner(units=UNITS)
    done = popups.disable_sources(home, run=run, autostart_dir=etc)

    entry = (home / ".config" / "autostart" / "update-notifier.desktop").read_text()
    assert "Hidden=true" in entry
    masked = [c for c in run.calls if c[:3] == ["systemctl", "--user", "mask"]]
    assert len(masked) == 1
    # every launcher that is not masked yet; the masked one is left alone
    assert set(masked[0][masked[0].index("--now") + 1:]) == {
        "update-notifier-crash.path", "update-notifier-release.path",
        "update-notifier-release.service", "snap.firmware-updater.firmware-notifier.timer"}
    quiet = [c for c in run.calls if c[:3] == ["gsettings", "set", "com.ubuntu.update-notifier"]]
    assert ["gsettings", "set", "com.ubuntu.update-notifier", "no-show-notifications", "true"] in quiet
    assert done                                           # something to log


def test_a_second_start_changes_nothing(tmp_path):
    home, etc = tmp_path / "home", make_autostart(tmp_path)
    home.mkdir()
    popups.disable_sources(home, run=Runner(units=UNITS), autostart_dir=etc)
    already = UNITS.replace("enabled  enabled", "masked   enabled").replace("static   -", "masked   -") \
                   .replace("enabled enabled", "masked enabled")
    run = Runner(units=already)
    popups.disable_sources(home, run=run, autostart_dir=etc)
    assert not [c for c in run.calls if c[:3] == ["systemctl", "--user", "mask"]]


def test_an_autostart_entry_the_user_wrote_is_respected(tmp_path):
    home, etc = tmp_path / "home", make_autostart(tmp_path)
    mine = home / ".config" / "autostart" / "update-notifier.desktop"
    mine.parent.mkdir(parents=True)
    mine.write_text("[Desktop Entry]\nExec=update-notifier --my-flags\nHidden=false\n")
    popups.disable_sources(home, run=Runner(), autostart_dir=etc)
    assert "--my-flags" in mine.read_text()


def test_a_desktop_without_update_notifier_gets_no_entry(tmp_path):
    home, etc = tmp_path / "home", tmp_path / "empty"
    home.mkdir()
    etc.mkdir()
    popups.disable_sources(home, run=Runner(), autostart_dir=etc)
    assert not (home / ".config" / "autostart").exists()


def test_the_player_keeps_closing_popups_while_it_runs(tmp_path, monkeypatch, caplog):
    # Not only at start: an upgrade offer or a crash report can appear at any time.
    from test_p2 import make
    calls, answers = [], [[], ["check-new-release-gtk"], []]
    monkeypatch.setattr(popups, "kill_popups", lambda: calls.append(1) or (answers.pop(0) if answers else []))
    monkeypatch.setattr(player_module, "POPUP_INTERVAL", 0.01)

    async def go():
        p, _, _ = make(tmp_path)
        task = asyncio.ensure_future(p._popup_loop())
        await asyncio.sleep(0.2)
        p.request_stop()
        await asyncio.wait_for(task, 2)             # the loop ends with the player

    with caplog.at_level("INFO", logger="player"):
        asyncio.run(go())
    assert len(calls) >= 3
    assert "Desktop popups suppressed" in caplog.text
    assert "[POPUPS] closed check-new-release-gtk" in caplog.text


def test_disable_sources_survives_missing_tools(tmp_path):
    home, etc = tmp_path / "home", make_autostart(tmp_path)
    home.mkdir()

    def nothing_installed(cmd, **kw):
        raise FileNotFoundError(cmd[0])

    popups.disable_sources(home, run=nothing_installed, autostart_dir=etc)   # no exception
