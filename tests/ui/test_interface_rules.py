"""Interface and text rules for weavers who are new to software, have weaker eyesight or
less precise hand control (DECISIONS 2026-12-14). Part of scripts/check.sh.

When a rule fails, fix the interface or the text, not the rule. A rule that seems wrong
is a question for the user.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterator

import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QAction, QFontInfo
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (
    QAbstractButton,
    QAbstractSpinBox,
    QComboBox,
    QDialog,
    QLabel,
    QLineEdit,
    QMenu,
    QPushButton,
    QToolButton,
    QWidget,
)
from pytestqt.qtbot import QtBot

from tests.helpers import load_fixture
from tests.ui.gui import open_window
from tests.user_text import JARGON_ALLOWED, grade_level, jargon_in, user_texts
from thrums.app.settings import DEFAULT_CELL, Settings
from thrums.ui.application import ThrumsApp
from thrums.ui.cards_pdf import CARD_FONT_SIZES
from thrums.ui.dialogs.blocks import BlocksDialog
from thrums.ui.dialogs.colors import ColorDialog, ReplaceColorDialog, SequenceDialog
from thrums.ui.dialogs.export_image import ExportImageDialog
from thrums.ui.dialogs.loom_browser import ChooseLoomDialog
from thrums.ui.dialogs.loom_editor import LoomEditor
from thrums.ui.dialogs.new_draft import NewDraftDialog
from thrums.ui.dialogs.resize import ResizeDialog
from thrums.ui.dialogs.transform import Kind, TransformDialog
from thrums.ui.dialogs.yarn_browser import YarnBrowser
from thrums.ui.dialogs.yarn_editor import YarnEditor
from thrums.ui.main_window import MainWindow
from thrums.ui.overlay import OVERLAY_FONT_PX, canvas_keys
from thrums.ui.render import NUMERAL_SIZE

MIN_TEXT_PX = 14  # the interface's body text; nothing smaller
MIN_CARD_TEXT_PT = 10  # printed loom cards, read at the loom
MIN_TARGET_PX = 24  # WCAG 2.2 target size (minimum), 2.5.8
MAX_GRADE = 8.0  # Flesch-Kincaid grade of each error or warning message


# ---------------------------------------------------------------- text


def test_no_programmer_words_in_user_text() -> None:
    found = [
        f"{t.where}: {words} in {t.text!r}"
        for t in user_texts()
        for words in [jargon_in(t.text)]
        if words and not any((w, t.where.split(":")[0]) in JARGON_ALLOWED for w in words)
    ]
    assert found == []


def test_error_and_warning_messages_read_at_about_grade_8() -> None:
    hard = [
        f"{t.where}: grade {grade_level(t.text):.1f}: {t.text!r}"
        for t in user_texts()
        if t.warning and grade_level(t.text) > MAX_GRADE
    ]
    assert hard == []


def test_the_text_checks_find_what_they_should() -> None:
    texts = user_texts()
    assert len(texts) > 500
    assert any(t.text == "Save the changes to {} before closing?" for t in texts)
    assert jargon_in("value must not be None") == ["None"]
    assert jargon_in("none of the shafts") == []
    assert jargon_in("bad JSON object") == ["JSON"]
    assert grade_level("The file is damaged.") < 4
    assert grade_level("Unsupported serialization configuration incompatibility.") > 12


# ---------------------------------------------------------------- reachability


def _menu_actions(window: MainWindow) -> set[object]:
    found: set[object] = set()

    def walk(menu: QMenu) -> None:
        for action in menu.actions():
            sub = action.menu()
            if isinstance(sub, QMenu):
                walk(sub)
            elif not action.isSeparator():
                found.add(action)

    for top in window.menuBar().actions():
        sub = top.menu()
        if isinstance(sub, QMenu):
            walk(sub)
    return found


def test_every_action_is_in_a_menu(thrums_app: ThrumsApp, qtbot: QtBot) -> None:
    w = open_window(thrums_app, qtbot)
    in_menus = _menu_actions(w)
    missing = [name for name, a in w.actions_by_name.items() if a not in in_menus]
    assert missing == []
    stray = [a.text() for a in w.actions() if a not in in_menus and not a.isSeparator()]
    assert stray == []  # no action that only a shortcut reaches


def test_menu_access_keys_are_unique(thrums_app: ThrumsApp, qtbot: QtBot) -> None:
    """Alt+letter opens a menu and a letter picks an item. Two items sharing a letter
    only move between them, so the keyboard alone can't choose either."""
    w = open_window(thrums_app, qtbot)
    problems: list[str] = []

    def check(where: str, actions: list[QAction]) -> None:
        seen: dict[str, str] = {}
        for action in actions:
            if action.isSeparator():
                continue
            match = re.search(r"&(\w)", action.text())
            if match is None:
                problems.append(f"{where}: {action.text()!r} has no access key")
            else:
                letter = match.group(1).lower()
                if letter in seen:
                    problems.append(f"{where}: {seen[letter]!r} and {action.text()!r}")
                seen[letter] = action.text()
            sub = action.menu()
            if isinstance(sub, QMenu):
                check(f"{where} > {action.text()}", sub.actions())

    check("menu bar", w.menuBar().actions())
    assert problems == []


