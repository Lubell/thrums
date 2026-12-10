"""The Quantities panel (stage 15): the plan, warp and weft amounts, and measured results.

Edits go out as a whole new ``QuantityPlan``; the window runs the command.
Lengths are typed in cm or inches, put-ups in grams or meters (ounces or yards
with imperial units); the plan stores metric.
"""

from __future__ import annotations

import dataclasses
from collections.abc import Callable
from typing import Any

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from thrums.core.model import Draft, PutUp, PutUpUnit
from thrums.core.quantities import (
    GRAMS_PER_OUNCE,
    compute_quantities,
    line_text,
    meters_text,
)
from thrums.core.units import CM_PER_INCH, M_PER_YARD
from thrums.ui.panels.cloth import DensityBox, length_text
from thrums.ui.widgets import WrappedLabel

MAX_LENGTH_CM = 100_000.0


class AmountBox(DensityBox):
    """A length or amount in the display unit. With ``optional``, 0 shows "Not set"."""

    def __init__(self, optional: bool, maximum: float = MAX_LENGTH_CM) -> None:
        super().__init__()
        self.setRange(0.0, maximum)
        self.setSingleStep(1.0)
        self.optional = optional
        if not optional:
            self.setSpecialValueText("")
        self.factor = 1.0  # display units per stored unit

    def set_amount(self, value: float | None, factor: float, suffix: str) -> None:
        self.factor = factor
        self.setSuffix(suffix)
        self.blockSignals(True)
        self.setValue(0.0 if value is None else value * factor)
        self.blockSignals(False)

    def amount(self) -> float | None:
        v = self.value()
        if self.optional and v <= 0:
            return None
        return v / self.factor


