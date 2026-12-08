"""The player's log stays readable and small.

On a player PC 92 % of the log was httpx's one line per request, the heartbeat
every 0.65 s: 5,600 lines an hour and 22 MB a day of journal and syslog.
"""

import logging

import main
from ndi import engine


def _restore(names):
    saved = {n: logging.getLogger(n).level for n in names}
    root = logging.getLogger().level
    return saved, root


def test_request_lines_are_hidden_at_info():
    saved, root = _restore(["httpx", "httpcore"])
    try:
        main.setup_logging("INFO")
        assert not logging.getLogger("httpx").isEnabledFor(logging.INFO)
        assert not logging.getLogger("httpcore").isEnabledFor(logging.INFO)
        assert logging.getLogger("httpx").isEnabledFor(logging.WARNING)
        assert logging.getLogger("player").isEnabledFor(logging.INFO)
    finally:
        for n, lvl in saved.items():
            logging.getLogger(n).setLevel(lvl)
        logging.getLogger().setLevel(root)


def test_request_lines_come_back_at_debug():
    saved, root = _restore(["httpx", "httpcore"])
    try:
        main.setup_logging("DEBUG")
        assert logging.getLogger("httpx").isEnabledFor(logging.INFO)
    finally:
        for n, lvl in saved.items():
            logging.getLogger(n).setLevel(lvl)
        logging.getLogger().setLevel(root)


def test_ndi_sources_are_logged_only_when_they_change(caplog):
    engine._last_sources = None
    with caplog.at_level("INFO", logger="player.ndi"):
        assert engine.note_sources([]) is True
        assert engine.note_sources([]) is False          # every 30 s, same answer
        assert engine.note_sources(["CAM 1"]) is True
        assert engine.note_sources(["CAM 1"]) is False
    assert caplog.text.count("[NDI] Found") == 2
