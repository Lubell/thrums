"""One dialog for the range transforms: insert, delete, repeat, fill, point, reverse.

It starts from the canvas selection (or all ends) and the range can be edited here
(DECISIONS 2026-12-10). A line under the fields says what will happen; OK is off
while the range does not work for the transform.
"""

from __future__ import annotations

from enum import Enum

from PySide6.QtCore import QCoreApplication
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from thrums.core.model import Draft
from thrums.core.transforms import Axis, Span, count
from thrums.ui.widgets import WrappedLabel

MAX_TIMES = 99
MAX_INSERT = 9999


def tr(text: str) -> str:
    return QCoreApplication.translate("Transform", text)


class Kind(Enum):
    INSERT = "insert"
    DELETE = "delete"
    REPEAT = "repeat"
    FILL = "fill"
    POINT = "point"
    REVERSE = "reverse"


TITLES = {
    Kind.INSERT: "Insert Ends or Picks",
    Kind.DELETE: "Delete Ends or Picks",
    Kind.REPEAT: "Repeat",
    Kind.FILL: "Fill to Edge",
    Kind.POINT: "Point",
    Kind.REVERSE: "Reverse",
}

OK_TEXT = {
    Kind.INSERT: "Insert",
    Kind.DELETE: "Delete",
    Kind.REPEAT: "Repeat",
    Kind.FILL: "Fill",
    Kind.POINT: "Point",
    Kind.REVERSE: "Reverse",
}


def _threads(axis: Axis, n: int) -> str:
    word = axis.word if n == 1 else axis.word + "s"
    return f"{n} {word}"


class TransformDialog(QDialog):
    def __init__(
        self,
        kind: Kind,
        draft: Draft,
        selection: tuple[Axis, Span] | None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.kind = kind
        self.draft = draft
        self.setWindowTitle(tr(TITLES[kind]))
        col = QVBoxLayout(self)
        form = QFormLayout()
        self.axis = QComboBox()
        self.axis.addItem(tr("Ends"), Axis.ENDS)
        self.axis.addItem(tr("Picks"), Axis.PICKS)
        axis, span = selection or (Axis.ENDS, Span(0, max(draft.num_ends, 1)))
        self.axis.setCurrentIndex(self.axis.findData(axis))
        form.addRow(tr("Threads"), self.axis)
        self.first = QSpinBox()
        self.last = QSpinBox()
        self.before = QSpinBox()
        self.how_many = QSpinBox()
        self.times = QSpinBox()
        self.how_many.setRange(1, MAX_INSERT)
        self.times.setRange(1, MAX_TIMES)
        if kind is Kind.INSERT:
            form.addRow(tr("Before"), self.before)
            form.addRow(tr("How many"), self.how_many)
        else:
            form.addRow(tr("From"), self.first)
            form.addRow(tr("To"), self.last)
        if kind is Kind.REPEAT:
            form.addRow(tr("Copies"), self.times)
        col.addLayout(form)
        self.effect = WrappedLabel()
        self.effect.setProperty("role", "caption")
        col.addWidget(self.effect)
        self.buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Cancel)
        self.ok: QPushButton = self.buttons.addButton(
            tr(OK_TEXT[kind]), QDialogButtonBox.ButtonRole.AcceptRole
        )
        self.ok.setDefault(True)
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        col.addWidget(self.buttons)
        self._set_ranges()
        if kind is Kind.INSERT:
            self.before.setValue(span.stop + 1)  # after the selection
            self.how_many.setValue(len(span) if selection else 1)
        else:
            self.first.setValue(span.start + 1)
            self.last.setValue(span.stop)
        self.axis.currentIndexChanged.connect(self._axis_changed)
        for box in (self.first, self.last, self.before, self.how_many, self.times):
            box.valueChanged.connect(self.refresh)
        self.refresh()

    # -------------------------------------------------------------- values (0-based)

    def chosen_axis(self) -> Axis:
        axis: Axis = self.axis.currentData()
        return axis

    def span(self) -> Span:
        return Span(self.first.value() - 1, self.last.value())

    def at(self) -> int:
        return self.before.value() - 1

    # -------------------------------------------------------------- live feedback

    def _set_ranges(self) -> None:
        n = count(self.draft, self.chosen_axis())
        for box in (self.first, self.last):
            box.setRange(1, max(n, 1))
        self.before.setRange(1, n + 1)

    def _axis_changed(self) -> None:
        self._set_ranges()
        n = count(self.draft, self.chosen_axis())
        self.first.setValue(1)
        self.last.setValue(max(n, 1))
        self.before.setValue(n + 1)

    def problem(self) -> str:
        axis = self.chosen_axis()
        n = count(self.draft, axis)
        word = axis.word + "s"
        if self.kind is Kind.INSERT:
            return ""
        if n == 0:
            return tr("The draft has no {0}.").format(word)
        span = self.span()
        if span.start >= span.stop:
            return tr("The first {0} must come before the last.").format(axis.word)
        if self.kind is Kind.POINT and len(span) < 3:
            return tr("A point needs at least 3 {0} to turn on.").format(word)
        if self.kind is Kind.FILL and span.stop == n:
            return tr("Nothing to fill: the range reaches the last {0}.").format(axis.word)
        if self.kind is Kind.DELETE and len(span) == n:
            return tr("Keep at least one {0}.").format(axis.word)
        return ""

    def effect_text(self) -> str:
        axis = self.chosen_axis()
        n = count(self.draft, axis)
        span = self.span()
        what = span.describe(axis)
        if self.kind is Kind.INSERT:
            k = self.how_many.value()
            where = (
                tr("after the last {0}").format(axis.word)
                if self.at() == n
                else tr("before {0} {1}").format(axis.word, self.at() + 1)
            )
            return tr("Adds {0} {1}: {2} in all.").format(
                _threads(axis, k), where, _threads(axis, n + k)
            )
        if self.kind is Kind.DELETE:
            return tr("Removes {0}: {1} left.").format(what, _threads(axis, n - len(span)))
        if self.kind is Kind.REPEAT:
            k = self.times.value()
            return tr("Adds {0} of {1} after them: {2} in all.").format(
                tr("1 copy") if k == 1 else tr("{0} copies").format(k),
                what,
                _threads(axis, n + k * len(span)),
            )
        if self.kind is Kind.FILL:
            return tr("Repeats {0} over {1}, to the edge; the size stays {2}.").format(
                what, Span(span.stop, n).describe(axis), _threads(axis, n)
            )
        if self.kind is Kind.POINT:
            return tr(
                "Adds {0} reversed after them, turning on the last and first: {1} in all."
            ).format(what, _threads(axis, n + len(span) - 2))
        return tr("Flips {0} in place.").format(what)

    def refresh(self) -> None:
        problem = self.problem()
        self.effect.setText(problem or self.effect_text())
        self.ok.setEnabled(not problem)
