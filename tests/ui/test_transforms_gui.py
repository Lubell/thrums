"""Stage 10 in the window: Select tool, Transform menu, Analysis section."""

from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QDialog, QMenu
from pytestqt.qtbot import QtBot

from tests.helpers import load_fixture, make_draft
from tests.ui.gui import click, drag, open_window
from thrums.app.settings import settings_path
from thrums.core.loom import LoomProfile, LoomType
from thrums.core.model import Draft, ShedType
from thrums.core.transforms import Axis, Span
from thrums.ui.application import ThrumsApp
from thrums.ui.canvas import Tool
from thrums.ui.dialogs.transform import Kind, TransformDialog
from thrums.ui.layout import Area
from thrums.ui.main_window import MainWindow

TABLE4 = LoomProfile.of_type(LoomType.TABLE, 4, name="table")


def _answer(fill: Callable[[TransformDialog], Any] | None = None) -> Callable[[QDialog], bool]:
    def run(dialog: QDialog) -> bool:
        assert isinstance(dialog, TransformDialog)
        if fill is not None:
            fill(dialog)
        assert dialog.ok.isEnabled(), dialog.effect.text()
        return True

    return run


def _shafts(w: MainWindow) -> list[int]:
    return [int(r.argmax()) + 1 if r.any() else 0 for r in w.document.draft.threading]


def _wide(ends: int = 8) -> Draft:
    return make_draft(
        LoomProfile.of_type(LoomType.FLOOR_JACK, 4, 4, name="jack"),
        [[i % 4 + 1] for i in range(ends)],
        tieup=[[1, 2], [2, 3], [3, 4], [4, 1]],
        treadling=[[1], [2], [3], [4]],
    )


def test_select_tool_drags_ends_and_picks(thrums_app: ThrumsApp, qtbot: QtBot) -> None:
    w = open_window(thrums_app, qtbot, _wide())
    w.actions_by_name["tool_select"].trigger()
    assert w.canvas.tool is Tool.SELECT
    assert w.tool_buttons[Tool.SELECT].isChecked()
    c = w.canvas
    drag(qtbot, c, [(Area.THREADING, 1, 1), (Area.THREADING, 2, 2), (Area.DRAWDOWN, 0, 4)])
    assert c.selection == (Axis.ENDS, Span(1, 5))  # the drag runs on through the drawdown
    assert "Ends 2-5 selected" in w.position_label.text()
    assert len(c.selection_rects()) == 4  # threading, warp colors, end numbers, drawdown
    QTest.mouseClick(
        c.viewport(),
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.ShiftModifier,
        c.cell_center((Area.WARP_COLORS, 6, 0)),
    )
    assert c.selection == (Axis.ENDS, Span(1, 7))  # Shift extends
    click(qtbot, c, (Area.TREADLING, 2, 0))
    assert c.selection == (Axis.PICKS, Span(2, 3))
    click(qtbot, c, (Area.TIEUP, 0, 0))
    assert c.selection == (Axis.PICKS, Span(2, 3))  # the tie-up has no ends or picks
    assert "Select ends in the threading" in w.statusBar().currentMessage()
    c.setFocus()
    QTest.keyClick(c, Qt.Key.Key_Escape)
    assert c.selection is None


def test_repeat_from_the_selection(thrums_app: ThrumsApp, qtbot: QtBot) -> None:
    w = open_window(thrums_app, qtbot, _wide(4))
    w.set_tool(Tool.SELECT)
    drag(qtbot, w.canvas, [(Area.THREADING, 0, 0), (Area.THREADING, 1, 1)])

    def fill(d: TransformDialog) -> None:
        assert (d.chosen_axis(), d.first.value(), d.last.value()) == (Axis.ENDS, 1, 2)
        d.times.setValue(2)
        assert d.effect.text() == "Adds 2 copies of ends 1-2 after them: 8 ends in all."

    w.run_dialog = _answer(fill)  # type: ignore[method-assign, assignment]
    before = w.document.draft.copy()
    assert w.ask_transform(Kind.REPEAT)
    assert _shafts(w) == [1, 2, 1, 2, 1, 2, 3, 4]
    assert w.document.undo_label == "Repeat"
    w.actions_by_name["undo"].trigger()
    assert w.document.draft == before


def test_delete_key_confirms_then_deletes(thrums_app: ThrumsApp, qtbot: QtBot) -> None:
    w = open_window(thrums_app, qtbot, _wide(6))
    w.set_tool(Tool.SELECT)
    drag(qtbot, w.canvas, [(Area.END_NUMBERS, 0, 0), (Area.END_NUMBERS, 1, 0)])
    asked: list[list[str]] = []
    w.confirm_removal = lambda title, items: asked.append(items) or False  # type: ignore[method-assign, func-returns-value]
    w.canvas.setFocus()
    QTest.keyClick(w.canvas, Qt.Key.Key_Delete)
    assert asked == [["Ends 1-2 will be removed, including the threading of ends 1-2."]]
    assert w.document.draft.num_ends == 6  # canceled
    w.confirm_removal = lambda title, items: True  # type: ignore[method-assign]
    QTest.keyClick(w.canvas, Qt.Key.Key_Delete)
    assert _shafts(w) == [3, 4, 1, 2]
    assert w.canvas.selection is None


