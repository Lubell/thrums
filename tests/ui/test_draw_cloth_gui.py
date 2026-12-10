"""Stage 11 in the window: draw cloth mode."""

from __future__ import annotations

import numpy as np
from pytestqt.qtbot import QtBot

from tests.helpers import load_fixture, make_draft
from tests.ui.gui import click, drag, open_window
from thrums.app.commands import DRAWING_OWNS_GRIDS, PaintDrawing
from thrums.core.drawdown import woven_drawdown
from thrums.core.loom import LoomProfile, LoomType
from thrums.ui.application import ThrumsApp
from thrums.ui.layout import Area
from thrums.ui.main_window import MainWindow

JACK4 = LoomProfile.of_type(LoomType.FLOOR_JACK, 4, 4, name="jack")


def _never(*_args: object) -> bool:
    raise AssertionError("no confirmation expected")


def _messages(w: MainWindow) -> list[str]:
    seen: list[str] = []
    w.canvas.message.connect(seen.append)
    return seen


def test_draw_cloth_and_edit_threads(thrums_app: ThrumsApp, qtbot: QtBot) -> None:
    w = open_window(thrums_app, qtbot, load_fixture("twill_2_2").draft)
    w.confirm = _never  # type: ignore[method-assign, assignment]
    assert not w.actions_by_name["edit_threads"].isEnabled()
    assert w.sidebar.editing_value.text() == "Threads"
    w.actions_by_name["draw_cloth"].trigger()
    assert w.document.draft.drawing is not None
    assert w.sidebar.editing_value.text() == "Drawing the cloth"
    assert not w.actions_by_name["draw_cloth"].isEnabled()
    assert w.actions_by_name["edit_threads"].isEnabled()

    seen = _messages(w)
    before = w.document.draft.copy()
    click(qtbot, w.canvas, (Area.TIEUP, 0, 0))
    assert seen == [DRAWING_OWNS_GRIDS]
    assert w.document.draft == before

    was = bool(w.document.draft.drawing[0, 1])
    click(qtbot, w.canvas, (Area.DRAWDOWN, 0, 1))
    d = w.document.draft
    assert d.drawing is not None
    assert bool(d.drawing[0, 1]) is not was
    assert np.array_equal(woven_drawdown(d), d.drawing)  # the grids follow

    w.actions_by_name["edit_threads"].trigger()
    assert w.document.draft.drawing is None
    assert w.sidebar.editing_value.text() == "Threads"
    w.document.undo()
    assert w.document.draft.drawing is not None


def test_a_drag_on_the_drawdown_is_one_undo_step(thrums_app: ThrumsApp, qtbot: QtBot) -> None:
    w = open_window(thrums_app, qtbot, load_fixture("twill_2_2").draft)
    w.confirm = _never  # type: ignore[method-assign, assignment]
    w.start_drawing()
    before = w.document.draft.copy()
    drag(qtbot, w.canvas, [(Area.DRAWDOWN, 1, 0), (Area.DRAWDOWN, 1, 3)])
    assert w.document.draft != before
    w.document.undo()
    assert w.document.draft == before


def test_renumbering_and_misfit_ask_first(thrums_app: ThrumsApp, qtbot: QtBot) -> None:
    backwards = make_draft(
        JACK4, [[4], [3], [2], [1]], tieup=[[1, 2], [2, 3], [3, 4], [4, 1]], treadling=[[1]]
    )
    w = open_window(thrums_app, qtbot, backwards)
    asked: list[str] = []

    def decline(title: str, text: str, ok_text: str) -> bool:
        asked.append(text)
        return False

    w.confirm = decline  # type: ignore[method-assign]
    assert not w.start_drawing()
    assert "renumbers the threading and tie-up" in asked[0]
    assert w.document.draft.drawing is None

    w.confirm = lambda *_a: True  # type: ignore[method-assign]
    assert w.start_drawing()
    assert np.array_equal(w.document.drawdown(), woven_drawdown(backwards))  # same cloth


def test_edit_threads_asks_when_the_drawing_does_not_fit(
    thrums_app: ThrumsApp, qtbot: QtBot
) -> None:
    w = open_window(thrums_app, qtbot, make_draft(JACK4, [[1]] * 6, treadling=[[1]] * 4))
    w.confirm = lambda *_a: True  # type: ignore[method-assign]
    assert w.start_drawing()
    cells = [(p, e) for p in range(4) for e in range(6) if e in (p, p + 2)]
    assert w.document.execute(PaintDrawing(cells, True)) == []  # six different ends
    assert any(v.rule == "drawing_needs_more" for v in w.document.violations())
    asked: list[str] = []

    def decline(title: str, text: str, ok_text: str) -> bool:
        asked.append(text)
        return False

    w.confirm = decline  # type: ignore[method-assign]
    assert not w.stop_drawing()
    assert "the drawdown will change" in asked[0]
    assert w.document.draft.drawing is not None


def test_new_draft_can_start_drawing(thrums_app: ThrumsApp, qtbot: QtBot) -> None:
    dialog = thrums_app.make_new_draft_dialog()
    qtbot.addWidget(dialog)
    dialog.ends.setValue(8)
    dialog.picks.setValue(6)
    dialog.draw_cloth.setChecked(True)
    window = thrums_app.create_from_dialog(dialog)
    qtbot.addWidget(window)
    d = window.document.draft
    assert d.drawing is not None
    assert d.drawing.shape == (6, 8)
    assert not d.drawing.any()
