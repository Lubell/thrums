"""Export Image dialog: PNG, SVG or PDF, set up from the window's current view."""

from __future__ import annotations

import dataclasses

from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from thrums.core.model import Draft
from thrums.ui.dialogs.common import tr
from thrums.ui.export import (
    CSS_DPI,
    MAX_PNG_PIXELS,
    MAX_PNG_SIDE,
    ExportSettings,
    ImageFormat,
    Paper,
    pdf_page_points,
    png_size,
)
from thrums.ui.render import DrawdownMode, RenderOptions, image_size
from thrums.ui.widgets import WrappedLabel

MIN_CELL, MAX_CELL = 4, 64
SCALES = (1, 2, 3, 4)
CM_PER_INCH = 2.54


class ExportImageDialog(QDialog):
    def __init__(
        self,
        draft: Draft,
        options: RenderOptions,
        *,
        metric: bool = True,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle(tr("Export Image"))
        self.setMinimumWidth(360)
        self.draft = draft
        self.base = options
        self.use_metric = metric
        col = QVBoxLayout(self)
        self.form = form = QFormLayout()

        self.format = QComboBox()
        for fmt, text in (
            (ImageFormat.PNG, tr("PNG image")),
            (ImageFormat.SVG, tr("SVG drawing")),
            (ImageFormat.PDF, tr("PDF document")),
        ):
            self.format.addItem(text, fmt)
        form.addRow(tr("Format"), self.format)

        self.show_what = QComboBox()
        self.show_what.addItem(tr("The whole draft"), False)
        self.show_what.addItem(tr("The cloth only"), True)
        form.addRow(tr("Show"), self.show_what)

        self.drawdown = QComboBox()
        for mode, text in (
            (DrawdownMode.INK, tr("Black and white")),
            (DrawdownMode.COLOR, tr("Color")),
            (DrawdownMode.THREAD, tr("Threads")),
            (DrawdownMode.FABRIC, tr("Fabric")),
        ):
            self.drawdown.addItem(text, mode)
        self.drawdown.setCurrentIndex(self.drawdown.findData(options.drawdown))
        form.addRow(tr("Drawdown"), self.drawdown)

        self.header = QCheckBox(tr("Title and loom"))
        self.header.setChecked(True)
        self.numbers = QCheckBox(tr("Numbers"))
        self.numbers.setChecked(options.numbers)
        self.colors = QCheckBox(tr("Thread colors"))
        self.colors.setChecked(options.colors)
        for box in (self.header, self.numbers, self.colors):
            form.addRow("", box)

        self.cell = QSpinBox()
        self.cell.setRange(MIN_CELL, MAX_CELL)
        self.cell.setSuffix(tr(" px"))
        self.cell.setValue(min(MAX_CELL, max(MIN_CELL, round(options.cell))))
        form.addRow(tr("Cell size"), self.cell)

        self.scale = QComboBox()
        for n in SCALES:
            self.scale.addItem(tr("{0}x").format(n), float(n))
        self.scale.setCurrentIndex(1)  # 2x: sharp on high-resolution screens and in print
        form.addRow(tr("Scale"), self.scale)

        self.paper = QComboBox()
        self.paper.addItem(tr("Letter"), Paper.LETTER)
        self.paper.addItem(tr("A4"), Paper.A4)
        self.paper.addItem(tr("Size of the picture"), Paper.FIT)
        if metric:
            self.paper.setCurrentIndex(1)
        form.addRow(tr("Paper"), self.paper)
        col.addLayout(form)

        self.size_note = WrappedLabel("")
        self.size_note.setProperty("role", "caption")
        col.addWidget(self.size_note)

        self.buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        ok = self.buttons.button(QDialogButtonBox.StandardButton.Ok)
        ok.setText(tr("Export..."))
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        col.addWidget(self.buttons)

        for combo in (self.format, self.show_what, self.drawdown, self.scale, self.paper):
            combo.currentIndexChanged.connect(self._update)
        for box in (self.header, self.numbers, self.colors):
            box.toggled.connect(self._update)
        self.cell.valueChanged.connect(self._update)
        self._update()

    def settings(self) -> ExportSettings:
        """The export as chosen."""
        cloth_only = bool(self.show_what.currentData())
        options = dataclasses.replace(
            self.base,
            cell=float(self.cell.value()),
            drawdown=self.drawdown.currentData(),
            header=self.header.isChecked(),
            numbers=self.numbers.isChecked(),
            colors=self.colors.isChecked(),
            cloth_only=cloth_only,
        )
        return ExportSettings(
            format=self.format.currentData(),
            options=options,
            scale=float(self.scale.currentData()),
            paper=self.paper.currentData(),
        )

    def _update(self) -> None:
        s = self.settings()
        fmt = s.format
        self.form.setRowVisible(self.scale, fmt is ImageFormat.PNG)
        self.form.setRowVisible(self.paper, fmt is ImageFormat.PDF)
        whole = not s.options.cloth_only
        self.numbers.setEnabled(whole)
        self.colors.setEnabled(whole)
        note, ok = self._size_text(s)
        self.size_note.setText(note)
        self.buttons.button(QDialogButtonBox.StandardButton.Ok).setEnabled(ok)

    def _size_text(self, s: ExportSettings) -> tuple[str, bool]:
        """What the export will measure, and whether it can be made."""
        if s.format is ImageFormat.PNG:
            w, h = png_size(self.draft, s)
            if max(w, h) > MAX_PNG_SIDE or w * h > MAX_PNG_PIXELS:
                return (
                    tr(
                        "{0} x {1} pixels is too large for a PNG file. Choose a smaller cell "
                        "size or scale, or export SVG or PDF."
                    ).format(w, h),
                    False,
                )
            return tr("{0} x {1} pixels").format(w, h), True
        if s.format is ImageFormat.SVG:
            w, h = image_size(self.draft, s.options)
            return tr("{0} x {1}").format(
                self._length(w / CSS_DPI), self._length(h / CSS_DPI)
            ), True
        page_w, page_h, scale = pdf_page_points(self.draft, s)
        if s.paper is Paper.FIT:
            text = tr("One page, {0} x {1}").format(
                self._length(page_w / 72), self._length(page_h / 72)
            )
        else:
            text = tr("One {0} page").format(self.paper.currentText())
        if scale < 1:
            text += tr(", shrunk to {0}% to fit").format(max(1, int(scale * 100)))
        return text, True

    def _length(self, inches: float) -> str:
        if self.use_metric:
            return tr("{0} cm").format(f"{inches * CM_PER_INCH:.1f}")
        return tr("{0} in").format(f"{inches:.1f}")
