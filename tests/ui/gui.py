"""Helpers for GUI tests: a ThrumsApp and windows that clean up after themselves."""

from __future__ import annotations

from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from pytestqt.qtbot import QtBot

from tests.helpers import load_fixture
from thrums.app.document import Document
from thrums.core.model import Draft
from thrums.ui.application import ThrumsApp
from thrums.ui.canvas import Cell, DraftCanvas
from thrums.ui.main_window import MainWindow


def open_window(app: ThrumsApp, qtbot: QtBot, draft: Draft | None = None) -> MainWindow:
    draft = draft if draft is not None else load_fixture("twill_2_2").draft
    window = app.new_window(Document(draft))
    window.resize(1100, 760)
    window.canvas.animate_zoom = False
    qtbot.waitExposed(window)
    return window


def click(qtbot: QtBot, canvas: DraftCanvas, cell: Cell) -> None:
    QTest.mouseClick(
        canvas.viewport(),
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
        canvas.cell_center(cell),
    )


def drag(qtbot: QtBot, canvas: DraftCanvas, cells: list[Cell]) -> None:
    vp = canvas.viewport()
    points: list[QPoint] = [canvas.cell_center(c) for c in cells]
    QTest.mousePress(vp, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, points[0])
    for p in points[1:]:
        QTest.mouseMove(vp, p)
    QTest.mouseRelease(vp, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, points[-1])
