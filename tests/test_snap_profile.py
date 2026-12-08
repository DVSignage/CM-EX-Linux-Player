"""Where a snap Chromium's profile goes (cmx/browser.py: profile_dir_for).

A snap may not write hidden folders such as ~/.config. Handed a profile there,
Chromium stops with "Failed To Create Data Directory" and, with no screen to
show that on, crashes (SIGTRAP): on a player PC that was 18 000 crash loops in a
week, a dark screen and 90 GB of crash reports.
"""

from pathlib import Path

from cmx.browser import profile_dir_for

WANTED = Path("/home/dvsi/.config/signage-player/kiosk-profile")

# Ubuntu's chromium-browser package: a script that runs the snap
UBUNTU_WRAPPER = """#!/bin/sh

if ! [ -x /snap/bin/chromium ]; then
    echo "" >&2
    echo "Command '$0' requires the chromium snap to be installed." >&2
    echo "Please install it with:" >&2
    echo "" >&2
    echo "snap install chromium" >&2
    echo "" >&2
    exit 1
fi

exec /snap/bin/chromium "$@"
"""


def snap_profile():
    return Path.home() / "snap" / "chromium" / "common" / "kiosk-profile"


def test_ubuntu_chromium_browser_wrapper_is_the_snap(tmp_path):
    exe = tmp_path / "chromium-browser"
    exe.write_text(UBUNTU_WRAPPER)
    assert profile_dir_for(str(exe), WANTED) == snap_profile()


def test_snap_binary_and_snap_link(tmp_path):
    assert profile_dir_for("/snap/bin/chromium", WANTED) == snap_profile()
    link = tmp_path / "chromium"
    link.symlink_to("/usr/bin/snap")          # /snap/bin/chromium -> /usr/bin/snap
    assert profile_dir_for(str(link), WANTED) == snap_profile()


def test_a_real_chromium_keeps_the_profile_it_was_given(tmp_path):
    # Debian's chromium, a PPA build or Chrome: an ELF binary, or a launcher
    # script that has nothing to do with snaps
    elf = tmp_path / "chromium"
    elf.write_bytes(b"\x7fELF\x02\x01\x01" + b"\0" * 64)
    assert profile_dir_for(str(elf), WANTED) == WANTED
    launcher = tmp_path / "google-chrome"
    launcher.write_text('#!/bin/bash\nexec -a "$0" /opt/google/chrome/chrome "$@"\n')
    assert profile_dir_for(str(launcher), WANTED) == WANTED


def test_an_unreadable_executable_keeps_the_profile(tmp_path):
    assert profile_dir_for(str(tmp_path / "missing"), WANTED) == WANTED
