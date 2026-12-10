"""Typing into the sett and picks boxes works wherever the cursor is."""

from __future__ import annotations

import pytest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from pytestqt.qtbot import QtBot

from thrums.ui.application import ThrumsApp
from thrums.ui.panels.cloth import DensityBox


def _type(qtbot: QtBot, start: float | None, pos: int, keys: list[str | Qt.Key]) -> DensityBox:
    box = DensityBox()
    qtbot.addWidget(box)
    box.set_per_cm(start, imperial=False)
    box.show()
    box.setFocus()
    box.lineEdit().deselect()
    box.lineEdit().setCursorPosition(pos)
    for k in keys:
        if isinstance(k, str):
            QTest.keyClicks(box, k)
        else:
            QTest.keyClick(box, k)
    QTest.keyClick(box, Qt.Key.Key_Return)
    return box


@pytest.mark.parametrize("pos", [0, 3, 7])
def test_typing_over_not_set(thrums_app: ThrumsApp, qtbot: QtBot, pos: int) -> None:
    box = _type(qtbot, None, pos, ["8"])
    assert box.per_cm() == 8.0
    assert box.text() == "8.0 per cm"


def test_typing_after_the_last_decimal(thrums_app: ThrumsApp, qtbot: QtBot) -> None:
    assert _type(qtbot, 10.0, 4, ["5"]).per_cm() == 10.05


def test_editing_in_the_middle(thrums_app: ThrumsApp, qtbot: QtBot) -> None:
    box = _type(qtbot, 10.0, 4, [Qt.Key.Key_Backspace, Qt.Key.Key_Backspace, "2"])
    assert box.per_cm() == 102.0  # "10.0" -> "10" -> "102"


def test_emptying_the_box_means_not_set(thrums_app: ThrumsApp, qtbot: QtBot) -> None:
    box = DensityBox()
    qtbot.addWidget(box)
    box.set_per_cm(10.0, imperial=False)
    box.show()
    box.setFocus()
    box.lineEdit().selectAll()
    QTest.keyClick(box, Qt.Key.Key_Delete)
    QTest.keyClick(box, Qt.Key.Key_Return)
    assert box.per_cm() is None
    assert box.text() == "Not set"


def test_letters_are_ignored_and_a_comma_is_a_decimal_point(
    thrums_app: ThrumsApp, qtbot: QtBot
) -> None:
    box = _type(qtbot, None, 0, ["7x,5"])
    assert box.per_cm() == 7.5


def test_typed_sett_reaches_the_draft(thrums_app: ThrumsApp, qtbot: QtBot) -> None:
    from tests.ui.gui import open_window

    w = open_window(thrums_app, qtbot)
    box = w.sidebar.cloth_panel.sett
    box.setFocus()
    box.lineEdit().setCursorPosition(0)
    QTest.keyClicks(box, "12")
    QTest.keyClick(box, Qt.Key.Key_Return)
    assert w.document.draft.sett_epcm == 12.0
    assert w.document.undo_label == "Set sett"
