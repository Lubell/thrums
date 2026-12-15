"""Per-user folders (thrums/paths.py, DECISIONS 2026-12-15, M0).

Moving to platformdirs must not move anyone's settings, looms, yarns, logs or recovery
files on Linux: these are the exact folders Thrums used before.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

from thrums import paths

linux_only = pytest.mark.skipif(not sys.platform.startswith("linux"), reason="Linux folders")


@pytest.fixture
def home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)
    monkeypatch.delenv("XDG_STATE_HOME", raising=False)
    return tmp_path


@linux_only
def test_the_default_linux_folders_are_unchanged(home: Path) -> None:
    assert paths.config_dir() == home / ".config" / "thrums"
    assert paths.state_dir() == home / ".local" / "state" / "thrums"
    assert paths.user_looms_dir() == home / ".config" / "thrums" / "looms"
    assert paths.user_yarns_dir() == home / ".config" / "thrums" / "yarns"


@linux_only
def test_absolute_xdg_folders_are_followed(
    home: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "st"))
    assert paths.config_dir() == tmp_path / "cfg" / "thrums"
    assert paths.state_dir() == tmp_path / "st" / "thrums"
    assert paths.user_yarns_dir() == tmp_path / "cfg" / "thrums" / "yarns"


@linux_only
@pytest.mark.parametrize("value", ["", "   ", "relative/folder"])
def test_empty_or_relative_xdg_folders_are_ignored(
    home: Path, monkeypatch: pytest.MonkeyPatch, value: str
) -> None:
    monkeypatch.setenv("XDG_CONFIG_HOME", value)
    monkeypatch.setenv("XDG_STATE_HOME", value)
    assert paths.config_dir() == home / ".config" / "thrums"
    assert paths.state_dir() == home / ".local" / "state" / "thrums"


def test_the_folders_are_absolute_and_never_clash(home: Path) -> None:
    # On macOS settings and state share one folder; what each keeps there must not clash.
    folders = [
        paths.config_dir() / "settings.json",
        paths.user_looms_dir(),
        paths.user_yarns_dir(),
        paths.state_dir() / "logs",
        paths.state_dir() / "recovery",
    ]
    assert all(f.is_absolute() for f in folders)
    assert len(set(folders)) == len(folders)


def test_absolute_xdg_folders_are_followed_on_every_system(
    home: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "st"))
    # Compared as text: Windows paths compare equal whatever the case.
    assert str(paths.config_dir()) == str(tmp_path / "cfg" / "thrums")
    assert str(paths.state_dir()) == str(tmp_path / "st" / "thrums")