def test_the_keyboard_alone_reaches_a_menu_item(thrums_app: ThrumsApp, qtbot: QtBot) -> None:
    w = open_window(thrums_app, qtbot)
    asked: list[bool] = []
    w.ask_cards_path = lambda: asked.append(True)  # type: ignore[method-assign]
    w.activateWindow()
    qtbot.waitUntil(w.isActiveWindow)
    w.canvas.setFocus()
    QTest.keyClick(w.canvas, Qt.Key.Key_F, Qt.KeyboardModifier.AltModifier)  # the File menu
    popup = thrums_app.qapp.activePopupWidget()
    assert isinstance(popup, QMenu)
    QTest.keyClick(popup, Qt.Key.Key_C)  # Export Loom Cards...
    assert asked == [True]


# What each canvas key does, reachable without the keyboard.
CANVAS_KEY_EQUIVALENTS = {
    "Arrow keys": "pointing at a cell",
    "Tab, Shift+Tab": "pointing at a cell",
    "Space or Enter": "clicking a cell",
    "Delete": "tool_erase",
    "Ctrl+wheel": "zoom_in",
    "Middle drag": "scroll bars",
}


def test_every_canvas_key_has_a_menu_or_mouse_equivalent(
    thrums_app: ThrumsApp, qtbot: QtBot
) -> None:
    w = open_window(thrums_app, qtbot)
    assert sorted(k for k, _ in canvas_keys()) == sorted(CANVAS_KEY_EQUIVALENTS)
    in_menus = _menu_actions(w)
    for equivalent in CANVAS_KEY_EQUIVALENTS.values():
        if equivalent in w.actions_by_name:
            assert w.actions_by_name[equivalent] in in_menus


def test_nothing_hides_behind_a_right_click(thrums_app: ThrumsApp, qtbot: QtBot) -> None:
    w = open_window(thrums_app, qtbot)
    for widget in w.findChildren(QWidget):
        policy = widget.contextMenuPolicy()
        assert policy.name in ("DefaultContextMenu", "NoContextMenu", "PreventContextMenu"), widget
        if policy.name == "DefaultContextMenu":
            cls = type(widget)
            overrides = "contextMenuEvent" in cls.__dict__ and cls.__module__.startswith("thrums")
            assert not overrides, f"{cls.__name__} has its own right-click menu"


def test_every_tool_button_has_a_tooltip(thrums_app: ThrumsApp, qtbot: QtBot) -> None:
    w = _open_everything(thrums_app, qtbot)
    missing = [
        b.objectName() or b.text() or repr(b)
        for b in w.findChildren(QAbstractButton)
        if b.isVisible() and (isinstance(b, QToolButton) or not b.text()) and not b.toolTip()
    ]
    assert missing == []


# ---------------------------------------------------------------- sizes


def _open_everything(app: ThrumsApp, qtbot: QtBot) -> MainWindow:
    """A window with every sidebar section open."""
    w = open_window(app, qtbot, load_fixture("twill_2_2").draft)
    w.resize(1280, 900)
    for name in dir(w.sidebar):
        section = getattr(w.sidebar, name)
        if name.endswith("_section") and not section.header.isChecked():
            section.header.click()
    app.qapp.processEvents()
    return w


DIALOGS = [
    "New Draft",
    "Change Loom",
    "Edit Loom",
    "Resize",
    "Insert",
    "Repeat",
    "Export Image",
    "Substitute Blocks",
    "Color",
    "Replace Color",
    "Color Sequence",
    "Yarn Library",
    "New Yarn",
]


