"""Stage 12 in the window: opening WIF files and File > Export WIF."""

from __future__ import annotations

from pathlib import Path

import pytest
from pytestqt.qtbot import QtBot

from tests.helpers import FIXTURES_DIR, load_fixture
from tests.ui.gui import open_window
from thrums.io.native import save
from thrums.io.wif import load_wif, save_wif
from thrums.ui.application import ThrumsApp
from thrums.ui.main_window import MainWindow


def _capture_notes(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    shown: list[str] = []
    monkeypatch.setattr(MainWindow, "show_notes", lambda self, title, text: shown.append(text))
    return shown


def test_a_wif_file_opens_as_a_new_unsaved_draft(
    thrums_app: ThrumsApp, qtbot: QtBot, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    shown = _capture_notes(monkeypatch)
    path = tmp_path / "twill.wif"
    draft = load_fixture("twill_2_2").draft
    save_wif(draft, path)
    w = thrums_app.open_path(path)
    assert w is not None
    assert w.document.path is None  # Save asks for a .thrums name
    assert w.document.dirty
    assert w.document.draft == draft
    assert shown == []  # nothing to report
    asked: list[bool] = []
    w.ask_save_path = lambda: asked.append(True) or None  # type: ignore[method-assign, func-returns-value]
    assert not w.save()
    assert asked == [True]


def test_notes_are_shown_after_opening(
    thrums_app: ThrumsApp, qtbot: QtBot, monkeypatch: pytest.MonkeyPatch
) -> None:
    shown = _capture_notes(monkeypatch)
    w = thrums_app.open_path(FIXTURES_DIR / "wif" / "handwritten_liftplan.wif")
    assert w is not None
    assert w.document.draft.meta.title == "handwritten_liftplan"  # no title in the file
    assert len(shown) == 1
    assert shown[0].startswith("Opened handwritten_liftplan.wif as a new draft.")
    assert "decipoints" in shown[0]


def test_export_wif_keeps_the_window_on_its_file(
    thrums_app: ThrumsApp, qtbot: QtBot, tmp_path: Path
) -> None:
    w = open_window(thrums_app, qtbot, load_fixture("point_twill").draft)
    own = tmp_path / "mine.thrums"
    save(w.document.draft, own)
    w.document.mark_saved(own)
    target = tmp_path / "copy"
    w.ask_export_path = lambda: target.with_suffix(".wif")  # type: ignore[method-assign]
    assert w.actions_by_name["export_wif"].isEnabled()
    w.actions_by_name["export_wif"].trigger()
    assert load_wif(tmp_path / "copy.wif")[0] == w.document.draft
    assert w.document.path == own
    assert not w.document.dirty
    assert "Exported copy.wif" in w.statusBar().currentMessage()
