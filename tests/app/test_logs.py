"""Log files (SPEC 14.2): rotating, size-capped, local only."""

from __future__ import annotations

import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path

from thrums.app import logs


def test_setup_logging_writes_to_the_state_folder(isolated_xdg: Path) -> None:
    path = logs.setup_logging()
    assert path == isolated_xdg / "state" / "thrums" / "logs" / "thrums.log"
    logging.getLogger("thrums.test").warning("hello log")
    assert "hello log" in path.read_text(encoding="utf-8")


def test_setup_logging_is_idempotent_and_capped() -> None:
    logs.setup_logging()
    logs.setup_logging()
    handlers = [
        h
        for h in logging.getLogger().handlers
        if isinstance(h, RotatingFileHandler) and Path(h.baseFilename) == logs.log_path()
    ]
    assert len(handlers) == 1
    assert handlers[0].maxBytes == logs.MAX_BYTES
    assert handlers[0].backupCount == logs.BACKUPS
