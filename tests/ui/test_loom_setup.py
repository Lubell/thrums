"""Stage 7: New Draft, the preset browser, the loom editor, warnings, and refused edits."""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

from PySide6.QtWidgets import QDialog
from pytestqt.qtbot import QtBot

from tests.core.test_change_plan import JACK_4, eight_shaft_draft
from tests.helpers import load_fixture
from tests.ui.gui import click, open_window
from thrums.core.loom import LoomType
from thrums.core.model import ControlMode, Draft, Quadrant
from thrums.core.validate import Violation
from thrums.ui.application import ThrumsApp
from thrums.ui.dialogs.loom_browser import ChooseLoomDialog, LoomBrowser
from thrums.ui.dialogs.loom_editor import LoomEditor
from thrums.ui.dialogs.new_draft import NewDraftDialog
from thrums.ui.layout import Area


def _answer(log: list[Any], answer: bool) -> Callable[..., bool]:
    """A stand-in for a question dialog: records its last argument and answers."""

    def ask(*args: Any) -> bool:
        log.append(args[-1])
        return answer

    return ask


# ---------------------------------------------------------------- New Draft and the browser


def test_choosing_a_preset_creates_a_matching_profile(thrums_app: ThrumsApp, qtbot: QtBot) -> None:
    """SPEC stage 7 acceptance."""
    dialog = thrums_app.make_new_draft_dialog()
    qtbot.addWidget(dialog)
    preset = thrums_app.library.get("generic/countermarch-8s-10t")
    assert preset is not None
    dialog.browser.set_filters(loom_type=LoomType.FLOOR_COUNTERMARCH, shafts=8)
    assert dialog.browser.select(preset.id)
    dialog.ends.setValue(40)
    dialog.picks.setValue(30)
    dialog.title.setText("Rosepath")
    window = thrums_app.create_from_dialog(dialog)
    d = window.document.draft
    assert d.loom == preset.to_profile()
    assert d.loom.preset_id == preset.id
    assert (d.num_ends, d.num_picks, d.num_shafts, d.num_treadles) == (40, 30, 8, 10)
    assert d.meta.title == "Rosepath"
    assert thrums_app.settings.last_loom == preset.id


def test_new_draft_dialog_remembers_the_last_loom(thrums_app: ThrumsApp, qtbot: QtBot) -> None:
    thrums_app.settings.last_loom = "generic/table-8s"
    dialog = thrums_app.make_new_draft_dialog()
    qtbot.addWidget(dialog)
    assert dialog.preset_id() == "generic/table-8s"
    assert dialog.draft().control_mode is ControlMode.LIFTPLAN
    assert (dialog.ends.value(), dialog.picks.value()) == (24, 24)


def test_ctrl_n_opens_the_dialog_and_a_new_window(thrums_app: ThrumsApp, qtbot: QtBot) -> None:
    w = open_window(thrums_app, qtbot)
    shown: list[QDialog] = []

    def accept(dialog: QDialog) -> bool:
        shown.append(dialog)
        assert isinstance(dialog, NewDraftDialog)
        dialog.browser.select("generic/dobby-computer-24s")
        return True

    w.run_dialog = accept  # type: ignore[method-assign]
    before = len(thrums_app.windows)
    w.actions_by_name["new"].trigger()
    assert len(shown) == 1
    assert len(thrums_app.windows) == before + 1
    assert thrums_app.windows[-1].document.draft.num_shafts == 24


def test_cancelled_new_draft_opens_nothing(thrums_app: ThrumsApp, qtbot: QtBot) -> None:
    w = open_window(thrums_app, qtbot)
    w.run_dialog = lambda dialog: False  # type: ignore[method-assign]
    before = len(thrums_app.windows)
    assert thrums_app.ask_new_draft(w) is None
    assert len(thrums_app.windows) == before


