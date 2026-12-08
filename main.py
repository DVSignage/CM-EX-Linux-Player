#!/usr/bin/env python3
"""
CM:EX Linux Player — entry point.

All behaviour lives in the `cmx` package (see README.md "Architecture").
Run directly (`python3 main.py`) or via the systemd unit; the exit status is
0 for a clean stop, including the CMS's restart_service (systemd's
Restart=always starts the player again).
"""

import asyncio
import logging
import sys

from cmx import VERSION
from cmx.config import DEFAULT_CONFIG_DIR, Paths, Settings, load_config
from cmx.telemetry import install_crash_hook, write_crash_marker

log = logging.getLogger("player")


def setup_logging(level: str) -> None:
    """The player's own lines at `level`. httpx logs every request at INFO, the
    heartbeat every 0.65 s: 5,600 lines an hour, 92 % of the log on a player PC.
    Those show only at DEBUG; failed requests are logged by the player itself."""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    chosen = getattr(logging, level, logging.INFO)
    logging.getLogger().setLevel(chosen)
    quiet = logging.NOTSET if chosen <= logging.DEBUG else logging.WARNING
    for name in ("httpx", "httpcore"):
        logging.getLogger(name).setLevel(quiet)


def main() -> None:
    setup_logging("INFO")
    settings = Settings.from_dict(load_config())
    setup_logging(settings.log_level)
    log.info(f"CM:EX Linux Player {VERSION}")

    paths = Paths(DEFAULT_CONFIG_DIR)
    paths.ensure()
    install_crash_hook(paths.crash_dir, VERSION)

    from cmx.player import Player   # after logging is configured

    try:
        code = asyncio.run(Player(settings, paths).run())
    except KeyboardInterrupt:
        code = 0
    except Exception as e:
        write_crash_marker(paths.crash_dir, VERSION, e)
        log.error(f"Fatal error: {e}", exc_info=True)
        code = 1
    sys.exit(code)


if __name__ == "__main__":
    main()
