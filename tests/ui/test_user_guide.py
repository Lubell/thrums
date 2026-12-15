"""The user guide (docs/user/) cannot drift from the app (DECISIONS 2026-12-15).

Every menu path the guide writes in bold, such as **View > Text Size > Large**, must
exist in the menus, and a shortcut written right after one, such as
**File > Save** (Ctrl+S), must be that command's shortcut.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from PySide6.QtWidgets import QMenu
from pytestqt.qtbot import QtBot

from tests.ui.gui import open_window
from thrums.ui.application import ThrumsApp
from thrums.ui.main_window import MainWindow

ROOT = Path(__file__).resolve().parents[2]
GUIDE = sorted((ROOT / "docs" / "user").glob("*.md"))
PAGES = [*GUIDE, ROOT / "README.md"]

# **File > Save**, optionally followed by " (Ctrl+S)" or " (or press **Ctrl+S**)".
MENU_PATH = re.compile(
    r"\*\*(?P<path>[A-Z][^*\n]*? > [^*\n]+?)\*\*"
    r"(?:\s*\((?:or press )?\**(?P<keys>[^)*]+?)\**\))?"
)
SHORTCUT = re.compile(r"^(?:(?:Ctrl|Shift|Alt)\+)+\S+$|^F\d+$")


def menu_paths(window: MainWindow) -> dict[str, set[str]]:
    """Every menu path in the window ("File > Open Recent" and its items), with the
    shortcuts of its command."""
    paths: dict[str, set[str]] = {}

    def walk(menu: QMenu, prefix: list[str]) -> None:
        menu.aboutToShow.emit()
        for action in menu.actions():
            if action.isSeparator():
                continue
            path = [*prefix, action.text().replace("&", "")]
            keys = {k.toString() for k in action.shortcuts() if not k.isEmpty()}
            paths[" > ".join(path)] = keys
            sub = action.menu()
            if isinstance(sub, QMenu):
                walk(sub, path)

    for action in window.menuBar().actions():
        menu = action.menu()
        assert isinstance(menu, QMenu)
        walk(menu, [action.text().replace("&", "")])
    return paths


def written_paths(text: str) -> list[tuple[str, str | None]]:
    return [(m["path"], m["keys"]) for m in MENU_PATH.finditer(text)]


def problems(text: str, paths: dict[str, set[str]]) -> list[str]:
    out = []
    for path, keys in written_paths(text):
        if path not in paths:
            out.append(f"no such menu command: {path}")
            continue
        for key in (k.strip() for k in (keys or "").split(" or ")):
            if SHORTCUT.match(key) and key not in paths[path]:
                out.append(
                    f"{path} is not {key} (it is {', '.join(sorted(paths[path])) or 'none'})"
                )
    return out


@pytest.fixture
def paths(thrums_app: ThrumsApp, qtbot: QtBot) -> dict[str, set[str]]:
    return menu_paths(open_window(thrums_app, qtbot))


def test_the_guide_is_there() -> None:
    names = {p.name for p in GUIDE}
    assert {"README.md", "install.md", "first-draft.md", "the-screen.md"} <= names


@pytest.mark.parametrize(
    "page", PAGES, ids=lambda p: p.name if p.parent.name == "user" else "repo README"
)
def test_every_menu_path_in_the_guide_exists(page: Path, paths: dict[str, set[str]]) -> None:
    assert problems(page.read_text(encoding="utf-8"), paths) == []


def test_the_guide_mentions_many_menu_paths() -> None:
    """The check sees the guide's paths (it would pass vacuously if the pattern broke)."""
    found = {p for page in GUIDE for p, _ in written_paths(page.read_text(encoding="utf-8"))}
    assert len(found) >= 25
    assert "View > Text Size > Large" in found
    assert "File > Print Loom Cards..." in found


def test_the_menu_path_check_finds_what_it_should(paths: dict[str, set[str]]) -> None:
    text = (
        "Choose **File > Save** (Ctrl+S), then **File > Print Cards...**, "
        "**View > Sidebar** (Ctrl+J) and **View > Text Size > Larger**. "
        "**File > Save** (or press **Ctrl+S**)."
    )
    assert problems(text, paths) == [
        "no such menu command: File > Print Cards...",
        "View > Sidebar is not Ctrl+J (it is Ctrl+B)",
    ]
