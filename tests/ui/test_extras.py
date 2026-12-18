"""Three usability items after the persona fixes (DECISIONS 2026-12-15): the tie-up
notation label, the draft size that opens Resize Draft, and keyboard shortcuts that
confirm exactly like their menu commands."""

from __future__ import annotations

import dataclasses
from pathlib import Path
from typing import Any

import pytest
from PySide6.QtCore import QRectF, Qt, QUrl
from PySide6.QtGui import QFontInfo
from PySide6.QtPrintSupport import QPrinter
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QMenu, QPushButton
from pytestqt.qtbot import QtBot

from tests.helpers import load_fixture
from tests.ui.gui import open_window
from thrums.convention import AMERICAN, EUROPEAN
from thrums.core.model import Draft, ShedType
from thrums.ui.application import ThrumsApp
from thrums.ui.dialogs.resize import ResizeDialog
from thrums.ui.layout import Area
from thrums.ui.main_window import MainWindow
from thrums.ui.theme import contrast_ratio


def _sinking(draft: Draft) -> Draft:
    draft.loom = dataclasses.replace(draft.loom, shed_type=ShedType.SINKING)
    return draft


# ---------------------------------------------------------------- notation label


@pytest.mark.parametrize(
    ("convention", "shed", "label"),
    [
        (AMERICAN, ShedType.RISING, None),
        (AMERICAN, ShedType.SINKING, "Filled = shaft rises"),
        (EUROPEAN, ShedType.SINKING, None),
        (EUROPEAN, ShedType.RISING, "Filled = shaft sinks"),
    ],
    ids=["american-rising", "american-sinking", "european-sinking", "european-rising"],
)
def test_the_notation_label_shows_only_when_filled_differs_from_the_shed(
    convention: Any, shed: ShedType, label: str | None, thrums_app: ThrumsApp, qtbot: QtBot
) -> None:
    draft = load_fixture("twill_2_2").draft
    draft.loom = dataclasses.replace(draft.loom, shed_type=shed)
    thrums_app.set_convention(convention)
    try:
        w = open_window(thrums_app, qtbot, draft)
        assert w.canvas.notation_label() == label
        assert (w.canvas.notation_rect() is None) == (label is None)
    finally:
        thrums_app.set_convention(AMERICAN)


@pytest.mark.parametrize("convention", [AMERICAN, EUROPEAN], ids=["above", "below"])
@pytest.mark.parametrize("fixture", ["twill_2_2", "twill_2_2_liftplan"])
def test_the_notation_label_sits_by_the_tieup_without_covering_cells(
    convention: Any, fixture: str, thrums_app: ThrumsApp, qtbot: QtBot
) -> None:
    draft = load_fixture(fixture).draft
    if convention is AMERICAN:
        draft = _sinking(draft)
    thrums_app.set_convention(convention)
    try:
        w = open_window(thrums_app, qtbot, draft)
        canvas = w.canvas
        rect = canvas.notation_rect()
        assert isinstance(rect, QRectF)
        side = Area.TIEUP if Area.TIEUP in canvas._layout else Area.LIFTPLAN
        grid = canvas.block_rect(side)
        assert grid.left() - 1 <= rect.left() < grid.right()  # in the tie-up's column
        for area in canvas._layout.blocks:
            assert not rect.intersects(canvas.block_rect(area)), area
        assert canvas.viewport().rect().contains(rect.toAlignedRect())
    finally:
        thrums_app.set_convention(AMERICAN)


def test_the_notation_label_is_readable(thrums_app: ThrumsApp, qtbot: QtBot) -> None:
    w = open_window(thrums_app, qtbot, _sinking(load_fixture("twill_2_2").draft))
    assert QFontInfo(w.canvas._notation_font()).pixelSize() >= 14
    c = thrums_app.theme.colors
    assert contrast_ratio(c.ink, c.paper_shade) >= 4.5
    thrums_app.set_text_size("larger")
    try:
        assert QFontInfo(w.canvas._notation_font()).pixelSize() == 21
    finally:
        thrums_app.set_text_size("normal")
    # It is painted: the label's middle is not plain paper.
    rect = w.canvas.notation_rect()
    assert rect is not None
    image = w.canvas.viewport().grab().toImage()
    ratio = image.devicePixelRatio()
    pixel = image.pixelColor(round(rect.left() * ratio + 2), round(rect.center().y() * ratio))
    assert pixel.name().upper() == c.paper_shade.upper()