def _dialogs(w: MainWindow) -> Iterator[tuple[str, Callable[[], QDialog]]]:
    app, d = w.app, w.document.draft
    yield "New Draft", lambda: NewDraftDialog(app.library, None, w, looms_dir=app.looms_dir)
    yield "Change Loom", lambda: ChooseLoomDialog(app.library, d.loom.preset_id, w)
    yield "Edit Loom", lambda: LoomEditor(d.loom, w, looms_dir=app.looms_dir)
    yield "Resize", lambda: ResizeDialog(d, w)
    yield "Insert", lambda: TransformDialog(Kind.INSERT, d, None, w)
    yield "Repeat", lambda: TransformDialog(Kind.REPEAT, d, None, w)
    yield "Export Image", lambda: ExportImageDialog(d, w.canvas.options, parent=w)
    yield "Substitute Blocks", lambda: BlocksDialog(d, w)
    yield "Color", lambda: ColorDialog(d.palette[0].color, app.theme, w, title="Edit Color")
    yield "Replace Color", lambda: ReplaceColorDialog(d, 0, app.theme, w)
    yield "Color Sequence", lambda: SequenceDialog(d, app.theme, w)
    yield "Yarn Library", lambda: YarnBrowser(app.yarns, w)
    yield "New Yarn", lambda: YarnEditor(None, app.theme, w)


def _controls(root: QWidget) -> Iterator[QWidget]:
    for widget in root.findChildren(QWidget):
        if not widget.isVisible() or widget.objectName().startswith("qt_"):
            continue
        if isinstance(widget, (QAbstractButton, QComboBox, QAbstractSpinBox, QLineEdit)):
            yield widget


def _text_widgets(root: QWidget) -> Iterator[QWidget]:
    for widget in root.findChildren(QWidget):
        if widget.isVisible() and isinstance(
            widget, (QLabel, QAbstractButton, QComboBox, QAbstractSpinBox, QLineEdit)
        ):
            yield widget


def _small_text(root: QWidget) -> list[str]:
    return [
        f"{type(x).__name__} {x.objectName()!r}: {QFontInfo(x.font()).pixelSize()} px"
        for x in _text_widgets(root)
        if QFontInfo(x.font()).pixelSize() < MIN_TEXT_PX
    ]


def _small_targets(root: QWidget) -> list[str]:
    return [
        f"{type(x).__name__} {x.objectName() or getattr(x, 'text', lambda: '')()!r}: "
        f"{x.width()} x {x.height()} px"
        for x in _controls(root)
        if x.width() < MIN_TARGET_PX or x.height() < MIN_TARGET_PX
    ]


def test_text_is_large_enough(thrums_app: ThrumsApp, qtbot: QtBot) -> None:
    w = _open_everything(thrums_app, qtbot)
    assert _small_text(w) == []


def test_click_targets_are_large_enough(thrums_app: ThrumsApp, qtbot: QtBot) -> None:
    w = _open_everything(thrums_app, qtbot)
    assert _small_targets(w) == []


@pytest.mark.parametrize("which", DIALOGS)
def test_dialog_text_and_targets_are_large_enough(
    which: str, thrums_app: ThrumsApp, qtbot: QtBot
) -> None:
    w = open_window(thrums_app, qtbot)
    factories = dict(_dialogs(w))
    assert sorted(factories) == sorted(DIALOGS)
    make = factories[which]
    dialog = make()
    dialog.show()
    qtbot.waitExposed(dialog)
    try:
        assert len(list(_controls(dialog))) >= 2  # the check sees the dialog's controls
        assert _small_text(dialog) == []
        assert _small_targets(dialog) == []
        for button in dialog.findChildren(QPushButton):
            if button.isVisible():
                assert button.text() or button.toolTip(), "a button with no words"
    finally:
        dialog.reject()


def test_draft_cells_and_numbers_are_large_enough_at_the_start() -> None:
    assert Settings().cell == DEFAULT_CELL
    assert DEFAULT_CELL >= MIN_TARGET_PX  # each cell is a click target
    assert DEFAULT_CELL * NUMERAL_SIZE >= MIN_TEXT_PX  # shaft, end and pick numbers


def test_painted_text_is_large_enough() -> None:
    assert min(OVERLAY_FONT_PX.values()) >= MIN_TEXT_PX  # the keyboard shortcuts sheet


def test_loom_card_text_is_large_enough_to_read_at_the_loom() -> None:
    small = {name: size for name, size in CARD_FONT_SIZES.items() if size < MIN_CARD_TEXT_PT}
    assert small == {}
