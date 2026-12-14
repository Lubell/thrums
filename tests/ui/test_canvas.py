"""The editing canvas (SPEC stage 6 acceptance and 14.3 keyboard navigation)."""

from __future__ import annotations

import dataclasses
import itertools

import numpy as np
import pytest
from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QImage
from PySide6.QtTest import QTest
from pytestqt.qtbot import QtBot

from tests.ui.gui import click, drag, open_window
from tests.ui.snapshots import pixels
from tests.ui.test_render import twill_sample
from thrums.app.commands import SetCell
from thrums.app.document import Document
from thrums.convention import EUROPEAN
from thrums.core.drawdown import compute_drawdown
from thrums.core.model import Quadrant
from thrums.ui.application import ThrumsApp
from thrums.ui.canvas import DraftCanvas, Tool, _line
from thrums.ui.layout import Area
from thrums.ui.theme import LIGHT, rgb


def _color_at(canvas: DraftCanvas, cell: tuple[Area, int, int]) -> tuple[int, int, int]:
    image = canvas.viewport().grab().toImage().convertToFormat(QImage.Format.Format_ARGB32)
    px = pixels(image)
    dpr = image.devicePixelRatio()
    p = canvas.cell_center(cell)
    b, g, r, _ = px[round(p.y() * dpr), round(p.x() * dpr)]
    return int(r), int(g), int(b)


def _cursor_area(canvas: DraftCanvas) -> Area:
    assert canvas.cursor_cell is not None
    return canvas.cursor_cell[0]


def _near(actual: tuple[int, int, int], hex_value: str, tol: int = 6) -> bool:
    return all(abs(a - e) <= tol for a, e in zip(actual, rgb(hex_value), strict=True))


# ---------------------------------------------------------------- acceptance


def test_clicking_a_threading_cell_updates_the_drawdown(
    thrums_app: ThrumsApp, qtbot: QtBot
) -> None:
    w = open_window(thrums_app, qtbot)
    canvas, doc = w.canvas, w.document
    # End 1 is on shaft 1 in the twill; move it to shaft 3.
    assert doc.draft.threading[0, 0]
    before = compute_drawdown(doc.draft)
    click(qtbot, canvas, (Area.THREADING, 0, 2))
    assert doc.draft.threading[0].tolist() == [False, False, True, False]
    after = doc.drawdown()
    np.testing.assert_array_equal(after, compute_drawdown(doc.draft))
    assert not np.array_equal(before[:, 0], after[:, 0])
    # The screen shows the new drawdown for end 1.
    for pick in range(doc.draft.num_picks):
        color = _color_at(canvas, (Area.DRAWDOWN, pick, 0))
        expected = LIGHT.colors.ink if after[pick, 0] else LIGHT.colors.paper
        assert _near(color, expected), (pick, color)
    assert doc.undo_label == "Thread"


def test_clicking_a_filled_threading_cell_unthreads_the_end(
    thrums_app: ThrumsApp, qtbot: QtBot
) -> None:
    w = open_window(thrums_app, qtbot)
    click(qtbot, w.canvas, (Area.THREADING, 0, 0))
    assert not w.document.draft.threading[0].any()


def test_drag_paints_and_undoes_in_one_step(thrums_app: ThrumsApp, qtbot: QtBot) -> None:
    draft = twill_sample(8, 8)
    draft.treadling[:] = False
    w = open_window(thrums_app, qtbot, draft)
    doc = w.document
    cells = [(Area.TREADLING, p, p % 4) for p in range(4)]
    drag(qtbot, w.canvas, cells)
    for _, p, t in cells:
        assert doc.draft.treadling[p, t]
    assert doc.dirty
    assert doc.undo()
    assert not doc.draft.treadling.any()
    assert not doc.can_undo


def test_threading_drag_draws_a_line_in_one_step(thrums_app: ThrumsApp, qtbot: QtBot) -> None:
    draft = twill_sample(8, 4)
    draft.threading[:] = False
    w = open_window(thrums_app, qtbot, draft)
    doc = w.document
    # Press on end 1, shaft 1 and drag straight to end 4, shaft 4: a straight draw.
    drag(qtbot, w.canvas, [(Area.THREADING, 0, 0), (Area.THREADING, 3, 3)])
    assert [int(np.flatnonzero(doc.draft.threading[e])[0]) for e in range(4)] == [0, 1, 2, 3]
    doc.undo()
    assert not doc.draft.threading.any()


