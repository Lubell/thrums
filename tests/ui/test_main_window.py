"""Main window: saving, closing, autosave, recovery, crashes, shortcuts (SPEC 14.2, 14.3)."""

from __future__ import annotations

import re
import sys
from pathlib import Path

import numpy as np
import pytest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QMessageBox
from pytestqt.qtbot import QtBot

from tests.helpers import load_fixture
from tests.ui.gui import click, open_window
from thrums.app import recovery
from thrums.app import settings as settings_mod
from thrums.app.logs import log_path, setup_logging
from thrums.io.native import load, save
from thrums.ui import theme as theme_mod
from thrums.ui.application import ThrumsApp, default_draft
from thrums.ui.crash import KEEP_WORKING, QUIT, CrashHandler
from thrums.ui.layout import Area
from thrums.ui.main_window import MainWindow

Button = QMessageBox.StandardButton


def _dirty(w: MainWindow, qtbot: QtBot) -> None:
    click(qtbot, w.canvas, (Area.THREADING, 0, 2))
    assert w.document.dirty


# ---------------------------------------------------------------- closing


def test_close_with_unsaved_changes_asks(thrums_app: ThrumsApp, qtbot: QtBot) -> None:
    w = open_window(thrums_app, qtbot)
    _dirty(w, qtbot)
    asked: list[bool] = []

    def cancel() -> Button:
        asked.append(True)
        return Button.Cancel

    w.ask_unsaved = cancel  # type: ignore[method-assign]
    assert not w.close()
    assert asked == [True]
    assert w in thrums_app.windows
    w.ask_unsaved = lambda: Button.Discard  # type: ignore[method-assign]
    assert w.close()
    assert w not in thrums_app.windows


def test_close_and_save(thrums_app: ThrumsApp, qtbot: QtBot, tmp_path: Path) -> None:
    w = open_window(thrums_app, qtbot)
    _dirty(w, qtbot)
    target = tmp_path / "kept.thrums"
    w.ask_unsaved = lambda: Button.Save  # type: ignore[method-assign]
    w.ask_save_path = lambda: target  # type: ignore[method-assign]
    assert w.close()
    assert load(target).threading[0].tolist() == [False, False, True, False]


def test_close_save_cancelled_keeps_the_window(thrums_app: ThrumsApp, qtbot: QtBot) -> None:
    w = open_window(thrums_app, qtbot)
    _dirty(w, qtbot)
    w.ask_unsaved = lambda: Button.Save  # type: ignore[method-assign]
    w.ask_save_path = lambda: None  # type: ignore[method-assign]
    assert not w.close()
    assert w in thrums_app.windows


def test_clean_window_closes_without_asking(thrums_app: ThrumsApp, qtbot: QtBot) -> None:
    w = open_window(thrums_app, qtbot)

    def fail() -> Button:
        raise AssertionError("should not ask")

    w.ask_unsaved = fail  # type: ignore[method-assign]
    assert w.close()


def test_quit_stops_when_a_window_cancels(thrums_app: ThrumsApp, qtbot: QtBot) -> None:
    a, b = open_window(thrums_app, qtbot), open_window(thrums_app, qtbot)
    _dirty(b, qtbot)
    b.ask_unsaved = lambda: Button.Cancel  # type: ignore[method-assign]
    thrums_app.quit()
    assert b in thrums_app.windows
    assert a not in thrums_app.windows


# ---------------------------------------------------------------- saving


