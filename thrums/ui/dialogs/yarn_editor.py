"""The yarn editor: count with live grist, WPI, colors, setts, source, notes (SPEC 7.5)."""

from __future__ import annotations

import dataclasses
from pathlib import Path

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFormLayout,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from thrums.app import my_yarns
from thrums.core.model import Color
from thrums.core.units import CM_PER_INCH
from thrums.core.yarn import (
    FIBER_LABELS,
    SYSTEM_LABELS,
    AmbiguousCountError,
    CountParseError,
    CountSystem,
    Fiber,
    Yarn,
    YarnCount,
    my_yarn_id,
    parse_count,
)
from thrums.ui.dialogs.common import sentence as _sentence
from thrums.ui.dialogs.common import tr
from thrums.ui.panels.cloth import DensityBox
from thrums.ui.panels.palette import skein_icon
from thrums.ui.theme import Theme
from thrums.ui.widgets import WrappedLabel

COUNT_EXAMPLES = {
    None: "for example Nm 16/2, or choose a system",
    CountSystem.COTTON: "for example 8/2",
    CountSystem.LINEN: "for example 16/2",
    CountSystem.WORSTED: "for example 2/18 (ply/count)",
    CountSystem.METRIC: "for example 20/2",
    CountSystem.TEX: "for example 30x2",
    CountSystem.DENIER: "for example 20x2",
    CountSystem.DIRECT: "for example 420 m/100g or 3360 yd/lb",
}

WPI_HELP = (
    "To measure WPI, wind the yarn around a ruler for one inch (2.54 cm), strands "
    "side by side without gaps, overlaps or stretching, and count the wraps. "
    "Measure in a few places and take the average."
)


def grist_text(count: YarnCount) -> str:
    return f"{count.meters_per_kg():,.0f} m/kg, {count.yards_per_lb():,.0f} yd/lb"


