"""Stage 13 in the window: File > Export Image and its dialog."""

from __future__ import annotations

import dataclasses
from pathlib import Path

from PySide6.QtGui import QImage
from PySide6.QtWidgets import QDialog, QDialogButtonBox
from pytestqt.qtbot import QtBot

from tests.helpers import load_fixture
from tests.ui.gui import open_window
from thrums.core.loom import LoomProfile, LoomType
from thrums.core.model import ControlMode, Draft, ShedType
from thrums.io.native import save
from thrums.ui.application import ThrumsApp
from thrums.ui.dialogs.export_image import ExportImageDialog
from thrums.ui.export import ExportSettings, ImageFormat, Paper
from thrums.ui.render import DrawdownMode, RenderOptions


def test_the_dialog_starts_like_the_window(thrums_app: ThrumsApp, qtbot: QtBot) -> None:
    w = open_window(thrums_app, qtbot, load_fixture("twill_2_2").draft)
    w.canvas.set_options(dataclasses.replace(w.canvas.options, drawdown=DrawdownMode.COLOR))
    seen: list[ExportImageDialog] = []

    def run(dialog: QDialog) -> bool:
        assert isinstance(dialog, ExportImageDialog)
        seen.append(dialog)
        return False

    w.run_dialog = run  # type: ignore[method-assign]
    assert w.actions_by_name["export_image"].text() == "Export &Image..."
    w.actions_by_name["export_image"].trigger()
    (dialog,) = seen
    s = dialog.settings()
    assert s.options.drawdown is DrawdownMode.COLOR
    assert s.options.convention == w.canvas.options.convention
    assert s.options.cell == w.canvas.options.cell
    assert s.options.header
    assert not s.options.cloth_only
    assert s.format is ImageFormat.PNG
    assert s.scale == 2.0
    assert s.paper is Paper.A4  # metric units by default


def test_rows_follow_the_format(qapp: object, qtbot: QtBot) -> None:
    dialog = ExportImageDialog(load_fixture("twill_2_2").draft, RenderOptions(), metric=False)
    qtbot.addWidget(dialog)
    assert dialog.settings().paper is Paper.LETTER
    form = dialog.form
    for fmt, scale_shown, paper_shown in (
        (ImageFormat.PNG, True, False),
        (ImageFormat.SVG, False, False),
        (ImageFormat.PDF, False, True),
    ):
        dialog.format.setCurrentIndex(dialog.format.findData(fmt))
        assert form.isRowVisible(dialog.scale) == scale_shown
        assert form.isRowVisible(dialog.paper) == paper_shown
    dialog.show_what.setCurrentIndex(1)  # the cloth only
    assert dialog.settings().options.cloth_only
    assert not dialog.numbers.isEnabled()
    assert not dialog.colors.isEnabled()


def test_size_note_and_a_png_too_large(qapp: object, qtbot: QtBot) -> None:
    loom = LoomProfile("big", LoomType.CUSTOM, 8, 8, ControlMode.TREADLE, ShedType.RISING)
    dialog = ExportImageDialog(Draft.new(loom, 600, 40), RenderOptions(cell=16))
    qtbot.addWidget(dialog)
    ok = dialog.buttons.button(QDialogButtonBox.StandardButton.Ok)
    assert "pixels" in dialog.size_note.text()
    assert ok.isEnabled()
    dialog.cell.setValue(64)
    dialog.scale.setCurrentIndex(3)  # 4x
    assert "too large for a PNG" in dialog.size_note.text()
    assert not ok.isEnabled()
    dialog.format.setCurrentIndex(dialog.format.findData(ImageFormat.PDF))
    assert ok.isEnabled()
    assert "shrunk to" in dialog.size_note.text()
    dialog.format.setCurrentIndex(dialog.format.findData(ImageFormat.SVG))
    assert dialog.size_note.text().endswith("cm")


def test_export_writes_a_picture_and_keeps_the_window_on_its_file(
    thrums_app: ThrumsApp, qtbot: QtBot, tmp_path: Path
) -> None:
    w = open_window(thrums_app, qtbot, load_fixture("point_twill").draft)
    own = tmp_path / "mine.thrums"
    save(w.document.draft, own)
    w.document.mark_saved(own)

    def run(dialog: QDialog) -> bool:
        assert isinstance(dialog, ExportImageDialog)
        dialog.scale.setCurrentIndex(0)  # 1x
        return True

    asked: list[ImageFormat] = []

    def ask(fmt: ImageFormat) -> Path:
        asked.append(fmt)
        return tmp_path / "picture.png"

    w.run_dialog = run  # type: ignore[method-assign]
    w.ask_image_path = ask  # type: ignore[method-assign]
    assert w.ask_export_image()
    assert asked == [ImageFormat.PNG]
    assert not QImage(str(tmp_path / "picture.png")).isNull()
    assert w.document.path == own
    assert not w.document.dirty
    assert "Exported picture.png" in w.statusBar().currentMessage()


def test_export_failure_is_explained(thrums_app: ThrumsApp, qtbot: QtBot, tmp_path: Path) -> None:
    w = open_window(thrums_app, qtbot, load_fixture("twill_2_2").draft)
    errors: list[str] = []
    w.show_error = lambda title, text: errors.append(text)  # type: ignore[method-assign]
    w.ask_image_path = lambda fmt: tmp_path / "missing" / "x.svg"  # type: ignore[method-assign]
    assert not w.export_image(ExportSettings(ImageFormat.SVG))
    assert len(errors) == 1
    assert "could not write" in errors[0]


def test_cancel_writes_nothing(thrums_app: ThrumsApp, qtbot: QtBot, tmp_path: Path) -> None:
    w = open_window(thrums_app, qtbot, load_fixture("twill_2_2").draft)
    w.ask_image_path = lambda fmt: None  # type: ignore[method-assign]
    assert not w.export_image(ExportSettings(ImageFormat.PDF))
    assert list(tmp_path.iterdir()) == []
