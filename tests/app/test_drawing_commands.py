"""Draw cloth mode commands (stage 11): start, paint, stop; all undoable."""

from __future__ import annotations

import numpy as np

from tests.helpers import load_fixture
from thrums.app.commands import (
    DRAWING_OWNS_GRIDS,
    PaintDrawing,
    SetCell,
    SetThreadingShaft,
    StartDrawing,
    StopDrawing,
)
from thrums.app.document import Document
from thrums.core.drawdown import woven_drawdown
from thrums.core.model import Quadrant


def _drawing_doc() -> Document:
    doc = Document(load_fixture("twill_2_2").draft)
    assert doc.execute(StartDrawing()) == []
    return doc


def test_start_paint_stop_and_undo() -> None:
    doc = Document(load_fixture("twill_2_2").draft)
    original = doc.draft.copy()
    assert doc.execute(StartDrawing()) == []
    assert doc.draft.drawing is not None
    assert doc.undo_label == "Draw cloth"
    started = doc.draft.copy()
    assert doc.execute(PaintDrawing([(0, 2)], True)) == []
    assert doc.draft.drawing[0, 2]
    assert np.array_equal(doc.drawdown(), doc.draft.drawing)
    assert np.array_equal(woven_drawdown(doc.draft), doc.draft.drawing)  # the grids follow
    painted = doc.draft.copy()
    assert doc.execute(StopDrawing()) == []
    assert doc.draft.drawing is None
    assert np.array_equal(doc.drawdown(), painted.drawing)  # the same cloth, from the grids
    doc.undo()
    assert doc.draft == painted
    doc.undo()
    assert doc.draft == started
    doc.undo()
    assert doc.draft == original


def test_a_drag_is_one_undo_step() -> None:
    doc = _drawing_doc()
    doc.end_merge()  # the drag starts a new undo step
    before = doc.draft.copy()
    for end in range(4):
        assert doc.execute(PaintDrawing([(1, end)], True, stroke=7)) == []
    doc.end_merge()
    assert doc.draft.drawing[1].all()  # type: ignore[index]
    doc.undo()
    assert doc.draft == before


def test_grids_cannot_be_edited_while_drawing() -> None:
    doc = _drawing_doc()
    before = doc.draft.copy()
    problems = doc.execute(SetCell(Quadrant.TIEUP, 0, 0, True))
    assert problems[0].message == DRAWING_OWNS_GRIDS
    assert doc.execute(SetThreadingShaft(0, 3))
    assert doc.draft == before


def test_painting_needs_draw_mode() -> None:
    doc = Document(load_fixture("twill_2_2").draft)
    problems = doc.execute(PaintDrawing([(0, 0)], True))
    assert "Draw Cloth" in problems[0].message
    assert doc.execute(StopDrawing())  # not drawing: refused
    assert _drawing_doc().execute(StartDrawing())  # already drawing: refused
