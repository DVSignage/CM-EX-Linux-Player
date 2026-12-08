"""The player keeps its own storage in check (cmx/housekeeping.py).

On a player PC a week of kiosk crashes left 84 GB of Chromium metrics files and
6.7 GB of crash reports, and nothing noticed until the disk was half full.
"""

import asyncio
import os
from collections import namedtuple
from pathlib import Path

from cmx import faults as F
from cmx import housekeeping as hk
from cmx import player as player_module

NOW = 2_000_000_000.0
HOUR, DAY = 3600, 86400
MB = 1024 * 1024
Usage = namedtuple("Usage", "total used free")


def put(path: Path, size: int = 100, age: float = 0) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"x" * size)
    os.utime(path, (NOW - age, NOW - age))
    return path


# --- Chromium leftovers ------------------------------------------------------

def test_old_metrics_and_crash_reports_are_removed(tmp_path):
    prof = tmp_path / "kiosk-profile"
    old_pma = put(prof / "BrowserMetrics" / "BrowserMetrics-A.pma", 400, age=2 * DAY)
    new_pma = put(prof / "BrowserMetrics" / "BrowserMetrics-B.pma", 400, age=HOUR)
    old_dump = put(prof / "Crash Reports" / "completed" / "a.dmp", 300, age=8 * DAY)
    new_dump = put(prof / "Crash Reports" / "new" / "b.dmp", 300, age=DAY)
    # Chromium's own files: never touched, however old
    spare = put(prof / "BrowserMetrics-spare.pma", 400, age=30 * DAY)
    settings = put(prof / "Crash Reports" / "settings.dat", 40, age=30 * DAY)
    prefs = put(prof / "Default" / "Preferences", 50, age=100 * DAY)

    removed, freed = hk.prune_chromium([prof, tmp_path / "not-there"], now=NOW)

    assert (removed, freed) == (2, 700)
    assert not old_pma.exists() and not old_dump.exists()
    assert all(p.exists() for p in (new_pma, new_dump, spare, settings, prefs))


def test_a_crash_loop_is_held_to_a_size_budget(tmp_path):
    # Hundreds of fresh 4 MB metrics files an hour: age alone would keep a day's
    # worth (13 GB on the player PC). The newest files within the budget stay.
    prof = tmp_path / "chromium"
    files = [put(prof / "BrowserMetrics" / f"BrowserMetrics-{i:03}.pma", 4 * MB, age=i * 60)
             for i in range(40)]                       # 160 MB, all under an hour old
    removed, freed = hk.prune_chromium([prof], now=NOW)
    kept = [f for f in files if f.exists()]
    assert sum(f.stat().st_size for f in kept) <= hk.METRICS_BUDGET
    assert kept == files[:len(kept)]                   # the newest ones
    assert removed == 40 - len(kept) and freed == removed * 4 * MB


def test_chromium_dirs_follow_the_snap_profiles(tmp_path):
    wrapper = tmp_path / "chromium-browser"
    wrapper.write_text('#!/bin/sh\nexec /snap/bin/chromium "$@"\n')
    home = tmp_path / "home"
    base = home / ".config" / "signage-player"
    dirs = hk.chromium_dirs(str(wrapper), base / "kiosk-profile", base / "chromium-profile", home=home)
    common = home / "snap" / "chromium" / "common"
    # where the kiosk writes, and the snap's default profile, where the 84 GB landed
    assert set(dirs) >= {common / "kiosk-profile", common / "chromium-profile", common / "chromium"}


def test_chromium_dirs_without_chromium(tmp_path):
    base = tmp_path / ".config" / "signage-player"
    assert hk.chromium_dirs(None, base / "kiosk-profile", base / "chromium-profile", home=tmp_path) == []


# --- partial downloads -------------------------------------------------------

def test_abandoned_partial_downloads_are_removed(tmp_path):
    cache = tmp_path / "cache"
    stale = put(cache / "c1.mp4.tmp", 500, age=8 * DAY)
    resuming = put(cache / "c2.mp4.tmp", 500, age=HOUR)        # may still be resumed
    media = put(cache / "c3.mp4", 500, age=90 * DAY)           # the cache's own business
    assert hk.prune_partials(cache, now=NOW) == (1, 500)
    assert not stale.exists() and resuming.exists() and media.exists()
    assert hk.prune_partials(tmp_path / "no-cache", now=NOW) == (0, 0)


# --- low disk ----------------------------------------------------------------

def test_low_disk_is_reported_below_five_percent_or_two_gb():
    gb = 1024 ** 3
    assert hk.low_disk("/", usage=lambda p: Usage(233 * gb, 17 * gb, 204 * gb)) is None
    msg = hk.low_disk("/", usage=lambda p: Usage(233 * gb, 222 * gb, 11 * gb))      # 4.7 %
    assert msg == F.disk_message(11 * gb, 233 * gb)
    assert "11.0 GB free" in msg
    assert hk.low_disk("/", usage=lambda p: Usage(32 * gb, 30.5 * gb, 1.5 * gb))    # under 2 GB
    assert hk.low_disk("/", usage=lambda p: Usage(32 * gb, 29 * gb, 3 * gb)) is None


def test_low_disk_survives_an_unreadable_path():
    def broken(path):
        raise OSError("gone")
    assert hk.low_disk("/nowhere", usage=broken) is None


def test_disk_fault_ranks_after_the_cache():
    assert F.ORDER.index(F.DISK) == F.ORDER.index(F.CACHE_FULL) + 1


# --- the player's loop -------------------------------------------------------

def test_the_player_tidies_up_and_warns_about_a_full_disk(tmp_path, monkeypatch, caplog):
    from test_p2 import make
    tidied = [(3, 12 * MB), (0, 0), (0, 0), (0, 0)]
    disk = ["Storage almost full: 1.0 GB free (3 %)"] * 2 + [None] * 10
    seen = []

    monkeypatch.setattr(hk, "tidy", lambda *a, **k: tidied.pop(0) if tidied else (0, 0))
    monkeypatch.setattr(hk, "low_disk", lambda *a, **k: disk.pop(0) if disk else None)
    monkeypatch.setattr(player_module, "HOUSEKEEPING_INTERVAL", 0.01)

    async def go():
        p, _, _ = make(tmp_path)
        task = asyncio.ensure_future(p._housekeeping_loop())
        for _ in range(100):
            await asyncio.sleep(0.005)
            seen.append(p.faults.has(F.DISK))
            if len(disk) < 8:
                break
        p.request_stop()
        await asyncio.wait_for(task, 2)              # the loop ends with the player
        return p

    with caplog.at_level("INFO", logger="player"):
        p = asyncio.run(go())
    assert "[STORAGE] removed 3 files (12 MB)" in caplog.text
    assert caplog.text.count("Storage almost full") == 1      # once, not every hour
    assert True in seen and not p.faults.has(F.DISK)          # set, then cleared
