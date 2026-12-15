"""Color dialogs: edit a palette color, replace a color being removed, color sequences."""

from __future__ import annotations

import re
from collections.abc import Mapping

from PySide6.QtCore import QRectF, QSize, Qt
from PySide6.QtGui import QColor, QPainter, QPaintEvent
from PySide6.QtWidgets import (
    QButtonGroup,
    QColorDialog,
    QComboBox,
    QCompleter,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QRadioButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from thrums.core.colors import SequenceError, parse_sequence, repeat_to
from thrums.core.model import Color, Draft
from thrums.core.validate import format_indices
from thrums.core.yarn import Yarn
from thrums.ui.dialogs.common import tr
from thrums.ui.panels.palette import color_name, paint_skein, skein_icon
from thrums.ui.style import BUTTON_GAP
from thrums.ui.theme import Theme
from thrums.ui.widgets import WrappedLabel

_HEX = re.compile(r"#?([0-9a-fA-F]{6})")


class ColorDialog(QDialog):
    """Name and color of one palette entry."""

    def __init__(
        self,
        color: Color,
        theme: Theme,
        parent: QWidget | None = None,
        *,
        title: str,
        yarns: Mapping[str, Yarn] | None = None,
        yarn_id: str | None = None,
    ):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.theme = theme
        self._color = color
        self.yarns = dict(yarns or {})
        col = QVBoxLayout(self)
        form = QFormLayout()
        self.name = QLineEdit(color.name or "")
        self.name.setPlaceholderText(tr("For example, Indigo"))
        self.hex = QLineEdit(f"#{color.r:02X}{color.g:02X}{color.b:02X}")
        self.hex.textEdited.connect(self._hex_edited)
        self.preview = _Skein(color, theme)
        choose = QPushButton(tr("Choose..."))
        choose.clicked.connect(self.choose)
        row = QHBoxLayout()
        row.addWidget(self.preview)
        row.addWidget(self.hex, 1)
        row.addWidget(choose)
        form.addRow(tr("Name"), self.name)
        form.addRow(tr("Color"), row)
        # Yarn link (stage 9): choosing a yarn offers its colors.
        self.yarn = QComboBox()
        self.yarn.addItem(tr("No yarn"), None)
        for y in sorted(self.yarns.values(), key=lambda y: y.name.casefold()):
            self.yarn.addItem(y.name, y.id)
        self.yarn.setCurrentIndex(max(0, self.yarn.findData(yarn_id)))
        self.yarn.currentIndexChanged.connect(self._show_yarn_colors)
        self.yarn_colors = QGridLayout()
        self.yarn_colors.setAlignment(Qt.AlignmentFlag.AlignLeft)
        self.yarn_color_buttons: list[QPushButton] = []
        if self.yarns:
            form.addRow(tr("Yarn"), self.yarn)
            form.addRow("", self.yarn_colors)
        col.addLayout(form)
        self._show_yarn_colors()
        self.buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        col.addWidget(self.buttons)

    def _show_yarn_colors(self) -> None:
        for b in self.yarn_color_buttons:
            self.yarn_colors.removeWidget(b)
            b.deleteLater()
        self.yarn_color_buttons = []
        yarn = self.yarns.get(self.yarn.currentData() or "")
        for i, c in enumerate(yarn.colors if yarn else ()):
            b = QPushButton(skein_icon(c, self.theme), c.name or _hex_text(c))
            b.setAutoDefault(False)
            b.setToolTip(tr("Use this color of the yarn"))
            b.clicked.connect(lambda _c=False, c=c: self.use_color(c))
            self.yarn_colors.addWidget(b, i // 3, i % 3)
            self.yarn_color_buttons.append(b)

    def use_color(self, c: Color) -> None:
        self._set(Color(c.r, c.g, c.b))
        self.hex.setText(_hex_text(c))
        if c.name:
            self.name.setText(c.name)

    def yarn_id(self) -> str | None:
        value: str | None = self.yarn.currentData()
        return value

    def _hex_edited(self, text: str) -> None:
        m = _HEX.fullmatch(text.strip())
        ok = m is not None
        self.buttons.button(QDialogButtonBox.StandardButton.Ok).setEnabled(ok)
        if m:
            v = int(m.group(1), 16)
            self._set(Color(v >> 16, (v >> 8) & 0xFF, v & 0xFF))

    def _set(self, c: Color) -> None:
        self._color = c
        self.preview.color = c
        self.preview.update()

    def choose(self) -> None:
        c = self._color
        picked = QColorDialog.getColor(QColor(c.r, c.g, c.b), self, tr("Choose a Color"))
        if picked.isValid():
            self._set(Color(picked.red(), picked.green(), picked.blue()))
            self.hex.setText(picked.name().upper())

    def color(self) -> Color:
        c = self._color
        return Color(c.r, c.g, c.b, self.name.text().strip() or None)


def _hex_text(c: Color) -> str:
    return f"#{c.r:02X}{c.g:02X}{c.b:02X}"


class _Skein(QWidget):
    def __init__(self, color: Color, theme: Theme) -> None:
        super().__init__()
        self.color, self.theme = color, theme
        self.setFixedSize(QSize(44, 26))

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: N802 (Qt API)
        qp = QPainter(self)
        paint_skein(qp, QRectF(self.rect()).adjusted(2, 3, -2, -3), self.color, self.theme)
        qp.end()


class ReplaceColorDialog(QDialog):
    """Removing a color some threads use: which color takes its place?"""

    def __init__(self, draft: Draft, index: int, theme: Theme, parent: QWidget | None = None):
        super().__init__(parent)
        self.setWindowTitle(tr("Remove Color"))
        col = QVBoxLayout(self)
        name = color_name(draft, index)
        ends = [int(e) for e in (draft.warp_colors == index).nonzero()[0]]
        picks = [int(p) for p in (draft.weft_colors == index).nonzero()[0]]
        uses = []
        if ends:
            uses.append(tr("ends {0}").format(format_indices(ends)))
        if picks:
            uses.append(tr("picks {0}").format(format_indices(picks)))
        text = WrappedLabel(
            tr("{0} is used by {1}. Choose the color they get instead.").format(
                name, tr(" and ").join(uses)
            )
        )
        col.addWidget(text)
        self.replacement = QComboBox()
        for i, entry in enumerate(draft.palette):
            if i != index:
                self.replacement.addItem(skein_icon(entry.color, theme), color_name(draft, i), i)
        col.addWidget(self.replacement)
        note = QLabel(tr("You can undo this afterward."))
        note.setProperty("role", "caption")
        col.addWidget(note)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Cancel)
        remove = buttons.addButton(tr("Replace and Remove"), QDialogButtonBox.ButtonRole.AcceptRole)
        remove.setDefault(True)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        col.addWidget(buttons)

    def chosen(self) -> int:
        return int(self.replacement.currentData())


class SequenceDialog(QDialog):
    """Type a color order and repeat it across the warp or weft (or part of it)."""

    def __init__(self, draft: Draft, theme: Theme, parent: QWidget | None = None):
        super().__init__(parent)
        self.setWindowTitle(tr("Color Sequence"))
        self.setMinimumWidth(460)
        self.draft = draft
        self.theme = theme
        col = QVBoxLayout(self)
        form = QFormLayout()
        which = QHBoxLayout()
        self.warp = QRadioButton(tr("Warp (ends)"))
        self.weft = QRadioButton(tr("Weft (picks)"))
        self.warp.setChecked(True)
        group = QButtonGroup(self)
        group.addButton(self.warp)
        group.addButton(self.weft)
        which.addWidget(self.warp)
        which.addWidget(self.weft)
        which.addStretch(1)
        form.addRow(tr("Apply to"), which)
        self.order = QLineEdit()
        names = [color_name(draft, i) for i in range(len(draft.palette))]
        example = ", ".join(f"{n} {name}" for n, name in zip((4, 2), names, strict=False))
        self.order.setPlaceholderText(tr("For example: {0}").format(example))
        form.addRow(tr("Order"), self.order)
        # The palette's colors, by name: click one to add it to the order.
        self.color_buttons: list[QPushButton] = []
        chips = QGridLayout()
        chips.setHorizontalSpacing(BUTTON_GAP)
        chips.setVerticalSpacing(4)
        for i, entry in enumerate(draft.palette):
            name = color_name(draft, i)
            button = QPushButton(skein_icon(entry.color, theme), f"{i + 1}  {name}")
            button.setToolTip(tr("Add {0} to the order").format(name))
            button.setAutoDefault(False)
            button.clicked.connect(lambda _c=False, name=name: self.add_color(name))
            chips.addWidget(button, i // 3, i % 3)
            self.color_buttons.append(button)
        form.addRow(tr("Colors"), chips)
        completer = QCompleter(names, self.order)
        completer.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        completer.setFilterMode(Qt.MatchFlag.MatchContains)
        self.order.setCompleter(completer)
        span = QHBoxLayout()
        self.first = QSpinBox()
        self.last = QSpinBox()
        span.addWidget(self.first)
        span.addWidget(QLabel(tr("to")))
        span.addWidget(self.last)
        span.addStretch(1)
        self.span_label = QLabel()
        form.addRow(self.span_label, span)
        col.addLayout(form)
        help_text = WrappedLabel(
            tr(
                "Each part is a count and a color name or palette number, for example "
                "4 Indigo, 2 3. Click a color above to add it. The order repeats."
            )
        )
        help_text.setProperty("role", "caption")
        col.addWidget(help_text)
        self.preview = _Strip(theme)
        col.addWidget(self.preview)
        self.problem = WrappedLabel()
        self.problem.setProperty("role", "error")
        col.addWidget(self.problem)
        self.buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        self.buttons.button(QDialogButtonBox.StandardButton.Ok).setText(tr("Apply"))
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        col.addWidget(self.buttons)
        self.warp.toggled.connect(self._on_axis)
        self.order.textChanged.connect(self._update)
        self.first.valueChanged.connect(self._update)
        self.last.valueChanged.connect(self._update)
        self._on_axis()

    def add_color(self, name: str, count: int = 1) -> None:
        """Append ``count name`` to the order, after a comma if needed."""
        text = self.order.text().rstrip()
        if text and not text.endswith((",", ";")):
            text += ","
        self.order.setText(f"{text} {count} {name}".strip())
        self.order.setFocus()

    def _count(self) -> int:
        return self.draft.num_ends if self.warp.isChecked() else self.draft.num_picks

    def _on_axis(self) -> None:
        n = max(1, self._count())
        self.span_label.setText(tr("Ends") if self.warp.isChecked() else tr("Picks"))
        for box in (self.first, self.last):
            box.blockSignals(True)
            box.setRange(1, n)
            box.blockSignals(False)
        self.first.setValue(1)
        self.last.setValue(n)
        self._update()

    def result_colors(self) -> tuple[bool, list[int], list[int]]:
        """(warp?, thread indices, palette index per thread). Raises SequenceError."""
        names = [color_name(self.draft, i) for i in range(len(self.draft.palette))]
        seq = parse_sequence(self.order.text(), names)
        first, last = self.first.value() - 1, self.last.value() - 1
        if last < first:
            raise SequenceError(tr("The last thread comes before the first."))
        indices = list(range(first, last + 1))
        return self.warp.isChecked(), indices, repeat_to(seq, len(indices))

    def _update(self) -> None:
        ok = self.buttons.button(QDialogButtonBox.StandardButton.Ok)
        try:
            _, _, colors = self.result_colors()
        except SequenceError as exc:
            self.problem.setText(str(exc) if self.order.text().strip() else "")
            self.preview.set_colors([])
            ok.setEnabled(False)
            return
        self.problem.setText("")
        self.preview.set_colors([self.draft.palette[i].color for i in colors])
        ok.setEnabled(True)


class _Strip(QWidget):
    """Preview: the first threads of the sequence as thin vertical stripes."""

    def __init__(self, theme: Theme) -> None:
        super().__init__()
        self.theme = theme
        self.colors: list[Color] = []
        self.setFixedHeight(22)

    def set_colors(self, colors: list[Color]) -> None:
        self.colors = colors
        self.update()

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: N802 (Qt API)
        if not self.colors:
            return
        qp = QPainter(self)
        w = 6.0
        n = min(len(self.colors), int(self.width() // w))
        for i in range(n):
            c = self.colors[i]
            qp.fillRect(QRectF(i * w, 2, w - 1, self.height() - 4), QColor(c.r, c.g, c.b))
        qp.end()
