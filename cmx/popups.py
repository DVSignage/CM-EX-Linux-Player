"""
Nothing of the desktop's own pops up over the content.

An unattended screen has nobody to answer "Ubuntu 26.04 LTS Upgrade Available",
"System program problem detected" or "Software updates are available", and a
dialog like that sits over the kiosk until someone does. Two parts, both as the
desktop user the player runs as (no root needed):

- disable_sources(), once at start: Ubuntu's update notifier no longer starts
  at login (an override in ~/.config/autostart), its systemd user units
  (release-upgrade offers, crash reports, Livepatch) and the snap firmware
  notifier are masked, and its own settings are told to stay quiet.
- kill_popups(), at start and every few seconds after: closes whatever is
  showing anyway. The Ubuntu dialogs are Python scripts, so they are matched by
  their command line; an exact process-name match (all the player used to do)
  never saw them.

Installs that should keep these (a desktop that is not only a screen) can undo
it with `systemctl --user unmask` and by deleting the autostart override.
"""

import subprocess
from pathlib import Path
from typing import List

# Notification daemons and update tools, by exact process name.
NAMES = ["dunst", "notify-osd", "xfce4-notifyd", "mako", "swaync",
         "mate-notification-daemon", "lxqt-notificationd", "cinnamon-notificationd",
         "update-notifier", "update-manager", "gnome-software", "packageupdater", "mintupdate"]

# Dialogs that run as scripts, by command line: the program as a whole word
# (after a space or a slash, before a space or the end), never a substring of
# another name or a file name.
SCRIPTS = {
    name: rf"(^|[ /]){name}( |$)"
    for name in ("check-new-release-gtk", "do-release-upgrade", "apport-gtk", "update-manager", "firmware-notifier")
}

AUTOSTART_HIDE = ("update-notifier.desktop",)
UNIT_PATTERNS = ("update-notifier-*", "snap.firmware-updater.firmware-notifier.*")
NOTIFIER_KEYS = [
    ("no-show-notifications", "true"),
    ("show-apport-crashes", "false"),
    ("hide-reboot-notification", "true"),
    ("notify-ubuntu-advantage-available", "false"),
    ("regular-auto-launch-interval", "365"),
]

_HIDDEN_ENTRY = """[Desktop Entry]
Type=Application
Name={name}
Comment=Hidden by the CM:EX player: nothing may pop up over the signage content
Hidden=true
X-GNOME-Autostart-enabled=false
"""


def _quiet(run, cmd, timeout=10, **kw):
    try:
        return run(cmd, timeout=timeout, **kw)
    except (OSError, subprocess.SubprocessError):
        return None


def kill_popups(run=subprocess.run) -> List[str]:
    """Close notification daemons and update / upgrade / crash dialogs that are
    running; returns the names of those that were."""
    closed: List[str] = []
    found = []
    for name in NAMES:
        found.append((name, ["pkill", "-x", name]))
    for name, pattern in SCRIPTS.items():
        found.append((name, ["pkill", "-f", pattern]))
    for name, cmd in found:
        r = _quiet(run, cmd, timeout=5, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        if r is not None and r.returncode == 0 and name not in closed:
            closed.append(name)
    return closed


def disable_sources(home: Path, run=subprocess.run, autostart_dir: Path = Path("/etc/xdg/autostart")) -> List[str]:
    """Stop the desktop from launching those dialogs for this user; returns what
    changed (empty when everything was already off)."""
    done: List[str] = []
    for entry in AUTOSTART_HIDE:
        if not (autostart_dir / entry).exists():
            continue                    # not installed on this desktop
        mine = home / ".config" / "autostart" / entry
        if mine.exists():
            continue                    # the user's own entry, or ours from an earlier start
        try:
            mine.parent.mkdir(parents=True, exist_ok=True)
            mine.write_text(_HIDDEN_ENTRY.format(name=entry.rsplit(".", 1)[0]))
            done.append(f"{entry} at login")
        except OSError:
            pass

    listed = _quiet(run, ["systemctl", "--user", "list-unit-files", "--no-legend", *UNIT_PATTERNS],
                    capture_output=True, text=True)
    if listed is not None and listed.returncode == 0:
        units = [f[0] for f in (line.split() for line in (listed.stdout or "").splitlines())
                 if len(f) >= 2 and f[1] != "masked"]
        if units:
            masked = _quiet(run, ["systemctl", "--user", "mask", "--now", *units],
                            timeout=20, capture_output=True, text=True)
            if masked is not None and masked.returncode == 0:
                done.append("units " + ", ".join(units))

    for key, value in NOTIFIER_KEYS:     # the schema exists only where update-notifier does
        _quiet(run, ["gsettings", "set", "com.ubuntu.update-notifier", key, value], timeout=5, capture_output=True)
    return done


def wake_screensaver(popen=subprocess.Popen) -> None:
    """A screensaver that is already showing goes away (once, at start)."""
    try:
        popen(["xdg-screensaver", "reset"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError:
        pass
