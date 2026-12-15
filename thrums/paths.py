"""Per-user folders, from platformdirs (DECISIONS 2026-12-15, M0).

On Linux these are exactly the XDG Base Directory folders Thrums has always used
(tests/test_paths.py holds them):

- settings, your looms and yarns: ``$XDG_CONFIG_HOME/thrums`` (default ``~/.config/thrums``)
- logs and recovery files: ``$XDG_STATE_HOME/thrums`` (default ``~/.local/state/thrums``)

An XDG variable that is empty or not an absolute path is ignored, as the specification
says. On Windows and macOS, platformdirs gives each system's usual folders, under the
name "Thrums" (for example ``%LOCALAPPDATA%\\Thrums`` and
``~/Library/Application Support/Thrums``).
"""

from __future__ import annotations

import sys
from pathlib import Path

import platformdirs

# Lowercase on Linux (and in the browser), as always; capitalized where folders usually are.
APP = "Thrums" if sys.platform in ("win32", "darwin") else "thrums"


def config_dir() -> Path:
    """Settings and the user's own looms and yarns."""
    return Path(platformdirs.user_config_dir(APP, appauthor=False))


def state_dir() -> Path:
    """Logs and crash recovery files."""
    return Path(platformdirs.user_state_dir(APP, appauthor=False))


def user_looms_dir() -> Path:
    return config_dir() / "looms"


def user_yarns_dir() -> Path:
    return config_dir() / "yarns"