def test_flip_shed_shows_and_hides_the_label(thrums_app: ThrumsApp, qtbot: QtBot) -> None:
    w = open_window(thrums_app, qtbot)
    assert w.canvas.notation_label() is None
    w.actions_by_name["flip_shed"].trigger()
    assert w.canvas.notation_label() == "Filled = shaft rises"
    w.actions_by_name["undo"].trigger()
    assert w.canvas.notation_label() is None


# ---------------------------------------------------------------- size opens Resize


def test_the_draft_size_opens_resize_draft(thrums_app: ThrumsApp, qtbot: QtBot) -> None:
    w = open_window(thrums_app, qtbot)
    button = w.sidebar.size_value
    assert isinstance(button, QPushButton)
    assert button.text() == "4 ends, 4 picks"
    assert button.toolTip()
    opened: list[str] = []

    def run(dialog: Any) -> bool:
        opened.append(type(dialog).__name__)
        return False

    w.run_dialog = run  # type: ignore[method-assign]
    button.click()
    assert opened == [ResizeDialog.__name__]


# ---------------------------------------------------------------- shortcuts confirm like menus


def _record(w: MainWindow) -> list[tuple[str, ...]]:
    seen: list[tuple[str, ...]] = []

    def saved(title: str, text: str, path: Path, note: str = "") -> Any:
        seen.append(("note", title, text, str(path), note))

    w.show_saved = saved  # type: ignore[method-assign]
    w.show_notes = lambda title, text: seen.append(("notes", title, text))  # type: ignore[method-assign]
    w.show_error = lambda title, text: seen.append(("error", title, text))  # type: ignore[method-assign]
    return seen


def _after(w: MainWindow, seen: list[tuple[str, ...]]) -> list[tuple[str, ...]]:
    return [
        *seen,
        ("status", w.statusBar().currentMessage()),
        ("sidebar", w.sidebar.file_value.text()),
        ("title", w.windowTitle()),
    ]


def _pdf_printer(path: Path) -> QPrinter:
    printer = QPrinter()
    printer.setOutputFormat(QPrinter.OutputFormat.PdfFormat)
    printer.setOutputFileName(str(path))
    return printer


SHORTCUTS = {
    "save": (Qt.Key.Key_S, Qt.KeyboardModifier.ControlModifier),
    "save_as": (
        Qt.Key.Key_S,
        Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier,
    ),
    "print_cards": (Qt.Key.Key_P, Qt.KeyboardModifier.ControlModifier),
}


@pytest.mark.parametrize("name", sorted(SHORTCUTS))
def test_a_shortcut_confirms_exactly_like_the_menu(
    name: str, thrums_app: ThrumsApp, qtbot: QtBot, tmp_path: Path
) -> None:
    results = {}
    for how in ("menu", "key"):
        w = open_window(thrums_app, qtbot, load_fixture("point_twill").draft)
        target = tmp_path / how / "draft.thrums"
        target.parent.mkdir()
        if name == "save":
            w.ask_save_path = lambda: target  # type: ignore[method-assign]  # noqa: B023
            w.save_as()  # a first save, so Save has a file to write to
            w.actions_by_name["invert_tieup"].trigger()
        pdf = target.with_suffix(".pdf")
        w.ask_save_path = lambda: target  # type: ignore[method-assign]  # noqa: B023
        w.ask_printer = lambda: _pdf_printer(pdf)  # type: ignore[method-assign]  # noqa: B023
        seen = _record(w)
        assert w.actions_by_name[name].shortcut().toString() in {"Ctrl+S", "Ctrl+Shift+S", "Ctrl+P"}
        if how == "menu":
            w.actions_by_name[name].trigger()
        else:
            w.activateWindow()
            qtbot.waitUntil(w.isActiveWindow, timeout=2000)
            key, mods = SHORTCUTS[name]
            QTest.keyClick(QApplication.focusWidget() or w, key, mods)
        assert not w.document.dirty
        record = _after(w, seen)
        results[how] = [tuple(x.replace(how, "HOW") for x in item) for item in record]
        assert any(item[0] in {"note", "notes"} for item in seen) or name != "print_cards"
    assert results["key"] == results["menu"]
    assert results["menu"][-2][1]  # the sidebar File row says what happened


