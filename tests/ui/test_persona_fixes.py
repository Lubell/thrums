"""The persona walkthrough's findings, fixed (DECISIONS 2026-12-14, persona fixes):
printing and export notes, Resize filling new threads, Fill to Edge starting from the
repeat, and Ctrl+S straight after the Save As file chooser."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QKeySequence
from PySide6.QtPrintSupport import QPrinter
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QDialog, QFileDialog, QLineEdit, QMenu
from pytestqt.qtbot import QtBot

from tests.helpers import load_fixture
from tests.ui.gui import open_window
from thrums.core.model import resize
from thrums.core.transforms import Axis, Span, continue_pattern
from thrums.io import native
from thrums.ui.application import ThrumsApp
from thrums.ui.dialogs.resize import ResizeDialog
from thrums.ui.dialogs.saved import SavedDialog
from thrums.ui.dialogs.transform import Kind, TransformDialog
from thrums.ui.main_window import MainWindow


def _shafts(w: MainWindow) -> list[int]:
    return [int(r.argmax()) + 1 if r.any() else 0 for r in w.document.draft.threading]


def _pdf_printer(path: Path) -> QPrinter:
    printer = QPrinter()
    printer.setOutputFormat(QPrinter.OutputFormat.PdfFormat)
    printer.setOutputFileName(str(path))
    return printer


# ---------------------------------------------------------------- printing


def test_print_loom_cards_is_in_the_file_menu_with_ctrl_p(
    thrums_app: ThrumsApp, qtbot: QtBot
) -> None:
    w = open_window(thrums_app, qtbot)
    action = w.actions_by_name["print_cards"]
    assert action.text() == "&Print Loom Cards..."
    assert action.shortcut() == QKeySequence(QKeySequence.StandardKey.Print)
    assert action.shortcut().toString() == "Ctrl+P"
    file_menu = w.menuBar().actions()[0].menu()
    assert isinstance(file_menu, QMenu)
    assert action in file_menu.actions()


def test_print_sends_the_cards_and_says_so(
    thrums_app: ThrumsApp, qtbot: QtBot, tmp_path: Path
) -> None:
    w = open_window(thrums_app, qtbot, load_fixture("point_twill").draft)
    target = tmp_path / "printed.pdf"
    w.ask_printer = lambda: _pdf_printer(target)  # type: ignore[method-assign]
    notes: list[tuple[str, str]] = []
    w.show_notes = lambda title, text: notes.append((title, text))  # type: ignore[method-assign]
    w.actions_by_name["print_cards"].trigger()
    assert target.read_bytes().startswith(b"%PDF")
    assert notes == [("Loom Cards Printed", f"Sent 1 page of loom cards to {target}.")]
    assert not w.document.dirty


def test_canceling_the_print_dialog_does_nothing(thrums_app: ThrumsApp, qtbot: QtBot) -> None:
    w = open_window(thrums_app, qtbot)
    w.ask_printer = lambda: None  # type: ignore[method-assign]
    notes: list[str] = []
    w.show_notes = lambda title, text: notes.append(title)  # type: ignore[method-assign]
    assert not w.print_cards()
    assert notes == []


# ---------------------------------------------------------------- the note after an export


def test_export_cards_shows_where_they_went(
    thrums_app: ThrumsApp, qtbot: QtBot, tmp_path: Path
) -> None:
    w = open_window(thrums_app, qtbot)
    target = tmp_path / "cards.pdf"
    opened: list[str] = []
    w.ask_cards_path = lambda: target  # type: ignore[method-assign]
    w.open_location = lambda url: opened.append(url.toLocalFile()) or True  # type: ignore[method-assign, func-returns-value]
    assert w.export_cards()
    dialog = w.saved_dialog
    assert isinstance(dialog, SavedDialog)
    assert dialog.isVisible()
    assert not dialog.isModal()
    assert dialog.message.text() == f"Loom cards saved to {target}"
    assert {b.text() for b in dialog.buttons.buttons()} == {"Open", "Show in Folder", "Close"}
    dialog.open_button.click()
    assert opened == [str(target)]
    assert not dialog.isVisible()
    assert w.export_cards()
    assert w.saved_dialog is not dialog  # one note at a time
    w.saved_dialog.folder_button.click()  # type: ignore[union-attr]
    assert opened == [str(target), str(tmp_path)]


def test_a_file_that_will_not_open_is_explained(qtbot: QtBot, tmp_path: Path) -> None:
    dialog = SavedDialog("Image Saved", "Image saved", tmp_path / "a.png", lambda url: False)
    qtbot.addWidget(dialog)
    dialog.show()
    assert not dialog.open_file()
    assert dialog.isVisible()
    assert dialog.problem.isVisible()
    assert "could not open" in dialog.problem.text()


def test_every_export_shows_a_note(thrums_app: ThrumsApp, qtbot: QtBot, tmp_path: Path) -> None:
    w = open_window(thrums_app, qtbot)
    seen: list[tuple[str, str]] = []

    def show_saved(title: str, text: str, path: Path, note: str = "") -> None:
        seen.append((title, text))

    w.show_saved = show_saved  # type: ignore[method-assign, assignment]
    w.ask_export_path = lambda: tmp_path / "copy.wif"  # type: ignore[method-assign]
    w.ask_cards_path = lambda: tmp_path / "cards.pdf"  # type: ignore[method-assign]
    w.ask_image_path = lambda fmt: tmp_path / f"picture{fmt.extension}"  # type: ignore[method-assign]
    w.run_dialog = lambda dialog: True  # type: ignore[method-assign]
    assert w.export_wif()
    assert w.ask_export_image()
    assert w.export_cards()
    assert [t for t, _ in seen] == ["WIF File Saved", "Image Saved", "Loom Cards Saved"]
    assert seen[0][1] == f"WIF copy saved to {tmp_path / 'copy.wif'}"


def test_saving_shows_in_the_sidebar(thrums_app: ThrumsApp, qtbot: QtBot, tmp_path: Path) -> None:
    w = open_window(thrums_app, qtbot)
    assert w.sidebar.file_value.text() == "Not saved yet"
    w.ask_save_path = lambda: tmp_path / "twill.thrums"  # type: ignore[method-assign]
    assert w.save()
    assert w.sidebar.file_value.text() == "Saved as twill.thrums"
    w.actions_by_name["invert_tieup"].trigger()
    assert w.sidebar.file_value.text() == "twill.thrums, with unsaved changes"


def test_a_refused_menu_command_is_explained_in_a_dialog(
    thrums_app: ThrumsApp, qtbot: QtBot
) -> None:
    w = open_window(thrums_app, qtbot)
    errors: list[tuple[str, str]] = []
    w.show_error = lambda title, text: errors.append((title, text))  # type: ignore[method-assign]
    w.canvas.set_selection((Axis.ENDS, Span(0, w.document.draft.num_ends)))
    assert not w.delete_selection()
    assert errors == [("Nothing Was Changed", "Keep at least one end.")]


# ---------------------------------------------------------------- resize


def _resize_answer(ends: int, *, empty: bool = False) -> Callable[[QDialog], bool]:
    def run(dialog: QDialog) -> bool:
        assert isinstance(dialog, ResizeDialog)
        assert not dialog.continue_button.isEnabled()  # nothing added yet: no question
        dialog.ends.setValue(ends)
        assert dialog.continue_button.isEnabled()
        assert dialog.continue_button.isChecked()  # the default
        if empty:
            dialog.empty_button.setChecked(True)
        return True

    return run


def test_resize_continues_the_pattern_by_default(thrums_app: ThrumsApp, qtbot: QtBot) -> None:
    w = open_window(thrums_app, qtbot)
    before = w.document.draft.copy()
    n = before.num_ends
    w.run_dialog = _resize_answer(n * 2)  # type: ignore[method-assign, assignment]
    w.ask_resize()
    assert _shafts(w) == _shafts(w)[:n] * 2
    assert 0 not in _shafts(w)
    assert w.document.undo_label == "Resize draft"
    w.actions_by_name["undo"].trigger()
    assert w.document.draft == before


def test_resize_can_leave_the_new_ends_empty(thrums_app: ThrumsApp, qtbot: QtBot) -> None:
    w = open_window(thrums_app, qtbot)
    n = w.document.draft.num_ends
    w.run_dialog = _resize_answer(n + 3, empty=True)  # type: ignore[method-assign, assignment]
    w.ask_resize()
    assert _shafts(w)[n:] == [0, 0, 0]


# ---------------------------------------------------------------- fill to edge


def test_fill_to_edge_starts_from_the_repeat(thrums_app: ThrumsApp, qtbot: QtBot) -> None:
    w = open_window(thrums_app, qtbot)
    w.resize_draft(12, w.document.draft.num_picks)  # 4 threaded ends, 8 empty ones
    d = TransformDialog(Kind.FILL, w.document.draft, None, w)
    qtbot.addWidget(d)
    assert (d.first.value(), d.last.value()) == (1, 4)
    assert d.ok.isEnabled()
    assert d.first_label.text() == "First end"
    assert d.effect.text() == (
        "Repeats ends 1 to 4 across the rest of the draft, so ends 5 to 12 become copies "
        "of them. The draft stays 12 ends."
    )
    w.run_dialog = lambda dialog: True  # type: ignore[method-assign]
    assert w.ask_transform(Kind.FILL)
    assert _shafts(w) == _shafts(w)[:4] * 3


def test_fill_to_edge_says_why_there_is_nothing_to_fill(qtbot: QtBot) -> None:
    four = load_fixture("twill_2_2").draft
    draft = continue_pattern(resize(four, num_ends=8), Axis.ENDS, four.num_ends)
    d = TransformDialog(Kind.FILL, draft, None)
    qtbot.addWidget(d)
    assert not d.ok.isEnabled()
    assert d.effect.text().startswith("Nothing to fill: the rest of the draft already repeats")
    d.first.setValue(1)
    d.last.setValue(draft.num_ends)
    assert d.effect.text().startswith("Nothing to fill: ends 1 to")
    blank = draft.copy()
    blank.threading[:] = False
    e = TransformDialog(Kind.FILL, blank, None)
    qtbot.addWidget(e)
    e.last.setValue(2)
    assert e.effect.text() == "Nothing to repeat: there is no threading in ends 1 to 2 yet."


# ---------------------------------------------------------------- Ctrl+S after Save As


def test_ctrl_s_right_after_the_save_as_chooser_closes(
    thrums_app: ThrumsApp, qtbot: QtBot, tmp_path: Path
) -> None:
    """The persona run once saw Ctrl+S do nothing after the file chooser. With Qt's own
    chooser (as offscreen), focus comes back and the shortcut saves."""
    QApplication.setAttribute(Qt.ApplicationAttribute.AA_DontUseNativeDialogs, True)
    try:
        w = open_window(thrums_app, qtbot)
        w.activateWindow()
        qtbot.waitUntil(w.isActiveWindow, timeout=2000)
        target = tmp_path / "chosen.thrums"

        def answer() -> None:
            chooser = QApplication.activeModalWidget()
            if not isinstance(chooser, QFileDialog):
                QTimer.singleShot(20, answer)
                return
            name = chooser.findChild(QLineEdit, "fileNameEdit")
            assert name is not None
            name.setText(str(target))
            chooser.accept()

        QTimer.singleShot(0, answer)
        assert w.save_as()
        assert native.load(target) == w.document.draft
        w.actions_by_name["invert_tieup"].trigger()
        assert w.document.dirty
        qtbot.waitUntil(w.isActiveWindow, timeout=2000)
        focus = QApplication.focusWidget() or w
        QTest.keyClick(focus, Qt.Key.Key_S, Qt.KeyboardModifier.ControlModifier)
        assert not w.document.dirty
        assert native.load(target) == w.document.draft
    finally:
        QApplication.setAttribute(Qt.ApplicationAttribute.AA_DontUseNativeDialogs, False)