class QuantitiesPanel(QWidget):
    plan_changed = Signal(object)  # QuantityPlan

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._draft: Draft | None = None
        self._imperial = False
        self._combined: float | None = None
        self._put_up_rows: dict[str, tuple[AmountBox, QComboBox]] = {}
        col = QVBoxLayout(self)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(8)

        form = QFormLayout()
        form.setContentsMargins(0, 0, 0, 0)
        form.setHorizontalSpacing(12)
        form.setVerticalSpacing(8)
        self.length = AmountBox(optional=True)
        self.pieces = QSpinBox()
        self.pieces.setRange(1, 999)
        self.pieces.setKeyboardTracking(False)
        self.extra = AmountBox(optional=False)
        self.waste = AmountBox(optional=False)
        self.warp_pct = AmountBox(optional=False, maximum=99.0)
        self.weft_pct = AmountBox(optional=False, maximum=999.0)
        form.addRow(_caption(self.tr("Finished")), self.length)
        form.addRow(_caption(self.tr("Pieces")), self.pieces)
        form.addRow(_caption(self.tr("Fringe, hems")), self.extra)
        form.addRow(_caption(self.tr("Loom waste")), self.waste)
        form.addRow(_caption(self.tr("Warp take-up")), self.warp_pct)
        form.addRow(_caption(self.tr("Weft take-up")), self.weft_pct)
        col.addLayout(form)
        self.warp_pct.setToolTip(self.tr("Warp take-up and shrinkage, of the length on the loom"))
        note = WrappedLabel(
            self.tr(
                "Take-up, shrinkage and loom waste start from Handwoven magazine's rules of "
                "thumb; adjust them from your own samples."
            )
        )
        note.setProperty("role", "caption")
        col.addWidget(note)

        self.results = WrappedLabel()
        self.results.setTextFormat(Qt.TextFormat.PlainText)
        col.addWidget(self.results)

        self.put_up_title = _caption(self.tr("A cone or skein holds"))
        col.addWidget(self.put_up_title)
        self.put_up_form = QFormLayout()
        self.put_up_form.setContentsMargins(0, 0, 0, 0)
        self.put_up_form.setHorizontalSpacing(12)
        col.addLayout(self.put_up_form)

        col.addWidget(_caption(self.tr("Measured on one finished piece")))
        measured = QFormLayout()
        measured.setContentsMargins(0, 0, 0, 0)
        measured.setHorizontalSpacing(12)
        self.on_loom = AmountBox(optional=True)
        self.off_loom = AmountBox(optional=True)
        self.finished = AmountBox(optional=True)
        measured.addRow(_caption(self.tr("On the loom")), self.on_loom)
        measured.addRow(_caption(self.tr("Off the loom")), self.off_loom)
        measured.addRow(_caption(self.tr("Finished")), self.finished)
        col.addLayout(measured)
        self.comparison = WrappedLabel()
        self.comparison.setTextFormat(Qt.TextFormat.PlainText)
        self.comparison.setProperty("role", "caption")
        col.addWidget(self.comparison)
        self.use_measured = QPushButton(self.tr("Use for Next Piece"))
        self.use_measured.setToolTip(
            self.tr("Plan the warp take-up and shrinkage from the measured piece")
        )
        self.use_measured.clicked.connect(self._use_measured)
        col.addWidget(self.use_measured, 0, Qt.AlignmentFlag.AlignLeft)

        fields: list[tuple[Any, str, Callable[[], Any]]] = [
            (self.length, "finished_length_cm", self.length.amount),
            (self.extra, "extra_per_piece_cm", lambda: self.extra.amount() or 0.0),
            (self.waste, "loom_waste_cm", lambda: self.waste.amount() or 0.0),
            (self.on_loom, "measured_on_loom_cm", self.on_loom.amount),
            (self.off_loom, "measured_off_loom_cm", self.off_loom.amount),
            (self.finished, "measured_finished_cm", self.finished.amount),
            (self.pieces, "pieces", self.pieces.value),
            (self.warp_pct, "warp_allowance_pct", lambda: self.warp_pct.amount() or 0.0),
            (self.weft_pct, "weft_takeup_pct", lambda: self.weft_pct.amount() or 0.0),
        ]
        for box, name, read in fields:
            box.valueChanged.connect(lambda _v, name=name, read=read: self._edit(name, read()))

    # ------------------------------------------------------------ edits

    def _edit(self, name: str, value: Any) -> None:
        if self._draft is None:
            return
        plan = self._draft.plan
        if getattr(plan, name) == value:
            return
        self.plan_changed.emit(dataclasses.replace(plan, **{name: value}))

    def _put_up_edited(self, yarn_id: str) -> None:
        if self._draft is None:
            return
        box, unit_box = self._put_up_rows[yarn_id]
        unit: PutUpUnit = unit_box.currentData()
        amount = box.value()
        put_ups = dict(self._draft.plan.put_ups)
        if amount <= 0:
            put_ups.pop(yarn_id, None)
        else:
            put_ups[yarn_id] = PutUp(amount / _put_up_factor(unit, self._imperial), unit)
        if put_ups != self._draft.plan.put_ups:
            self.plan_changed.emit(dataclasses.replace(self._draft.plan, put_ups=put_ups))

    def _unit_changed(self, yarn_id: str) -> None:
        box, unit_box = self._put_up_rows[yarn_id]
        unit: PutUpUnit = unit_box.currentData()
        box.setSuffix(" " + _put_up_suffix(unit, self._imperial))
        self._put_up_edited(yarn_id)

    def _use_measured(self) -> None:
        if self._draft is not None and self._combined is not None:
            self._edit("warp_allowance_pct", round(self._combined, 1))

    # ------------------------------------------------------------ display

    def set_draft(self, draft: Draft, imperial: bool) -> None:
        self._draft = draft
        self._imperial = imperial
        plan = draft.plan
        factor, suffix = (1 / CM_PER_INCH, self.tr(" in")) if imperial else (1.0, self.tr(" cm"))
        for box, value in (
            (self.length, plan.finished_length_cm),
            (self.extra, plan.extra_per_piece_cm),
            (self.waste, plan.loom_waste_cm),
            (self.on_loom, plan.measured_on_loom_cm),
            (self.off_loom, plan.measured_off_loom_cm),
            (self.finished, plan.measured_finished_cm),
        ):
            if not box.hasFocus():
                box.set_amount(value, factor, suffix)
        if not self.pieces.hasFocus():
            self.pieces.blockSignals(True)
            self.pieces.setValue(plan.pieces)
            self.pieces.blockSignals(False)
        for pct, number in (
            (self.warp_pct, plan.warp_allowance_pct),
            (self.weft_pct, plan.weft_takeup_pct),
        ):
            if not pct.hasFocus():
                pct.set_amount(number, 1.0, "%")

        q = compute_quantities(draft)
        lines = list(q.missing)
        if q.warp_length_cm is not None:
            lines.append(
                self.tr("Warp: {0} ends, {1} long").format(
                    draft.num_ends, meters_text(q.warp_length_cm / 100, imperial, 2)
                )
            )
        if q.on_loom_per_piece_cm is not None:
            lines.append(
                self.tr("Weave {0} per piece on the loom").format(
                    length_text(q.on_loom_per_piece_cm, imperial)
                )
            )
        if q.warp_length_cm is not None:
            for line in q.lines:
                lines += ["", *line_text(line, imperial)]
        self.results.setText("\n".join(lines))

        yarn_ids = [line.key for line in q.lines if line.yarn is not None]
        self._rebuild_put_ups(draft, yarn_ids)

        cmp = q.comparison
        parts = []
        if cmp.takeup_pct is not None:
            parts.append(self.tr("Take-up {0}%").format(f"{cmp.takeup_pct:.1f}"))
        if cmp.shrinkage_pct is not None:
            parts.append(self.tr("shrinkage {0}%").format(f"{cmp.shrinkage_pct:.1f}"))
        if cmp.combined_pct is not None:
            parts.append(
                self.tr("together {0}% (planned {1}%)").format(
                    f"{cmp.combined_pct:.1f}", f"{plan.warp_allowance_pct:g}"
                )
            )
        text = ", ".join(parts)
        self.comparison.setText(text[:1].upper() + text[1:] + "." if text else "")
        self.comparison.setVisible(bool(text))
        combined = cmp.combined_pct
        self._combined = combined if combined is not None and 0 <= combined < 99 else None
        self.use_measured.setEnabled(
            self._combined is not None and round(self._combined, 1) != plan.warp_allowance_pct
        )

    def _rebuild_put_ups(self, draft: Draft, yarn_ids: list[str]) -> None:
        if list(self._put_up_rows) != yarn_ids:
            while self.put_up_form.rowCount():
                self.put_up_form.removeRow(0)
            self._put_up_rows = {}
            for yarn_id in yarn_ids:
                box = AmountBox(optional=True, maximum=1_000_000.0)
                unit_box = QComboBox()
                row = QHBoxLayout()
                row.setSpacing(6)
                row.addWidget(box, 1)
                row.addWidget(unit_box)
                holder = QWidget()
                holder.setLayout(row)
                row.setContentsMargins(0, 0, 0, 0)
                label = WrappedLabel(draft.yarns[yarn_id].name)
                label.setProperty("role", "caption")
                self.put_up_form.addRow(label)
                self.put_up_form.addRow(holder)
                box.valueChanged.connect(lambda _v, y=yarn_id: self._put_up_edited(y))
                unit_box.activated.connect(lambda _i, y=yarn_id: self._unit_changed(y))
                self._put_up_rows[yarn_id] = (box, unit_box)
        self.put_up_title.setVisible(bool(yarn_ids))
        for yarn_id, (box, unit_box) in self._put_up_rows.items():
            put_up = draft.plan.put_ups.get(yarn_id)
            unit = put_up.unit if put_up else PutUpUnit.GRAMS
            unit_box.blockSignals(True)
            unit_box.clear()
            for u in PutUpUnit:
                unit_box.addItem(_put_up_suffix(u, self._imperial), u)
            unit_box.setCurrentIndex(unit_box.findData(unit))
            unit_box.blockSignals(False)
            if not box.hasFocus():
                factor = _put_up_factor(unit, self._imperial)
                box.set_amount(
                    put_up.amount if put_up else None,
                    factor,
                    " " + _put_up_suffix(unit, self._imperial),
                )


def _put_up_factor(unit: PutUpUnit, imperial: bool) -> float:
    """Display units per stored unit (grams or meters)."""
    if not imperial:
        return 1.0
    return 1 / GRAMS_PER_OUNCE if unit is PutUpUnit.GRAMS else 1 / M_PER_YARD


def _put_up_suffix(unit: PutUpUnit, imperial: bool) -> str:
    if unit is PutUpUnit.GRAMS:
        return "oz" if imperial else "g"
    return "yd" if imperial else "m"


def _caption(text: str) -> QLabel:
    label = QLabel(text)
    label.setProperty("role", "caption")
    return label
