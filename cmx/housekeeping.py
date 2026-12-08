"""
The player keeps its own storage in check.

An unattended screen runs for months and nobody looks at its disk. On a player
PC a week of kiosk crashes left 84 GB of Chromium metrics files and 6.7 GB of
crash reports behind, about 13 GB a day, before anyone noticed. Run hourly by
the player (cmx/player.py, _housekeeping_loop):

- prune_chromium(): in each Chromium data folder, the metrics files
  (BrowserMetrics/*.pma) and crash reports (Crash Reports/<sub>/...) are kept
  for a limited time and within a size budget, newest first. Nothing else in a
  profile is touched.
- prune_partials(): partial downloads (*.tmp) in the media cache that nobody
  resumed for a week. The media itself is the cache's business (cmx/cache.py).
- low_disk(): a fault line for the CMS before the disk is full (cmx/faults.py).

System logs (journald, syslog) are capped by the installer instead, since that
needs root (install.sh, limit_log_storage).
"""

import shutil
import time
from pathlib import Path
from typing import Callable, Iterable, List, Optional, Tuple

from . import faults as F
from .browser import _is_snap, find_chromium

HOUR, DAY = 3600, 86400
MB = 1024 * 1024

METRICS_MAX_AGE = DAY
METRICS_BUDGET = 64 * MB
CRASH_MAX_AGE = 7 * DAY
CRASH_BUDGET = 128 * MB
PARTIAL_MAX_AGE = 7 * DAY
LOW_DISK_PERCENT = 5.0
LOW_DISK_BYTES = 2 * 1024 ** 3

Removed = Tuple[int, int]          # (files, bytes)


def _prune(files: Iterable[Path], max_age: float, budget: Optional[int], now: float) -> Removed:
    """Delete files older than max_age, then the oldest beyond the size budget."""
    found = []
    for f in files:
        try:
            st = f.stat()
        except OSError:
            continue
        found.append((st.st_mtime, st.st_size, f))
    found.sort(key=lambda t: t[0], reverse=True)          # newest first
    kept_bytes, removed, freed = 0, 0, 0
    for mtime, size, f in found:
        if now - mtime <= max_age and (budget is None or kept_bytes + size <= budget):
            kept_bytes += size
            continue
        try:
            f.unlink()
            removed += 1
            freed += size
        except OSError:
            pass
    return removed, freed


def _metrics_files(profile: Path) -> List[Path]:
    try:
        return [f for f in (profile / "BrowserMetrics").glob("*.pma") if f.is_file()]
    except OSError:
        return []


def _crash_files(profile: Path) -> List[Path]:
    # Reports live in completed/, new/, pending/, attachments/<id>/; the folder's
    # own settings.dat (crashpad's settings) is left alone
    folder = profile / "Crash Reports"
    try:
        return [f for f in folder.rglob("*") if f.is_file() and f.parent != folder]
    except OSError:
        return []


def prune_chromium(profiles: Iterable[Path], now: Optional[float] = None) -> Removed:
    now = time.time() if now is None else now
    removed = freed = 0
    for profile in profiles:
        for files, max_age, budget in ((_metrics_files(profile), METRICS_MAX_AGE, METRICS_BUDGET),
                                       (_crash_files(profile), CRASH_MAX_AGE, CRASH_BUDGET)):
            n, b = _prune(files, max_age, budget, now)
            removed += n
            freed += b
    return removed, freed


def chromium_dirs(exe: Optional[str], kiosk_profile: Path, browser_profile: Path,
                  home: Optional[Path] = None) -> List[Path]:
    """Every Chromium data folder the player's browsers write: the kiosk's and the
    browser window's profiles, and the default profile Chromium falls back to."""
    if not exe:
        return []
    home = Path.home() if home is None else home
    if _is_snap(exe):
        # as profile_dir_for places them, plus the snap's own default profile
        common = home / "snap" / "chromium" / "common"
        return [common / kiosk_profile.name, common / browser_profile.name, common / "chromium"]
    return [kiosk_profile, browser_profile, home / ".config" / "chromium"]


def prune_partials(cache_dir: Path, now: Optional[float] = None) -> Removed:
    now = time.time() if now is None else now
    try:
        files = [f for f in cache_dir.glob("*.tmp") if f.is_file()]
    except OSError:
        return 0, 0
    return _prune(files, PARTIAL_MAX_AGE, None, now)


def tidy(paths, exe: Optional[str] = None, home: Optional[Path] = None,
         now: Optional[float] = None) -> Removed:
    """One housekeeping pass over everything above; (files, bytes) removed."""
    exe = find_chromium() if exe is None else exe
    profiles = chromium_dirs(exe, paths.kiosk_profile, paths.browser_profile, home=home)
    a = prune_chromium(profiles, now=now)
    b = prune_partials(paths.cache_dir, now=now)
    return a[0] + b[0], a[1] + b[1]


def low_disk(path: str, usage: Callable = shutil.disk_usage) -> Optional[str]:
    """The fault line when the disk holding `path` is nearly full, else None."""
    try:
        u = usage(path)
    except OSError:
        return None
    if u.total <= 0:
        return None
    if u.free < LOW_DISK_BYTES or 100.0 * u.free / u.total < LOW_DISK_PERCENT:
        return F.disk_message(u.free, u.total)
    return None