def test_save_and_open(thrums_app: ThrumsApp, qtbot: QtBot, tmp_path: object) -> None:
    from pathlib import Path

    folder = Path(str(tmp_path))
    w = open_window(thrums_app, qtbot)
    click(qtbot, w.canvas, (Area.THREADING, 0, 2))
    target = folder / "mine"
    w.ask_save_path = lambda: target.with_suffix(".thrums")  # type: ignore[method-assign]
    assert w.save()
    saved = folder / "mine.thrums"
    assert saved.is_file()
    assert not w.document.dirty
    assert w.document.path == saved
    assert "mine.thrums" in w.windowTitle()
    other = thrums_app.open_path(saved)
    assert other is w  # already open: the window comes forward
    w.close_without_prompt()
    reopened = thrums_app.open_path(saved)
    assert reopened is not None
    assert reopened.document.draft == load_saved(saved)
    assert reopened.document.draft.threading[0].tolist() == [False, False, True, False]
    assert str(saved.resolve()) in thrums_app.settings.recent


def load_saved(path: object) -> object:
    from pathlib import Path

    from thrums.io.native import load

    return load(Path(str(path)))


def test_opening_a_damaged_file_explains_and_opens_nothing(
    thrums_app: ThrumsApp, qtbot: QtBot, tmp_path: object, monkeypatch: pytest.MonkeyPatch
) -> None:
    from pathlib import Path

    from PySide6.QtWidgets import QMessageBox

    bad = Path(str(tmp_path)) / "bad.thrums"
    bad.write_text('{"format": "thrums", "version": 1, "meta": 5}', encoding="utf-8")
    shown: list[str] = []
    monkeypatch.setattr(
        QMessageBox, "warning", staticmethod(lambda parent, title, text, *a: shown.append(text))
    )
    assert thrums_app.open_path(bad) is None
    assert len(shown) == 1
    assert "bad.thrums" in shown[0]
    assert "Traceback" not in shown[0]


# ---------------------------------------------------------------- editing details


def test_european_tieup_click_writes_the_complement(thrums_app: ThrumsApp, qtbot: QtBot) -> None:
    """Filled means sinking on a rising loom: a cell shown filled is stored as not lifted."""
    thrums_app.set_convention(EUROPEAN)
    w = open_window(thrums_app, qtbot)
    doc = w.document
    stored = bool(doc.draft.tieup[0, 0])
    click(qtbot, w.canvas, (Area.TIEUP, 0, 0))
    assert bool(doc.draft.tieup[0, 0]) is not stored
    # Shown is the complement of stored; clicking flipped what is shown.
    assert w.canvas._displayed(Quadrant.TIEUP, bool(doc.draft.tieup[0, 0])) is stored


def test_erase_tool(thrums_app: ThrumsApp, qtbot: QtBot) -> None:
    w = open_window(thrums_app, qtbot)
    w.set_tool(Tool.ERASE)
    t = int(np.flatnonzero(w.document.draft.treadling[0])[0])
    click(qtbot, w.canvas, (Area.TREADLING, 0, (t + 1) % 4))  # empty: nothing to erase
    assert not w.document.can_undo
    click(qtbot, w.canvas, (Area.TREADLING, 0, t))
    assert not w.document.draft.treadling[0].any()
    assert w.document.undo_label == "Erase"


def test_refused_edit_flashes_and_explains(thrums_app: ThrumsApp, qtbot: QtBot) -> None:
    """The generic jack loom allows one treadle per pick: a second one is refused."""
    w = open_window(thrums_app, qtbot)
    doc = w.document
    assert doc.draft.loom.max_treadles_per_pick == 1
    t = int(np.flatnonzero(doc.draft.treadling[0])[0])
    before = doc.draft.copy()
    with qtbot.waitSignal(w.canvas.message) as blocker:
        click(qtbot, w.canvas, (Area.TREADLING, 0, (t + 1) % 4))
    assert doc.draft == before
    assert blocker.args
    assert "treadle" in str(blocker.args[0]).lower()
    assert w.canvas._flash is not None


