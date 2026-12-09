"""Canvas budgets (SPEC 14.1): repaint after a single-cell edit, and open to first paint."""

from __future__ import annotations

import time
from pathlib import Path

import pytest
from pytestqt.qtbot import QtBot

from tests import budgets
from tests.helpers import big_draft
from thrums.app.commands import SetThreadingShaft
from thrums.app.document import Document
from thrums.core.model import ControlMode
from thrums.io.native import load, save
from thrums.ui.canvas import DraftCanvas
from thrums.ui.layout import Area


@pytest.mark.perf
@pytest.mark.parametrize("mode", list(ControlMode))
def test_single_cell_edit_repaints_within_budget(qtbot: QtBot, mode: ControlMode) -> None:
    doc = Document(big_draft(mode))
    canvas = DraftCanvas(doc)
    qtbot.addWidget(canvas)
    canvas.resize(1280, 820)
    canvas.show()
    qtbot.waitExposed(canvas)
    canvas.set_zoom(16)
    # Edit a cell the user can see: end 4 (at the far right with end 1 on the right).
    cell = (Area.THREADING, 3, 0)
    canvas.ensure_visible(cell)
    assert canvas.viewport().rect().intersects(canvas.cell_rect(cell).toAlignedRect())
    canvas.viewport().repaint()  # first full paint, caches warm
    best = float("inf")
    for i in range(7):
        shaft = i % 2  # shafts 1 and 2, on screen next to the drawdown
        start = time.perf_counter()
        assert doc.execute(SetThreadingShaft(3, shaft)) == []  # edit + incremental drawdown
        canvas.viewport().repaint()  # paint exactly what the edit invalidated
        best = min(best, time.perf_counter() - start)
    assert best < budgets.CANVAS_REPAINT_SINGLE_CELL, (
        f"edit and repaint took {best * 1000:.1f} ms "
        f"(budget {budgets.CANVAS_REPAINT_SINGLE_CELL * 1000:.0f} ms)"
    )


@pytest.mark.perf
@pytest.mark.parametrize("mode", list(ControlMode))
def test_open_to_first_paint_within_budget(qtbot: QtBot, mode: ControlMode, tmp_path: Path) -> None:
    path = tmp_path / "big.thrums"
    save(big_draft(mode), path)
    best = float("inf")
    for _ in range(3):
        start = time.perf_counter()
        doc = Document(load(path), path)
        canvas = DraftCanvas(doc)
        canvas.resize(1280, 820)
        canvas.viewport().grab()  # first paint
        best = min(best, time.perf_counter() - start)
        canvas.detach()
        canvas.deleteLater()
    assert best < budgets.OPEN_2000X2000_TO_FIRST_PAINT, (
        f"open to first paint took {best * 1000:.0f} ms "
        f"(budget {budgets.OPEN_2000X2000_TO_FIRST_PAINT * 1000:.0f} ms)"
    )