def test_browser_filters_by_maker_type_and_shafts(thrums_app: ThrumsApp, qtbot: QtBot) -> None:
    browser = LoomBrowser(thrums_app.library)
    qtbot.addWidget(browser)
    everything = browser.visible_presets()
    assert len(everything) == len(thrums_app.library.presets) == browser.list.count()
    browser.set_filters(shafts=4)
    assert {p.profile.num_shafts for p in browser.visible_presets()} == {4}
    assert browser.list.count() == len(browser.visible_presets())
    browser.set_filters(loom_type=LoomType.DOBBY_COMPUTER)
    assert {p.profile.loom_type for p in browser.visible_presets()} == {LoomType.DOBBY_COMPUTER}
    browser.set_filters(loom_type=LoomType.TABLE, shafts=4)  # the generic table loom has 8
    assert browser.visible_presets() == []
    assert browser.selected() is None
    assert "No loom matches" in browser.details.text()


def test_custom_loom_in_new_draft(thrums_app: ThrumsApp, qtbot: QtBot) -> None:
    dialog = thrums_app.make_new_draft_dialog()
    qtbot.addWidget(dialog)

    def edit(editor: LoomEditor) -> bool:
        editor.name.setText("Little frame loom")
        editor.loom_type.setCurrentIndex(editor.loom_type.findData(LoomType.TABLE))
        editor.shafts.setValue(12)
        return True

    dialog.run_editor = edit  # type: ignore[method-assign]
    dialog.edit_custom()
    d = dialog.draft()
    assert d.loom.name == "Little frame loom"
    assert d.loom.loom_type is LoomType.TABLE
    assert d.num_shafts == 12
    assert d.loom.preset_id is None
    assert "Little frame loom" in dialog.custom_label.text()


# ---------------------------------------------------------------- the loom editor


def test_loom_editor_follows_the_type(thrums_app: ThrumsApp, qtbot: QtBot) -> None:
    preset = thrums_app.library.get("generic/jack-4s-6t")
    assert preset is not None
    editor = LoomEditor(preset.to_profile())
    qtbot.addWidget(editor)
    assert editor.profile() == preset.to_profile()  # untouched: still the preset
    assert not editor.control.isEnabled()
    editor.loom_type.setCurrentIndex(editor.loom_type.findData(LoomType.TABLE))
    assert not editor.treadles.isEnabled()
    p = editor.profile()
    assert p.control_mode is ControlMode.LIFTPLAN
    assert p.num_treadles is None
    assert p.preset_id is None  # no longer the preset
    editor.loom_type.setCurrentIndex(editor.loom_type.findData(LoomType.CUSTOM))
    assert editor.control.isEnabled()
    assert editor.shed.isEnabled()


def test_loom_editor_saves_to_my_looms(thrums_app: ThrumsApp, qtbot: QtBot, tmp_path: Path) -> None:
    preset = thrums_app.library.get("generic/countermarch-8s-10t")
    assert preset is not None
    editor = LoomEditor(preset.to_profile(), looms_dir=tmp_path)
    qtbot.addWidget(editor)
    editor.name.setText("")
    assert not editor.save_button.isEnabled()  # a saved loom needs a name
    editor.name.setText("My Glimåkra")
    editor.width_cm.setValue(120)
    with qtbot.waitSignal(editor.saved) as blocker:
        path = editor.save_to_my_looms()
    assert path == blocker.args[0] == tmp_path / "my-glimakra.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["manufacturer"] == "My Looms"
    assert data["weaving_width_cm"] == 120
    assert editor.profile().preset_id == "my-looms/my-glimakra"
    # Saving again asks before replacing.
    asked: list[str] = []
    editor.ask_replace = _answer(asked, False)  # type: ignore[method-assign]
    assert editor.save_to_my_looms() is None
    assert asked == ["My Glimåkra"]


