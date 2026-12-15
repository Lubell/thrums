"""Per-user folders, from platformdirs (DECISIONS 2026-12-15, M0).

On Linux these are exactly the XDG Base Directory folders Thrums has always used
(tests/test_paths.py holds them):

- settings, your looms and yarns: ``$XDG_CONFIG_HOME/thrums`` (default ``~/.config/thrums``)
- logs and recovery files: ``$XDG_STATE_HOME/thrums`` (default ``~/.local/state/thrums``)

An XDG variable that is empty or not an absolute path is ignored, as the specification
says. An absolute one is followed on every system, with the folder named "thrums" (the
tests rely on it to keep their files in a temporary folder). Otherwise, on Windows and
macOS, platformdirs gives each system's usual folders, under the name "Thrums":

- Windows: settings, looms and yarns in ``%APPDATA%\\Thrums`` (roaming), logs and
  recovery files in ``%LOCALAPPDATA%\\Thrums``;
- macOS: both in ``~/Library/Application Support/Thrums``.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import platformdirs

# Lowercase on Linux (and in the browser), as always; capitalized where folders usually are.
APP = "Thrums" if sys.platform in ("win32", "darwin") else "thrums"


def _xdg(var: str) -> Path | None:
    """The XDG folder, when set; named "thrums" on every system, as XDG folders are."""
    value = os.environ.get(var, "")
    return Path(value) / "thrums" if value and Path(value).is_absolute() else None


def config_dir() -> Path:
    """Settings and the user's own looms and yarns."""
    return _xdg("XDG_CONFIG_HOME") or Path(
        platformdirs.user_config_dir(APP, appauthor=False, roaming=True)
    )


def state_dir() -> Path:
    """Logs and crash recovery files."""
    return _xdg("XDG_STATE_HOME") or Path(platformdirs.user_state_dir(APP, appauthor=False))


def user_looms_dir() -> Path:
    return config_dir() / "looms"


def user_yarns_dir() -> Path:
    return config_dir() / "yarns"