class YarnEditor(QDialog):
    """Edit a yarn. ``yarn()`` is the result (raises ValueError if incomplete).
    ``saved`` fires after "Save to My Yarns" writes a file."""

    saved = Signal(Path)

    def __init__(
        self,
        yarn: Yarn | None,
        theme: Theme,
        parent: QWidget | None = None,
        *,
        imperial: bool = False,
        yarns_dir: Path | None = None,
        title: str | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle(title or (tr("Edit Yarn") if yarn else tr("New Yarn")))
        self.setMinimumWidth(500)
        self.theme = theme
        self.original = yarn
        self.yarns_dir = yarns_dir
        self.imperial = imperial
        self.colors: list[Color] = list(yarn.colors) if yarn else []
        col = QVBoxLayout(self)
        form = QFormLayout()
        form.setVerticalSpacing(8)
        col.addLayout(form)

        self.name = QLineEdit(yarn.name if yarn else "")
        self.name.setPlaceholderText(tr("For example, 8/2 cotton, natural"))
        self.brand = QLineEdit(yarn.brand or "" if yarn else "")
        self.fiber = QComboBox()
        for f in Fiber:
            self.fiber.addItem(tr(FIBER_LABELS[f]), f)
        self.fiber_detail = QLineEdit(yarn.fiber_detail or "" if yarn else "")
        self.fiber_detail.setPlaceholderText(tr("For example, 70% wool, 30% silk"))
        form.addRow(tr("Name"), self.name)
        form.addRow(tr("Brand"), self.brand)
        form.addRow(tr("Fiber"), self.fiber)
        form.addRow(tr("Fiber detail"), self.fiber_detail)

        self.system = QComboBox()
        self.system.addItem(tr("Count system..."), None)
        for s in CountSystem:
            self.system.addItem(_sentence(tr(SYSTEM_LABELS[s])), s)
        self.count = QLineEdit()
        count_row = QHBoxLayout()
        count_row.addWidget(self.system)
        count_row.addWidget(self.count, 1)
        form.addRow(tr("Count"), count_row)
        self.grist = QLabel()
        self.grist.setProperty("role", "caption")
        form.addRow(tr("Grist"), self.grist)

        self.wpi = QDoubleSpinBox()
        self.wpi.setRange(0, 200)
        self.wpi.setDecimals(1)
        self.wpi.setSpecialValueText(tr("Not measured"))
        self.wpi_metric = QLabel()
        self.wpi_metric.setProperty("role", "caption")
        wpi_row = QHBoxLayout()
        wpi_row.addWidget(self.wpi)
        wpi_row.addWidget(self.wpi_metric, 1)
        form.addRow(tr("Wraps per inch"), wpi_row)
        help_label = WrappedLabel(tr(WPI_HELP))
        help_label.setProperty("role", "caption")
        form.addRow("", help_label)

        self.has_sett = QCheckBox(tr("Suggested sett, from a source"))
        self.sett_boxes = [DensityBox() for _ in range(3)]
        sett_row = QGridLayout()
        for i, (box, label) in enumerate(
            zip(self.sett_boxes, (tr("Open"), tr("Balanced"), tr("Dense")), strict=True)
        ):
            caption = QLabel(label)
            caption.setProperty("role", "caption")
            sett_row.addWidget(caption, 0, i)
            sett_row.addWidget(box, 1, i)
        form.addRow(self.has_sett)
        form.addRow(sett_row)

        self.mercerized = QComboBox()
        self.mercerized.addItem(tr("Not specified"), None)
        self.mercerized.addItem(tr("Yes"), True)
        self.mercerized.addItem(tr("No"), False)
        form.addRow(tr("Mercerized"), self.mercerized)

        self.color_grid = QGridLayout()
        self.color_grid.setHorizontalSpacing(4)
        self.color_grid.setAlignment(Qt.AlignmentFlag.AlignLeft)
        self.add_color_button = QPushButton(tr("Add Color..."))
        self.add_color_button.clicked.connect(self.ask_add_color)
        colors_col = QVBoxLayout()
        colors_col.addLayout(self.color_grid)
        colors_col.addWidget(self.add_color_button, 0, Qt.AlignmentFlag.AlignLeft)
        form.addRow(tr("Colors"), colors_col)

        self.source = QLineEdit(yarn.source or "" if yarn else "")
        self.source.setPlaceholderText(tr("Measured by me, a label, or a supplier chart URL"))
        form.addRow(tr("Source"), self.source)
        self.notes = QPlainTextEdit(yarn.notes if yarn else "")
        self.notes.setFixedHeight(64)
        form.addRow(tr("Notes"), self.notes)

        self.problem = WrappedLabel()
        self.problem.setProperty("role", "error")
        col.addWidget(self.problem)

        self.buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        self.ok = self.buttons.button(QDialogButtonBox.StandardButton.Ok)
        self.save_button = QPushButton(tr("Save to My Yarns"))
        self.buttons.addButton(self.save_button, QDialogButtonBox.ButtonRole.ActionRole)
        self.save_button.clicked.connect(self.save_to_my_yarns)
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        col.addWidget(self.buttons)

        self._load(yarn)
        for w in (self.name, self.brand, self.fiber_detail, self.count, self.source):
            w.textChanged.connect(self._on_changed)
        for c in (self.fiber, self.system, self.mercerized):
            c.currentIndexChanged.connect(self._on_changed)
        self.wpi.valueChanged.connect(self._on_changed)
        self.has_sett.toggled.connect(self._on_changed)
        for box in self.sett_boxes:
            box.valueChanged.connect(self._on_changed)
        self._on_changed()

    # ------------------------------------------------------------ state

    def _load(self, yarn: Yarn | None) -> None:
        if yarn is None:
            self.fiber.setCurrentIndex(self.fiber.findData(Fiber.COTTON))
            for box in self.sett_boxes:
                box.set_per_cm(None, self.imperial)
            self._refresh_colors()
            return
        self.fiber.setCurrentIndex(self.fiber.findData(yarn.fiber))
        if yarn.count:
            self.system.setCurrentIndex(self.system.findData(yarn.count.system))
            label = yarn.count.label()
            # The editor shows the count without the system word ("8/2", "420 m/100 g").
            for word in ("cotton", "linen", "worsted", "Nm", "tex", "denier"):
                label = label.replace(word, "")
            self.count.setText(label.strip())
        self.wpi.setValue(yarn.wpi or 0)
        sett = yarn.suggested_sett_epcm
        self.has_sett.setChecked(sett is not None)
        for box, value in zip(self.sett_boxes, sett or (None, None, None), strict=True):
            box.set_per_cm(value, self.imperial)
        self.mercerized.setCurrentIndex(self.mercerized.findData(yarn.mercerized))
        self._refresh_colors()

    def _count(self) -> YarnCount | None:
        text = self.count.text().strip()
        system = self.system.currentData()
        if not text:
            return None
        return parse_count(text, system)

    def yarn(self) -> Yarn:
        """The yarn as edited. Raises ValueError (with a message for the user) if it
        is not complete or not consistent."""
        name = self.name.text().strip()
        if not name:
            raise ValueError(tr("Give the yarn a name."))
        try:
            count = self._count()
        except AmbiguousCountError:
            raise ValueError(tr("Choose the count system for this count.")) from None
        except CountParseError as exc:
            raise ValueError(str(exc)) from None
        sett = None
        if self.has_sett.isChecked():
            values = [box.per_cm() for box in self.sett_boxes]
            if any(v is None for v in values):
                raise ValueError(tr("Give all three setts, or untick the suggested sett."))
            o, b, d = (float(v or 0) for v in values)
            sett = (o, b, d)
        yarn_id = self.original.id if self.original else my_yarn_id(name)
        yarn = Yarn(
            id=yarn_id,
            name=name,
            fiber=self.fiber.currentData(),
            brand=self.brand.text().strip() or None,
            fiber_detail=self.fiber_detail.text().strip() or None,
            count=count,
            wpi=self.wpi.value() or None,
            colors=tuple(self.colors),
            suggested_sett_epcm=sett,
            mercerized=self.mercerized.currentData(),
            notes=self.notes.toPlainText().strip(),
            source=self.source.text().strip() or None,
            contributed_by=self.original.contributed_by if self.original else None,
        )
        problems = yarn.problems()
        before = self.original
        added = (
            before is not None
            and before.wpi is None
            and before.suggested_sett_epcm is None
            and (yarn.wpi is not None or yarn.suggested_sett_epcm is not None)
        )
        if added and before is not None and yarn.source == before.source:
            # The old source cannot vouch for figures it did not give (for example a
            # built-in yarn whose source only covers the computed grist).
            problems = [f"{yarn.id}: WPI and suggested setts need a source"]
        if problems:
            if "need a source" in problems[0]:
                raise ValueError(
                    tr(
                        "Say where the WPI or sett comes from in Source "
                        "(for example, measured by me)."
                    )
                )
            raise ValueError(problems[0].split(": ", 1)[-1].capitalize() + ".")
        return yarn

    def _on_changed(self) -> None:
        system = self.system.currentData()
        self.count.setPlaceholderText(tr(COUNT_EXAMPLES[system]))
        try:
            count = self._count()
            if count is None:
                self.grist.setText(tr("Give a count to see the grist."))
            else:
                read = "" if system else tr(" (read as {0})").format(count.label())
                self.grist.setText(grist_text(count) + read)
        except AmbiguousCountError:
            self.grist.setText(tr("Choose the count system."))
        except CountParseError as exc:
            self.grist.setText(str(exc))
        wpi = self.wpi.value()
        self.wpi_metric.setText(
            tr("about {0:.1f} wraps per cm").format(wpi / CM_PER_INCH) if wpi else ""
        )
        for box in self.sett_boxes:
            box.setEnabled(self.has_sett.isChecked())
        try:
            self.yarn()
        except ValueError as exc:
            self.problem.setText(str(exc))
            self.problem.show()
            self.ok.setEnabled(False)
            self.save_button.setEnabled(False)
            return
        self.problem.hide()
        self.ok.setEnabled(True)
        self.save_button.setEnabled(True)

    # ------------------------------------------------------------ colors

    def _refresh_colors(self) -> None:
        while self.color_grid.count():
            item = self.color_grid.takeAt(0)
            widget = item.widget() if item else None
            if widget is not None:
                widget.deleteLater()
        for i, c in enumerate(self.colors):
            chip = QToolButton()
            chip.setIcon(skein_icon(c, self.theme))
            chip.setIconSize(QSize(28, 18))
            chip.setText(c.name or f"#{c.r:02X}{c.g:02X}{c.b:02X}")
            chip.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
            chip.setToolTip(tr("Remove this color"))
            chip.clicked.connect(lambda _c=False, i=i: self.remove_color(i))
            self.color_grid.addWidget(chip, i // 2, i % 2)

    def add_color(self, color: Color) -> None:
        self.colors.append(color)
        self._refresh_colors()

    def remove_color(self, index: int) -> None:
        del self.colors[index]
        self._refresh_colors()

    def ask_add_color(self) -> None:
        from thrums.ui.dialogs.colors import ColorDialog

        dialog = ColorDialog(Color(181, 101, 58), self.theme, self, title=tr("Add Yarn Color"))
        if self.run_editor(dialog):
            self.add_color(dialog.color())

    def run_editor(self, dialog: QDialog) -> bool:
        """Replaceable in tests."""
        return dialog.exec() == QDialog.DialogCode.Accepted

    # ------------------------------------------------------------ My Yarns

    def save_to_my_yarns(self) -> Path | None:
        try:
            yarn = self.yarn()
        except ValueError as exc:
            self.problem.setText(str(exc))
            self.problem.show()
            return None
        path = my_yarns.path_for(yarn, self.yarns_dir)
        if path.exists() and not self.ask_replace(yarn.name):
            return None
        saved, path = my_yarns.save(yarn, self.yarns_dir)
        self.original = dataclasses.replace(saved)
        self.saved.emit(path)
        self.save_button.setText(tr("Saved to My Yarns"))
        return path

    def ask_replace(self, name: str) -> bool:
        """Replaceable in tests."""
        answer = QMessageBox.question(
            self,
            tr("Replace Yarn?"),
            tr("My Yarns already has {0}. Replace it?").format(name),
        )
        return answer == QMessageBox.StandardButton.Yes