def test_dialog_checks_the_range(thrums_app: ThrumsApp, qtbot: QtBot) -> None:
    d = TransformDialog(Kind.POINT, _wide(), (Axis.ENDS, Span(0, 2)))
    qtbot.addWidget(d)
    assert not d.ok.isEnabled()
    assert "at least 3 ends" in d.effect.text()
    d.last.setValue(4)
    assert d.ok.isEnabled()
    assert d.effect.text().endswith("10 ends in all.")
    d.axis.setCurrentIndex(d.axis.findData(Axis.PICKS))
    assert (d.first.value(), d.last.value()) == (1, 4)
    fill = TransformDialog(Kind.FILL, _wide(), None)
    qtbot.addWidget(fill)
    assert not fill.ok.isEnabled()  # all ends: nothing after them to fill
    insert = TransformDialog(Kind.INSERT, _wide(), (Axis.PICKS, Span(1, 3)))
    qtbot.addWidget(insert)
    assert (insert.before.value(), insert.how_many.value()) == (4, 2)
    assert insert.effect.text() == "Adds 2 picks before pick 4: 6 picks in all."


def test_fill_point_insert_reverse(thrums_app: ThrumsApp, qtbot: QtBot) -> None:
    w = open_window(thrums_app, qtbot, _wide(6))
    w.set_tool(Tool.SELECT)  # the selection follows each result only with the Select tool
    w.canvas.set_selection((Axis.ENDS, Span(0, 2)))
    w.confirm_removal = lambda title, items: True  # type: ignore[method-assign]
    w.run_dialog = _answer()  # type: ignore[method-assign, assignment]
    assert w.ask_transform(Kind.FILL)
    assert _shafts(w) == [1, 2, 1, 2, 1, 2]
    w.canvas.set_selection((Axis.PICKS, Span(0, 4)))
    assert w.ask_transform(Kind.POINT)
    assert w.document.draft.num_picks == 6
    assert w.canvas.selection == (Axis.PICKS, Span(0, 6))
    w.canvas.set_selection((Axis.ENDS, Span(0, 3)))
    assert w.ask_transform(Kind.REVERSE)
    assert _shafts(w)[:3] == [1, 2, 1][::-1]
    assert w.ask_transform(Kind.INSERT)
    assert _shafts(w) == [1, 2, 1, 0, 0, 0, 2, 1, 2]
    assert w.canvas.selection == (Axis.ENDS, Span(3, 6))


def test_invert_and_treadle_as_drawn_in(thrums_app: ThrumsApp, qtbot: QtBot) -> None:
    w = open_window(thrums_app, qtbot, load_fixture("point_twill").draft)
    before = w.document.draft.copy()
    w.actions_by_name["invert_tieup"].trigger()
    assert (w.document.draft.tieup == ~before.tieup).all()
    w.actions_by_name["undo"].trigger()
    asked: list[list[str]] = []
    w.confirm_removal = lambda title, items: asked.append(items) or True  # type: ignore[method-assign, func-returns-value]
    w.actions_by_name["treadle_as_drawn_in"].trigger()
    assert asked == [["The treadling of picks 1-4 will be replaced."]]
    assert w.document.draft.num_picks == w.document.draft.num_ends
    lift = open_window(thrums_app, qtbot, make_draft(TABLE4, [[1], [2]], liftplan=[[1], [2]]))
    assert lift.actions_by_name["invert_tieup"].text().replace("&", "") == "Invert Liftplan"
    assert not lift.actions_by_name["treadle_as_drawn_in"].isEnabled()


def test_analysis_section(thrums_app: ThrumsApp, qtbot: QtBot) -> None:
    w = open_window(thrums_app, qtbot)
    w.sidebar.analysis_section.header.click()  # starts collapsed: open it
    a = w.sidebar.analysis_panel
    assert a.repeat.text() == "4 ends x 4 picks (the whole draft)"
    # The first face float of the longest length (2/2 twill: back floats are as long).
    assert a.warp_float.text() == "2 picks on end 2, from pick 1"
    assert a.weft_float.text() == "2 ends on pick 1, from end 3"
    w.set_ppcm(8.0)
    assert a.warp_float.text() == "2 picks, 0.2 cm (0.1 in), on end 2, from pick 1"
    assert a.limit.text() == "No limit"
    a.limit.setValue(1)
    assert thrums_app.settings.float_limit == 1
    w.refresh_warnings()
    assert "long_float" in [v.rule for v in w.sidebar.warnings.violations]
    assert json.loads(settings_path().read_text(encoding="utf-8"))["float_limit"] == 1
    a.wrap.setChecked(True)
    assert thrums_app.settings.float_wrap
    a.limit.setValue(0)
    w.refresh_warnings()
    assert "long_float" not in [v.rule for v in w.sidebar.warnings.violations]


