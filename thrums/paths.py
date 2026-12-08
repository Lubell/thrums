"""Per-user folders, following the XDG Base Directory specification."""

from __future__ import annotations

import os
from pathlib import Path

APP = "thrums"


def _xdg(var: str, fallback: str) -> Path:
    value = os.environ.get(var, "")
    base = Path(value) if value and Path(value).is_absolute() else Path.home() / fallback
    return base / APP


def config_dir() -> Path:
    """``$XDG_CONFIG_HOME/thrums`` (default ``~/.config/thrums``)."""
    return _xdg("XDG_CONFIG_HOME", ".config")


def state_dir() -> Path:
    """``$XDG_STATE_HOME/thrums`` (default ``~/.local/state/thrums``)."""
    return _xdg("XDG_STATE_HOME", ".local/state")


def user_looms_dir() -> Path:
    return config_dir() / "looms"


def user_yarns_dir() -> Path:
    return config_dir() / "yarns"