def test_clicking_the_drawdown_explains(thrums_app: ThrumsApp, qtbot: QtBot) -> None:
    w = open_window(thrums_app, qtbot)
    with qtbot.waitSignal(w.canvas.message):
        click(qtbot, w.canvas, (Area.DRAWDOWN, 0, 0))
    assert not w.document.can_undo


def test_hover_reports_end_and_pick(thrums_app: ThrumsApp, qtbot: QtBot) -> None:
    w = open_window(thrums_app, qtbot, twill_sample(16, 32))
    canvas = w.canvas
    canvas.set_zoom(16)  # small enough that pick 30 is on screen
    with qtbot.waitSignal(canvas.hover_changed) as blocker:
        QTest.mouseMove(canvas.viewport(), canvas.cell_center((Area.DRAWDOWN, 29, 11)))
    assert blocker.args == ["End 12, Pick 30"]
    assert w.position_label.text() == "End 12, Pick 30"
    assert canvas.describe((Area.TIEUP, 1, 3)) == "Treadle 2, Shaft 4"


def test_line_has_no_gaps() -> None:
    cells = _line((0, 0), (3, 7))
    assert cells[0] == (0, 0)
    assert cells[-1] == (3, 7)
    for (r0, c0), (r1, c1) in itertools.pairwise(cells):
        assert max(abs(r1 - r0), abs(c1 - c0)) == 1


# ---------------------------------------------------------------- keyboard


def test_keyboard_moves_cursor_and_toggles(thrums_app: ThrumsApp, qtbot: QtBot) -> None:
    w = open_window(thrums_app, qtbot)
    canvas, doc = w.canvas, w.document
    canvas.setFocus()
    QTest.keyClick(canvas, Qt.Key.Key_Right)  # first key places the cursor
    first = canvas.cursor_cell
    assert first is not None
    assert first[0] is Area.THREADING
    QTest.keyClick(canvas, Qt.Key.Key_Left)  # display left: towards the higher ends
    QTest.keyClick(canvas, Qt.Key.Key_Down)
    cell = canvas.cursor_cell
    assert cell is not None
    assert cell != first
    QTest.keyClick(canvas, Qt.Key.Key_Tab)
    assert _cursor_area(canvas) is Area.TIEUP
    QTest.keyClick(canvas, Qt.Key.Key_Tab)
    assert _cursor_area(canvas) is Area.TREADLING
    QTest.keyClick(canvas, Qt.Key.Key_Tab)  # then the color bands (DECISIONS 2026-12-14)
    assert _cursor_area(canvas) is Area.WARP_COLORS
    QTest.keyClick(canvas, Qt.Key.Key_Tab)
    assert _cursor_area(canvas) is Area.WEFT_COLORS
    QTest.keyClick(canvas, Qt.Key.Key_Tab)
    assert _cursor_area(canvas) is Area.THREADING
    QTest.keyClick(canvas, Qt.Key.Key_Backtab)
    QTest.keyClick(canvas, Qt.Key.Key_Backtab)
    QTest.keyClick(canvas, Qt.Key.Key_Backtab)
    cursor = canvas.cursor_cell
    assert cursor is not None
    _, r, c = cursor
    before = bool(doc.draft.treadling[r, c])
    QTest.keyClick(canvas, Qt.Key.Key_Delete if before else Qt.Key.Key_Space)
    if before:
        assert not doc.draft.treadling[r, c]
    else:
        # Space draws; on a one-treadle loom it may be refused, which also leaves a message.
        assert doc.draft.treadling[r, c] or doc.last_rejection
    assert w.focusWidget() is canvas  # Tab never left the canvas
    assert canvas.focusNextPrevChild(True) is False


def test_arrow_keys_stay_inside_the_grid(thrums_app: ThrumsApp, qtbot: QtBot) -> None:
    w = open_window(thrums_app, qtbot)
    canvas = w.canvas
    canvas.setFocus()
    QTest.keyClick(canvas, Qt.Key.Key_Up)
    for _ in range(20):
        QTest.keyClick(canvas, Qt.Key.Key_Up)
    assert canvas.cursor_cell is not None
    block = canvas.layout_cells[Area.THREADING]
    assert block.to_display(canvas.cursor_cell[1], canvas.cursor_cell[2])[0] == 0


