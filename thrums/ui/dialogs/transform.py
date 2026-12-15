"""One dialog for the range transforms: insert, delete, repeat, fill, point, reverse.

It starts from the canvas selection (or all ends) and the range can be edited here
(DECISIONS 2026-12-10). Fill to Edge without a selection starts from the repeat it
finds, so OK does something straight away (DECISIONS 2026-12-14). A line under the
fields says what will happen; OK is off while the range does not work for the
transform, and the line then says why.
"""

from __future__ import annotations

from enum import Enum

from PySide6.QtCore import QCoreApplication
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLabel,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from thrums.core.model import ControlMode, Draft
from thrums.core.transforms import (
    Axis,
    Span,
    count,
    fill_changes_nothing,
    fill_suggestion,
    has_content,
)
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


def _range(axis: Axis, span: Span) -> str:
    """ "ends 1 to 6", or "end 3" for one thread (1-based)."""
    if len(span) == 1:
        return f"{axis.word} {span.start + 1}"
    return f"{axis.word}s {span.start + 1} to {span.stop}"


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
        axis, span = selection or (Axis.ENDS, self._starting_span(Axis.ENDS))
        self.axis.setCurrentIndex(self.axis.findData(axis))
        form.addRow(tr("Repeat") if kind is Kind.FILL else tr("Threads"), self.axis)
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
            self.first_label = QLabel()
            self.last_label = QLabel()
            form.addRow(self.first_label, self.first)
            form.addRow(self.last_label, self.last)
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

    def _starting_span(self, axis: Axis) -> Span:
        """All the threads, or for Fill to Edge the repeat it finds."""
        if self.kind is Kind.FILL:
            found = fill_suggestion(self.draft, axis)
            if found is not None:
                return found
        return Span(0, max(count(self.draft, axis), 1))

    def _set_ranges(self) -> None:
        axis = self.chosen_axis()
        n = count(self.draft, axis)
        for box in (self.first, self.last):
            box.setRange(1, max(n, 1))
        self.before.setRange(1, n + 1)
        if self.kind is not Kind.INSERT:
            self.first_label.setText(tr("First {0}").format(axis.word))
            self.last_label.setText(tr("Last {0}").format(axis.word))

    def _axis_changed(self) -> None:
        self._set_ranges()
        axis = self.chosen_axis()
        n = count(self.draft, axis)
        span = self._starting_span(axis)
        self.first.setValue(span.start + 1)
        self.last.setValue(span.stop)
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
        if self.kind is Kind.FILL:
            return self._fill_problem(axis, span, n)
        if self.kind is Kind.DELETE and len(span) == n:
            return tr("Keep at least one {0}.").format(axis.word)
        return ""

    def _fill_problem(self, axis: Axis, span: Span, n: int) -> str:
        word = axis.word + "s"
        if span.stop == n:
            if span.start == 0:
                return tr(
                    "Nothing to fill: {0} are the whole draft. Choose the {1} of one repeat, "
                    "such as the first few."
                ).format(_range(axis, span), word)
            return tr("Nothing to fill: the repeat already reaches the last {0}.").format(axis.word)
        if not has_content(self.draft, axis)[span.start : span.stop].any():
            if axis is Axis.ENDS:
                what = tr("threading")
            elif self.draft.control_mode is ControlMode.TREADLE:
                what = tr("treadling")
            else:
                what = tr("liftplan")
            return tr("Nothing to repeat: there is no {0} in {1} yet.").format(
                what, _range(axis, span)
            )
        if fill_changes_nothing(self.draft, axis, span):
            return tr("Nothing to fill: the rest of the draft already repeats {0}.").format(
                _range(axis, span)
            )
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
            return tr(
                "Repeats {0} across the rest of the draft, so {1} become copies of them. "
                "The draft stays {2}."
            ).format(_range(axis, span), _range(axis, Span(span.stop, n)), _threads(axis, n))
        if self.kind is Kind.POINT:
            return tr(
                "Adds {0} reversed after them, turning on the last and first: {1} in all."
            ).format(what, _threads(axis, n + len(span) - 2))
        return tr("Flips {0} in place.").format(what)

    def refresh(self) -> None:
        problem = self.problem()
        self.effect.setText(problem or self.effect_text())
        self.ok.setEnabled(not problem)