# ---------------------------------------------------------------- Help > User Guide


def test_help_opens_the_published_user_guide(thrums_app: ThrumsApp, qtbot: QtBot) -> None:
    w = open_window(thrums_app, qtbot)
    action = w.actions_by_name["user_guide"]
    help_menu = w.menuBar().actions()[-1].menu()
    assert isinstance(help_menu, QMenu)
    assert action in help_menu.actions()
    opened: list[str] = []
    errors: list[str] = []
    w.open_location = lambda url: opened.append(url.toString()) or True  # type: ignore[method-assign, func-returns-value]
    w.show_error = lambda title, text: errors.append(text)  # type: ignore[method-assign]
    action.trigger()
    assert opened == ["https://lubell.github.io/thrums/"]
    w.open_location = lambda url: False  # type: ignore[method-assign]
    assert not w.open_user_guide()
    assert errors == [
        "Thrums could not open your web browser. The guide is at https://lubell.github.io/thrums/"
    ]


# ---------------------------------------------------------------- newer minor versions


def test_a_draft_from_a_newer_minor_version_opens_with_a_note(
    thrums_app: ThrumsApp, qtbot: QtBot, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import json

    from tests.io.test_native_minor_version import _current, _from_the_future
    from thrums.io.native import NEWER_MINOR_NOTE
    from thrums.ui.main_window import MainWindow

    notes: list[tuple[str, str]] = []
    monkeypatch.setattr(
        MainWindow, "show_notes", lambda self, title, text: notes.append((title, text))
    )
    path = tmp_path / "Towel.thrums"
    path.write_text(json.dumps(_from_the_future(_current())), encoding="utf-8")
    window = thrums_app.open_path(path)
    assert window is not None
    qtbot.addWidget(window)
    assert notes == [("Opened Draft", NEWER_MINOR_NOTE)]
    # A draft of this version opens without one.
    notes.clear()
    plain = tmp_path / "Plain.thrums"
    plain.write_text(json.dumps(_current()), encoding="utf-8")
    other = thrums_app.open_path(plain)
    assert other is not None
    qtbot.addWidget(other)
    assert notes == []


# ---------------------------------------------------------------- Help > Send Feedback


def test_help_send_feedback_opens_a_filled_in_message(thrums_app: ThrumsApp, qtbot: QtBot) -> None:
    from urllib.parse import parse_qs, urlsplit

    from thrums import __version__
    from thrums.app.feedback import feedback_text, system_name

    w = open_window(thrums_app, qtbot)
    action = w.actions_by_name["send_feedback"]
    help_menu = w.menuBar().actions()[-1].menu()
    assert isinstance(help_menu, QMenu)
    assert action in help_menu.actions()
    assert action.text() == "Send &Feedback..."
    opened: list[str] = []
    errors: list[str] = []

    def record(url: QUrl) -> bool:
        opened.append(url.toString(QUrl.ComponentFormattingOption.FullyEncoded))
        return True

    w.open_location = record  # type: ignore[method-assign]
    w.show_error = lambda title, text: errors.append(text)  # type: ignore[method-assign]
    action.trigger()
    (link,) = opened
    assert link.startswith("mailto:jlubell@posteo.net?subject=Feedback%20on%20Thrums%20")
    body = parse_qs(urlsplit(link).query)["body"][0]
    assert body == feedback_text(__version__, system_name())
    assert f"Thrums {__version__}" in body
    assert "What were you trying to do?" in body
    assert w.statusBar().currentMessage() == (
        "Your feedback is ready to send in your email program. Thank you."
    )
    w.open_location = lambda url: False  # type: ignore[method-assign]
    assert not w.send_feedback()
    assert errors == [
        "Thrums could not open your email program. You can email your feedback to "
        "jlubell@posteo.net"
    ]