# ---------------------------------------------------------------- zoom and view


def test_zoom_keeps_the_point_under_the_pointer(thrums_app: ThrumsApp, qtbot: QtBot) -> None:
    w = open_window(thrums_app, qtbot, twill_sample(200, 200))
    canvas = w.canvas
    anchor = QPointF(300, 300)
    before = canvas.cell_at(anchor)
    canvas.set_zoom(40, anchor)
    assert canvas.cell == 40
    assert canvas.cell_at(anchor) == before
    canvas.zoom_out(anchor)
    assert canvas.cell == 32
    canvas.set_zoom(1000)
    assert canvas.cell == 64
    canvas.set_zoom(1)
    assert canvas.cell == 4


def test_zoom_to_fit(thrums_app: ThrumsApp, qtbot: QtBot) -> None:
    w = open_window(thrums_app, qtbot, twill_sample(100, 60))
    canvas = w.canvas
    canvas.zoom_to_fit()
    lay = canvas.layout_cells
    assert lay.width * canvas.cell <= canvas.viewport().width()
    assert lay.height * canvas.cell <= canvas.viewport().height()


def test_animated_zoom_lands_on_the_target(thrums_app: ThrumsApp, qtbot: QtBot) -> None:
    w = open_window(thrums_app, qtbot)
    canvas = w.canvas
    canvas.set_zoom(16)
    canvas.animate_zoom = True
    with qtbot.waitSignal(canvas.zoom_changed, timeout=2000):
        canvas.zoom_in()
    assert canvas.cell == 20


def test_incremental_repaints_match_a_fresh_canvas(thrums_app: ThrumsApp, qtbot: QtBot) -> None:
    """After edits repainted piece by piece, the screen equals a full repaint."""
    w = open_window(thrums_app, qtbot, twill_sample(24, 24))
    canvas, doc = w.canvas, w.document
    w.canvas.viewport().grab()  # first full paint
    click(qtbot, canvas, (Area.THREADING, 5, 2))
    click(qtbot, canvas, (Area.TIEUP, 1, 0))
    drag(qtbot, canvas, [(Area.TREADLING, 3, 2), (Area.TREADLING, 3, 2)])
    doc.undo()
    doc.redo()
    qtbot.waitUntil(lambda: canvas._flash is None, timeout=2000)  # a refused cell fades
    canvas._set_hover(None)  # the fresh canvas has no pointer over it
    canvas._move_cursor_to(None)
    qtbot.wait(10)
    incremental = pixels(canvas.viewport().grab().toImage())
    fresh = DraftCanvas(Document(doc.draft.copy()), canvas.theme, canvas.options)
    fresh.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    fresh.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    fresh.resize(canvas.viewport().size())
    fresh.set_zoom(canvas.cell)
    fresh.horizontalScrollBar().setValue(canvas.horizontalScrollBar().value())
    fresh.verticalScrollBar().setValue(canvas.verticalScrollBar().value())
    full = pixels(fresh.viewport().grab().toImage())
    fresh.detach()
    assert incremental.shape == full.shape
    differ = np.argwhere((incremental != full).any(axis=-1))
    assert differ.size == 0, f"{len(differ)} pixels differ, first at {differ[:3].tolist()}"


def test_convention_change_moves_the_threading(thrums_app: ThrumsApp, qtbot: QtBot) -> None:
    w = open_window(thrums_app, qtbot)
    above = w.canvas.layout_cells[Area.THREADING].y
    thrums_app.set_convention(dataclasses.replace(thrums_app.settings.convention))
    w.actions_by_name["threading_below"].trigger()
    assert w.canvas.layout_cells[Area.THREADING].y > above
    assert w.actions_by_name["layout_custom"].isChecked()
    assert not thrums_app.settings.convention.threading_above


def test_document_change_from_outside_repaints(thrums_app: ThrumsApp, qtbot: QtBot) -> None:
    w = open_window(thrums_app, qtbot)
    doc = w.document
    cell = (Area.THREADING, 1, 3)
    assert doc.execute(SetCell(Quadrant.THREADING, 1, 3, True)) == []
    qtbot.wait(10)
    assert _near(_color_at(w.canvas, cell), LIGHT.colors.ink, tol=12)