def test_save_refused_for_newer_file_offers_save_as(
    thrums_app: ThrumsApp, qtbot: QtBot, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    newer = tmp_path / "newer.thrums"
    newer.write_text('{"format": "thrums", "version": 99}', encoding="utf-8")
    w = open_window(thrums_app, qtbot)
    w.document.path = newer
    _dirty(w, qtbot)
    monkeypatch.setattr(QMessageBox, "warning", staticmethod(lambda *a: Button.Save))
    other = tmp_path / "other.thrums"
    w.ask_save_path = lambda: other  # type: ignore[method-assign]
    assert w.save()
    assert newer.read_text(encoding="utf-8") == '{"format": "thrums", "version": 99}'
    assert other.is_file()
    assert w.document.path == other


def test_save_error_is_reported(
    thrums_app: ThrumsApp, qtbot: QtBot, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    w = open_window(thrums_app, qtbot)
    _dirty(w, qtbot)
    shown: list[str] = []
    w.show_error = lambda title, text: shown.append(text)  # type: ignore[method-assign]
    w.ask_save_path = lambda: tmp_path / "missing" / "x.thrums"  # type: ignore[method-assign]
    assert not w.save()
    assert w.document.dirty
    assert shown
    assert "x.thrums" in shown[0]


def test_save_as_adds_the_extension(thrums_app: ThrumsApp, qtbot: QtBot, tmp_path: Path) -> None:
    w = open_window(thrums_app, qtbot)
    w.ask_save_path = lambda: tmp_path / "plain.thrums"  # type: ignore[method-assign]
    assert w.save_as()
    assert (tmp_path / "plain.thrums").is_file()


def test_open_into_a_pristine_window(thrums_app: ThrumsApp, qtbot: QtBot, tmp_path: Path) -> None:
    path = tmp_path / "twill.thrums"
    save(load_fixture("twill_2_2").draft, path)
    blank = thrums_app.new_draft()
    assert blank.is_pristine
    opened = thrums_app.open_path(path, blank)
    assert opened is not None
    assert blank not in thrums_app.windows
    assert len(thrums_app.windows) == 1


def test_default_draft_uses_the_generic_jack_loom() -> None:
    d = default_draft()
    assert (d.num_ends, d.num_picks, d.num_shafts, d.num_treadles) == (24, 24, 4, 6)


def test_title_edit_is_undoable(thrums_app: ThrumsApp, qtbot: QtBot) -> None:
    w = open_window(thrums_app, qtbot)
    edit = w.sidebar.title_edit
    edit.setText("Rosepath")
    edit.editingFinished.emit()
    assert w.document.draft.meta.title == "Rosepath"
    w.actions_by_name["undo"].trigger()
    assert w.document.draft.meta.title == "2/2 twill"


def test_collapsed_draft_section_shows_the_title(thrums_app: ThrumsApp, qtbot: QtBot) -> None:
    w = open_window(thrums_app, qtbot)
    section = w.sidebar.draft_section
    assert section.header.text() == "Draft"
    section.header.click()  # collapse
    assert not section.body.isVisible()
    assert section.header.text() == "Draft - 2/2 twill"
    w.sidebar.title_edit.setText("Bob")
    w.sidebar.title_edit.editingFinished.emit()
    assert section.header.text() == "Draft - Bob"
    w.actions_by_name["undo"].trigger()
    assert section.header.text() == "Draft - 2/2 twill"
    section.header.click()  # expand
    assert section.header.text() == "Draft"
    w.sidebar.loom_section.header.click()
    assert w.sidebar.loom_section.header.text() == "Loom"  # only the draft gets a summary


def test_undo_menu_names_the_edit(thrums_app: ThrumsApp, qtbot: QtBot) -> None:
    w = open_window(thrums_app, qtbot)
    assert not w.actions_by_name["undo"].isEnabled()
    _dirty(w, qtbot)
    assert w.actions_by_name["undo"].text().replace("&", "") == "Undo Thread"
    assert w.isWindowModified()
    w.actions_by_name["undo"].trigger()
    assert w.actions_by_name["redo"].text().replace("&", "") == "Redo Thread"
    assert not w.isWindowModified()


# ---------------------------------------------------------------- autosave and recovery


def test_autosave_writes_and_clears_recovery(thrums_app: ThrumsApp, qtbot: QtBot) -> None:
    w = open_window(thrums_app, qtbot)
    assert w.autosave_timer.interval() == 60_000
    assert w.autosave() is None  # nothing to keep yet
    _dirty(w, qtbot)
    path = w.autosave()
    assert path is not None
    assert path.parent == recovery.recovery_dir()
    assert load(path) == w.document.draft
    assert w.autosave() is None  # no change since the last copy
    w.document.undo()  # back to the saved state: the copy is no longer needed
    assert not path.exists()


def test_clean_close_removes_recovery(thrums_app: ThrumsApp, qtbot: QtBot) -> None:
    w = open_window(thrums_app, qtbot)
    _dirty(w, qtbot)
    path = w.autosave()
    assert path is not None
    w.ask_unsaved = lambda: Button.Discard  # type: ignore[method-assign]
    w.close()
    assert not path.exists()


def _leftover(tmp_path: Path) -> recovery.RecoveryEntry:
    draft = load_fixture("point_twill").draft
    original = tmp_path / "point.thrums"
    recovery.write("abc123", draft, original)
    meta = recovery.recovery_dir() / "abc123.json"
    meta.write_text(meta.read_text().replace(f'"pid": {_pid()}', '"pid": 0'), encoding="utf-8")
    (entry,) = recovery.pending()
    return entry


def _pid() -> int:
    import os

    return os.getpid()


def test_startup_restores_leftover_work(
    thrums_app: ThrumsApp, qtbot: QtBot, tmp_path: Path
) -> None:
    entry = _leftover(tmp_path)
    seen: list[list[str]] = []

    def restore(entries: list[recovery.RecoveryEntry]) -> str:
        seen.append([e.display_name for e in entries])
        return "restore"

    thrums_app.ask_recovery = restore  # type: ignore[method-assign]
    (w,) = thrums_app.offer_recovery()
    assert seen == [["point.thrums"]]
    assert w.document.dirty
    assert w.document.path == tmp_path / "point.thrums"
    assert w.document.draft == load_fixture("point_twill").draft
    assert w.recovery_id == entry.id
    assert recovery.pending() == []  # claimed by this running session


def test_startup_discard_and_keep(thrums_app: ThrumsApp, tmp_path: Path) -> None:
    _leftover(tmp_path)
    thrums_app.ask_recovery = lambda entries: "keep"  # type: ignore[method-assign]
    assert thrums_app.offer_recovery() == []
    assert len(recovery.pending()) == 1
    thrums_app.ask_recovery = lambda entries: "discard"  # type: ignore[method-assign]
    assert thrums_app.offer_recovery() == []
    assert recovery.pending() == []
    assert not any(recovery.recovery_dir().iterdir())


# ---------------------------------------------------------------- crashes


def test_crash_handler_logs_keeps_work_and_asks(thrums_app: ThrumsApp, qtbot: QtBot) -> None:
    setup_logging()
    w = open_window(thrums_app, qtbot)
    _dirty(w, qtbot)
    asked: list[str] = []
    handler = thrums_app.crash

    def ask(title: str, text: str) -> str:
        asked.append(text)
        return KEEP_WORKING

    handler.ask = ask
    try:
        raise ValueError("boom in a slot")
    except ValueError:
        kind, exc, tb = sys.exc_info()
        assert kind is not None
        assert exc is not None
        handler.handle(kind, exc, tb)
    assert len(asked) == 1
    assert str(log_path()) in asked[0]
    assert "unsaved work has been kept" in asked[0]
    assert "Traceback" not in asked[0]
    assert "boom in a slot" in log_path().read_text(encoding="utf-8")
    assert (recovery.recovery_dir() / f"{w.recovery_id}.thrums").is_file()
    assert w in thrums_app.windows  # kept working


def test_crash_handler_quit_choice() -> None:
    quits: list[bool] = []
    handler = CrashHandler(lambda: [], lambda: quits.append(True))
    handler.ask = lambda title, text: QUIT
    handler.handle(RuntimeError, RuntimeError("x"), None)
    assert quits == [True]


def test_crash_handler_ignores_errors_while_its_dialog_is_up() -> None:
    calls: list[str] = []
    handler = CrashHandler(lambda: [], lambda: None)

    def ask(title: str, text: str) -> str:
        calls.append(text)
        handler.handle(RuntimeError, RuntimeError("second"), None)  # nested
        return KEEP_WORKING

    handler.ask = ask
    handler.handle(RuntimeError, RuntimeError("first"), None)
    assert len(calls) == 1


def test_crash_handler_install_and_uninstall() -> None:
    handler = CrashHandler(lambda: [], lambda: None)
    before = sys.excepthook
    handler.install()
    try:
        assert sys.excepthook == handler.handle
    finally:
        handler.uninstall()
    assert sys.excepthook is before


def test_quit_after_crash_keeps_recovery(
    thrums_app: ThrumsApp, qtbot: QtBot, monkeypatch: pytest.MonkeyPatch
) -> None:
    w = open_window(thrums_app, qtbot)
    _dirty(w, qtbot)
    path = w.autosave()
    assert path is not None

    class FakeApp:
        code: int | None = None

        def exit(self, code: int) -> None:
            self.code = code

    fake = FakeApp()
    monkeypatch.setattr(thrums_app, "qapp", fake)
    thrums_app.quit_after_crash()
    assert fake.code == 1
    assert path.exists()
    assert thrums_app.windows == []


# ---------------------------------------------------------------- shortcuts and help


REQUIRED_SHORTCUTS = [
    "new",
    "open",
    "save",
    "save_as",
    "close",
    "quit",
    "undo",
    "redo",
    "tool_draw",
    "tool_erase",
    "zoom_in",
    "zoom_out",
    "zoom_reset",
    "zoom_fit",
    "shortcuts",
]


def test_every_tool_and_common_action_has_a_shortcut(thrums_app: ThrumsApp, qtbot: QtBot) -> None:
    w = open_window(thrums_app, qtbot)
    for name in REQUIRED_SHORTCUTS:
        keys = [k for k in w.actions_by_name[name].shortcuts() if not k.isEmpty()]
        assert keys, name


def test_shortcuts_are_unique(thrums_app: ThrumsApp, qtbot: QtBot) -> None:
    w = open_window(thrums_app, qtbot)
    seen: dict[str, str] = {}
    for name, action in w.actions_by_name.items():
        for key in action.shortcuts():
            text = key.toString()
            assert text not in seen, f"{text} is used by {seen[text]} and {name}"
            seen[text] = name


def test_overlay_lists_every_shortcut(thrums_app: ThrumsApp, qtbot: QtBot) -> None:
    from thrums.ui.overlay import key_text

    w = open_window(thrums_app, qtbot)
    w.actions_by_name["shortcuts"].trigger()
    assert w.overlay.isVisible()
    listed = " | ".join(keys for keys, _ in w.overlay.all_entries())
    for name, action in w.actions_by_name.items():
        for key in action.shortcuts():
            assert key_text(key) in listed, (name, key_text(key))
    assert "Arrow keys" in listed
    w.overlay.grab()  # paints without errors
    QTest.keyClick(w.overlay, Qt.Key.Key_Escape)
    assert not w.overlay.isVisible()


def _tool(w: MainWindow) -> object:
    return w.canvas.tool


def test_tool_shortcuts_switch_tools(thrums_app: ThrumsApp, qtbot: QtBot) -> None:
    from thrums.ui.canvas import Tool

    w = open_window(thrums_app, qtbot)
    w.actions_by_name["tool_erase"].trigger()
    assert _tool(w) is Tool.ERASE
    assert w.tool_buttons[Tool.ERASE].isChecked()
    w.tool_buttons[Tool.DRAW].click()
    assert _tool(w) is Tool.DRAW
    assert w.actions_by_name["tool_draw"].isChecked()


# ---------------------------------------------------------------- settings and look


def test_view_choices_are_saved(thrums_app: ThrumsApp, qtbot: QtBot) -> None:
    w = open_window(thrums_app, qtbot)
    w.actions_by_name["theme_dark"].trigger()
    w.actions_by_name["drawdown_color"].trigger()
    w.actions_by_name["layout_european"].trigger()
    stored = settings_mod.load()
    assert stored.theme == "dark"
    assert stored.drawdown == "color"
    assert stored.convention.name.value == "european"
    assert w.canvas.theme is theme_mod.EVENING
    assert thrums_app.qapp.styleSheet().count(theme_mod.EVENING.colors.paper_shade) > 0
    w.actions_by_name["theme_light"].trigger()
    assert w.canvas.theme is theme_mod.LIGHT


def test_zoom_is_remembered(thrums_app: ThrumsApp, qtbot: QtBot) -> None:
    w = open_window(thrums_app, qtbot)
    assert w.zoom_label.text() == "Zoom 100%"  # 24 px cells (DECISIONS 2026-12-14)
    w.actions_by_name["zoom_in"].trigger()
    assert w.canvas.cell == 28
    assert settings_mod.load().cell == 28
    assert w.zoom_label.text() == "Zoom 117%"


def test_sidebar_shows_draft_and_loom(thrums_app: ThrumsApp, qtbot: QtBot) -> None:
    w = open_window(thrums_app, qtbot)
    assert w.sidebar.size_value.text() == "4 ends, 4 picks"
    assert w.sidebar.loom_shafts.text() == "4"
    w.actions_by_name["sidebar"].trigger()
    assert not w.sidebar.isVisible()
    assert not settings_mod.load().sidebar


def test_status_bar_shows_loom_and_size(thrums_app: ThrumsApp, qtbot: QtBot) -> None:
    w = open_window(thrums_app, qtbot)
    assert w.loom_label.text() == w.document.draft.loom.name
    assert w.size_label.text() == "4 ends, 4 picks"


UI_DIR = Path(theme_mod.__file__).parent
_LITERAL_UI_TEXT = re.compile(
    r"\.(setText|setToolTip|setWindowTitle|setPlaceholderText|addMenu|setInformativeText)"
    r"\(\s*\"[A-Za-z]"
    r"|QAction\(\s*\"|QLabel\(\s*\"[A-Za-z]|addButton\(\s*\"[A-Za-z]"
)


def test_user_facing_strings_are_translatable() -> None:
    """SPEC 14.3: UI text goes through tr() or QCoreApplication.translate."""
    offenders = [
        f"{path.name}:{n}: {line.strip()}"
        for path in sorted(UI_DIR.rglob("*.py"))
        for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1)
        if _LITERAL_UI_TEXT.search(line)
    ]
    assert offenders == []


def test_no_em_dashes_in_ui_text() -> None:
    for path in sorted(UI_DIR.rglob("*.py")):
        assert "—" not in path.read_text(encoding="utf-8"), path.name


def test_window_title(thrums_app: ThrumsApp, qtbot: QtBot) -> None:
    w = open_window(thrums_app, qtbot)
    assert w.windowTitle().startswith("2/2 twill")
    assert np.array_equal(w.document.draft.threading, load_fixture("twill_2_2").draft.threading)


def test_only_draft_starts_expanded(thrums_app: ThrumsApp, qtbot: QtBot) -> None:
    w = open_window(thrums_app, qtbot)
    s = w.sidebar
    expanded = {
        sec.title: sec.header.isChecked()
        for sec in (
            s.draft_section,
            s.loom_section,
            s.cloth_section,
            s.yarns_section,
            s.quantities_section,
            s.palette_section,
            s.analysis_section,
            s.warnings_section,
        )
    }
    assert [t for t, on in expanded.items() if on] == ["Draft"]
    # Loom starts closed (DECISIONS 2026-12-15) but its heading still says what it is.
    assert s.loom_section.header.text() == "Loom - 4 shafts, rising shed"
    assert s.draft_section.body.isVisible()
    assert not s.cloth_section.body.isVisible()
    s.cloth_section.header.click()
    assert s.cloth_section.body.isVisible()


def test_a_damaged_copy_is_kept_and_the_rest_restored(
    thrums_app: ThrumsApp, qtbot: QtBot, tmp_path: Path
) -> None:
    good = _leftover(tmp_path)
    recovery.write("broken", load_fixture("twill_2_2").draft, tmp_path / "twill.thrums")
    broken = recovery.recovery_dir() / "broken.thrums"
    broken.write_text('{"format": "thrums", "version": 4, "meta"', encoding="utf-8")  # cut off
    meta = recovery.recovery_dir() / "broken.json"
    meta.write_text(meta.read_text().replace(f'"pid": {_pid()}', '"pid": 0'), encoding="utf-8")
    warnings: list[tuple[str, str]] = []
    thrums_app.show_warning = lambda title, text, parent=None: warnings.append((title, text))  # type: ignore[method-assign]
    thrums_app.ask_recovery = lambda entries: "restore"  # type: ignore[method-assign]
    (w,) = thrums_app.offer_recovery()
    assert w.recovery_id == good.id
    ((title, text),) = warnings
    assert title == "Could Not Restore"
    assert text.startswith("The saved copy of twill.thrums is damaged and could not be opened.")
    assert str(broken) in text
    assert broken.exists()  # kept, never deleted
    assert [e.id for e in recovery.pending()] == ["broken"]  # offered again next time