def test_analysis_skips_work_while_collapsed_and_defers_big_drafts(
    thrums_app: ThrumsApp, qtbot: QtBot
) -> None:
    w = open_window(thrums_app, qtbot, _wide(4))
    a = w.sidebar.analysis_panel
    w.sidebar.analysis_section.header.click()  # starts collapsed: open it
    w.sidebar.analysis_section.header.click()  # collapse
    w.canvas.set_selection((Axis.ENDS, Span(0, 4)))
    w.run_dialog = _answer(lambda d: d.times.setValue(1))  # type: ignore[method-assign, assignment]
    w.ask_transform(Kind.REPEAT)
    assert a.repeat.text() == "4 ends x 4 picks (the whole draft)"  # not recomputed
    w.sidebar.analysis_section.header.click()  # expand: brought up to date
    assert a.repeat.text() == "4 ends x 4 picks"
    big = _wide(400)
    a.set_draft(big, False, None, False)
    assert a.repeat.text() == "4 ends x 4 picks"  # unchanged until edits pause
    qtbot.waitUntil(lambda: a._pending is None, timeout=2000)


def test_units_choice_is_saved(thrums_app: ThrumsApp, qtbot: QtBot) -> None:
    w = open_window(thrums_app, qtbot)
    w.actions_by_name["units_imperial"].trigger()
    assert json.loads(settings_path().read_text(encoding="utf-8"))["units"] == "imperial"


def test_other_tools_clear_the_selection(thrums_app: ThrumsApp, qtbot: QtBot) -> None:
    """DECISIONS 2026-12-10: switching away from Select clears the selection."""
    w = open_window(thrums_app, qtbot, _wide(6))
    w.set_tool(Tool.SELECT)
    drag(qtbot, w.canvas, [(Area.THREADING, 0, 0), (Area.THREADING, 2, 2)])
    assert w.canvas.selection == (Axis.ENDS, Span(0, 3))
    for name in ("tool_draw", "tool_erase", "tool_pick"):
        w.set_tool(Tool.SELECT)
        w.canvas.set_selection((Axis.ENDS, Span(0, 3)))
        w.actions_by_name[name].trigger()
        assert w.canvas.selection is None
        assert w.canvas.selection_rects() == []
    # With Draw on, a transform from the menu leaves no selection behind.
    w.set_tool(Tool.DRAW)

    def fill(d: TransformDialog) -> None:
        assert (d.first.value(), d.last.value()) == (1, 6)  # nothing selected: all ends
        d.last.setValue(2)

    w.run_dialog = _answer(fill)  # type: ignore[method-assign, assignment]
    assert w.ask_transform(Kind.REVERSE)
    assert w.canvas.selection is None


def test_substitute_blocks_opens_the_full_draft(thrums_app: ThrumsApp, qtbot: QtBot) -> None:
    from thrums.core.blocks import BlockStructure, num_blocks
    from thrums.ui.dialogs.blocks import BlocksDialog

    w = open_window(thrums_app, qtbot)
    chosen: list[str] = []

    def answer(dialog: QDialog) -> bool:
        assert isinstance(dialog, BlocksDialog)
        dialog.structure.setCurrentIndex(dialog.structure.findData(BlockStructure.TWILL_BLOCKS))
        chosen.append(dialog.summary.text())
        return True

    w.run_dialog = answer  # type: ignore[method-assign]
    before = len(thrums_app.windows)
    assert w.ask_substitute_blocks()
    assert "Source: Handwoven, Turned Twills Defined" in chosen[0]
    assert len(thrums_app.windows) == before + 1
    full = thrums_app.windows[-1]
    assert full.document.draft.loom.num_shafts == 4 * num_blocks(w.document.draft)
    assert full.document.draft.num_ends == 4 * w.document.draft.num_ends
    assert "twill blocks" in full.statusBar().currentMessage()


def test_substitute_blocks_needs_a_threaded_profile(thrums_app: ThrumsApp, qtbot: QtBot) -> None:
    from thrums.core.blocks import BlockStructure

    w = open_window(thrums_app, qtbot)
    w.document.draft.threading[:] = False
    errors: list[str] = []
    w.show_error = lambda title, text: errors.append(text)  # type: ignore[method-assign]
    assert w.substitute_blocks(BlockStructure.SUMMER_AND_WINTER) is None
    assert "Thread the profile first" in errors[0]


def test_flip_shed_from_the_draft_menu(thrums_app: ThrumsApp, qtbot: QtBot) -> None:
    w = open_window(thrums_app, qtbot, load_fixture("point_twill").draft)
    before = w.document.draft.copy()
    action = w.actions_by_name["flip_shed"]
    draft_menu = next(m for m in w.menuBar().findChildren(QMenu) if m.title() == "&Draft")
    assert action in draft_menu.actions()
    action.trigger()
    assert w.document.draft.loom.shed_type is ShedType.SINKING
    assert w.statusBar().currentMessage() == "Shafts now sink. Undo to go back."
    assert (w.document.draft.tieup == before.tieup).all()
    w.actions_by_name["undo"].trigger()
    assert w.document.draft == before
    w.actions_by_name["redo"].trigger()
    assert w.document.draft.loom.shed_type is ShedType.SINKING