def test_saved_loom_shows_up_in_the_browser(thrums_app: ThrumsApp, qtbot: QtBot) -> None:
    w = open_window(thrums_app, qtbot)

    def save_and_use(dialog: QDialog) -> bool:
        assert isinstance(dialog, LoomEditor)
        dialog.name.setText("Studio loom")
        assert dialog.save_to_my_looms() is not None
        return True

    w.run_dialog = save_and_use  # type: ignore[method-assign]
    w.ask_edit_loom()
    assert thrums_app.library.get("my-looms/studio-loom") is not None
    assert w.document.draft.loom.name == "Studio loom"
    assert w.document.draft.loom.preset_id == "my-looms/studio-loom"


# ---------------------------------------------------------------- changing the loom


def test_switching_to_a_smaller_loom_reports_what_goes(thrums_app: ThrumsApp, qtbot: QtBot) -> None:
    """SPEC stage 7 acceptance: the user sees exactly what will not fit before anything changes."""
    w = open_window(thrums_app, qtbot, eight_shaft_draft())
    before = w.document.draft.copy()
    asked: list[list[str]] = []
    w.confirm_removal = _answer(asked, False)  # type: ignore[method-assign]
    assert not w.use_loom(JACK_4)
    assert asked
    assert "Ends 5-8, 13-16 are threaded on shafts 5-8" in asked[0][0]
    assert w.document.draft == before  # cancelled: nothing changed

    w.confirm_removal = lambda title, items: True  # type: ignore[method-assign]
    assert w.use_loom(JACK_4)
    assert w.document.draft.loom == JACK_4
    assert w.document.undo_label == "Change loom"
    w.actions_by_name["undo"].trigger()
    assert w.document.draft == before


def test_a_loom_the_draft_cannot_fit_is_explained_and_nothing_changes(
    thrums_app: ThrumsApp, qtbot: QtBot
) -> None:
    d = eight_shaft_draft()
    d.treadling[0, 1] = True  # two treadles on pick 1
    w = open_window(thrums_app, qtbot, d)
    blocked: list[list[Violation]] = []
    w.show_blocked = lambda title, problems: blocked.append(problems)  # type: ignore[method-assign]
    w.confirm_removal = lambda title, items: True  # type: ignore[method-assign]
    one_per_pick = d.loom.__class__.of_type(LoomType.FLOOR_COUNTERMARCH, 8, 10)
    assert not w.use_loom(one_per_pick)
    assert blocked
    assert blocked[0][0].rule == "treadles_per_pick"
    assert w.document.draft == d


def test_change_loom_dialog_moves_the_draft(thrums_app: ThrumsApp, qtbot: QtBot) -> None:
    w = open_window(thrums_app, qtbot)

    def choose(dialog: QDialog) -> bool:
        assert isinstance(dialog, ChooseLoomDialog)
        assert dialog.browser.select("generic/table-8s")
        return True

    w.run_dialog = choose  # type: ignore[method-assign]
    w.actions_by_name["change_loom"].trigger()
    d = w.document.draft
    assert d.loom.preset_id == "generic/table-8s"
    assert d.control_mode is ControlMode.LIFTPLAN
    assert w.sidebar.loom_shafts.text() == "8"


def test_resize_confirms_before_removing_threaded_ends(thrums_app: ThrumsApp, qtbot: QtBot) -> None:
    w = open_window(thrums_app, qtbot, eight_shaft_draft())
    asked: list[list[str]] = []
    w.confirm_removal = _answer(asked, True)  # type: ignore[method-assign]
    assert w.resize_draft(12, 8)
    assert asked == [["Ends 13-16 will be removed, including the threading of ends 13-16."]]
    assert w.document.draft.num_ends == 12
    assert w.resize_draft(20, 10)  # growing removes nothing: no question
    assert len(asked) == 1
    assert w.document.draft.num_ends == 20


# ---------------------------------------------------------------- refused edits


def test_a_hard_edit_is_refused_with_a_message(thrums_app: ThrumsApp, qtbot: QtBot) -> None:
    """SPEC stage 7 acceptance: the generic jack loom allows two treadles per pick."""
    preset = thrums_app.library.get("generic/jack-4s-6t")
    assert preset is not None
    assert preset.profile.max_treadles_per_pick == 2
    w = open_window(thrums_app, qtbot, Draft.new(preset.to_profile(), 8, 8))
    canvas = w.canvas
    for t in (0, 1):
        click(qtbot, canvas, (Area.TREADLING, 0, t))
    assert w.document.draft.treadling[0].sum() == 2
    before = w.document.draft.copy()
    click(qtbot, canvas, (Area.TREADLING, 0, 2))
    assert w.document.draft == before
    message = w.statusBar().currentMessage()
    assert "pick 1" in message.lower()
    assert "2 treadles" in message


# ---------------------------------------------------------------- warnings


def _never_interlacing_draft() -> Draft:
    d = load_fixture("twill_2_2").draft
    d.tieup[:, 3] = False  # end 4 never lifts
    return d


def test_warnings_panel_lists_and_canvas_marks(thrums_app: ThrumsApp, qtbot: QtBot) -> None:
    w = open_window(thrums_app, qtbot, _never_interlacing_draft())
    panel = w.sidebar.warnings
    rules = [v.rule for v in panel.violations]
    assert rules[0] == "end_never_interlaces"
    assert w.sidebar.warnings_section.header.text() == "Warnings (1)"
    assert [h.cols for h in w.canvas.highlights] == [(3,)]
    # Clicking the warning outlines the cells on the canvas.
    panel.rows[0].clicked.emit()
    assert w.canvas._pulse is not None


def test_warnings_follow_edits_after_a_short_pause(thrums_app: ThrumsApp, qtbot: QtBot) -> None:
    w = open_window(thrums_app, qtbot)
    assert w.canvas.highlights == []
    d = w.document.draft
    from thrums.app.commands import PaintCells

    cells = [(t, 3) for t in range(d.num_treadles) if d.tieup[t, 3]]
    assert w.document.execute(PaintCells(Quadrant.TIEUP, cells, False)) == []
    qtbot.waitUntil(lambda: bool(w.canvas.highlights), timeout=2000)
    assert "end_never_interlaces" in [h.rule for h in w.canvas.highlights]


def test_show_warnings_turns_highlights_off(thrums_app: ThrumsApp, qtbot: QtBot) -> None:
    w = open_window(thrums_app, qtbot, _never_interlacing_draft())
    assert w.canvas.highlights
    w.actions_by_name["show_warnings"].trigger()
    assert not thrums_app.settings.show_warnings
    assert w.canvas.highlights == []
    assert not w.actions_by_name["show_warnings"].isChecked()
    assert w.sidebar.warnings.violations  # the panel still lists them
    w.actions_by_name["show_warnings"].trigger()
    assert w.canvas.highlights


def test_a_new_draft_has_only_notes(thrums_app: ThrumsApp, qtbot: QtBot) -> None:
    w = open_window(thrums_app, qtbot, Draft.new(JACK_4, 24, 24))
    assert w.canvas.highlights == []
    title = w.sidebar.warnings_section.header.text()
    assert title.startswith("Warnings (") or title.startswith("Notes (")


def test_a_new_draft_has_notes_not_warnings(thrums_app: ThrumsApp, qtbot: QtBot) -> None:
    w = open_window(thrums_app, qtbot, Draft.new(JACK_4, 8, 8))
    w.refresh_warnings()
    counts = w.sidebar.warnings.counts()
    assert counts[0] == 0
    assert w.sidebar.warnings_section.header.text().startswith("Notes")
    texts = [r.violation.message for r in w.sidebar.warnings.rows]
    assert "Not drafted yet: ends 1-8 and picks 1-8." in texts
    assert w.canvas.highlights == []
