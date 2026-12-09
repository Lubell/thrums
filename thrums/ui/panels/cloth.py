"""The Cloth panel: structure, sett, picks, width in reed, and the sett estimate (SPEC 7.4)."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QDoubleSpinBox,
    QFormLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from thrums.core.model import Draft
from thrums.core.sett import STRUCTURE_LABELS, Structure, draft_estimate, why_no_estimate
from thrums.core.units import CM_PER_INCH
from thrums.ui.widgets import WrappedLabel


def density_text(per_cm: float, imperial: bool, what: str = "ends") -> str:
    """ "8 ends per cm (20.3 per inch)", or the imperial value first."""
    per_inch = per_cm * CM_PER_INCH
    if imperial:
        return f"{per_inch:.1f} {what} per inch ({per_cm:.1f} per cm)"
    return f"{per_cm:.1f} {what} per cm ({per_inch:.1f} per inch)"


def length_text(cm: float, imperial: bool) -> str:
    inches = cm / CM_PER_INCH
    if imperial:
        return f"{inches:.1f} in ({cm:.1f} cm)"
    return f"{cm:.1f} cm ({inches:.1f} in)"


class DensityBox(QDoubleSpinBox):
    """A density in the display unit; the lowest value shows "Not set" and means None."""

    def __init__(self) -> None:
        super().__init__()
        self.setDecimals(1)
        self.setRange(0.0, 400.0)
        self.setSingleStep(0.5)
        self.setSpecialValueText(self.tr("Not set"))
        self.setKeyboardTracking(False)  # one change when typing is done
        self.imperial = False

    def set_per_cm(self, per_cm: float | None, imperial: bool) -> None:
        self.imperial = imperial
        self.setSuffix(self.tr(" per inch") if imperial else self.tr(" per cm"))
        self.blockSignals(True)
        if per_cm is None:
            self.setValue(0.0)
        else:
            self.setValue(per_cm * CM_PER_INCH if imperial else per_cm)
        self.blockSignals(False)

    def per_cm(self) -> float | None:
        v = self.value()
        if v <= 0:
            return None
        return v / CM_PER_INCH if self.imperial else v


class ClothPanel(QWidget):
    """Edits go out as signals in ends (or picks) per cm; the window runs the commands."""

    sett_changed = Signal(object)  # float | None, ends per cm
    ppcm_changed = Signal(object)  # float | None, picks per cm
    structure_changed = Signal(object)  # Structure | None

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._estimate_epcm: float | None = None
        col = QVBoxLayout(self)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(8)
        form = QFormLayout()
        form.setContentsMargins(0, 0, 0, 0)
        form.setHorizontalSpacing(12)
        form.setVerticalSpacing(8)
        self.structure = QComboBox()
        self.structure.addItem(self.tr("Not set"), None)
        for s in Structure:
            self.structure.addItem(STRUCTURE_LABELS[s].capitalize(), s)
        self.structure.activated.connect(
            lambda _i: self.structure_changed.emit(self.structure.currentData())
        )
        self.sett = DensityBox()
        self.sett.valueChanged.connect(lambda _v: self.sett_changed.emit(self.sett.per_cm()))
        self.picks = DensityBox()
        self.picks.valueChanged.connect(lambda _v: self.ppcm_changed.emit(self.picks.per_cm()))
        self.in_reed = QLabel()
        form.addRow(_caption(self.tr("Structure")), self.structure)
        form.addRow(_caption(self.tr("Sett")), self.sett)
        form.addRow(_caption(self.tr("Picks")), self.picks)
        form.addRow(_caption(self.tr("In reed")), self.in_reed)
        col.addLayout(form)
        self.estimate = WrappedLabel()
        self.estimate.setProperty("role", "caption")
        self.estimate.setTextFormat(Qt.TextFormat.PlainText)
        col.addWidget(self.estimate)
        self.use_estimate = QPushButton(self.tr("Use Estimate"))
        self.use_estimate.clicked.connect(self._use_estimate)
        col.addWidget(self.use_estimate, 0, Qt.AlignmentFlag.AlignLeft)

    def _use_estimate(self) -> None:
        if self._estimate_epcm is not None:
            self.sett_changed.emit(round(self._estimate_epcm, 1))

    def set_draft(self, draft: Draft, imperial: bool) -> None:
        index = self.structure.findData(draft.structure)
        self.structure.setCurrentIndex(max(0, index))
        if not self.sett.hasFocus():
            self.sett.set_per_cm(draft.sett_epcm, imperial)
        if not self.picks.hasFocus():
            self.picks.set_per_cm(draft.ppcm, imperial)
        if draft.sett_epcm:
            self.in_reed.setText(length_text(draft.num_ends / draft.sett_epcm, imperial))
        else:
            self.in_reed.setText(self.tr("Set the sett to see it"))
        estimate, warp = draft_estimate(draft)
        self._estimate_epcm = estimate.epcm if estimate else None
        self.use_estimate.setVisible(estimate is not None)
        if estimate is None or warp is None:
            self.estimate.setText(why_no_estimate(warp.yarn if warp else None, draft.structure))
            return
        lines = [
            self.tr("Estimate for {0}: {1}").format(
                warp.yarn.name, density_text(estimate.epcm, imperial)
            )
        ]
        if estimate.range_epcm:
            lo, hi = estimate.range_epcm
            lines.append(
                self.tr("From {0} (open) to {1} (dense).").format(
                    density_text(lo, imperial), density_text(hi, imperial)
                )
            )
        lines.append(self.tr("Basis: {0}.").format(estimate.basis))
        if warp.mixed:
            lines.append(
                self.tr("The warp mixes yarns; this is for {0}, used by {1} ends.").format(
                    warp.yarn.name, warp.ends
                )
            )
        lines.append(estimate.note)
        self.estimate.setText("\n".join(lines))


def _caption(text: str) -> QLabel:
    label = QLabel(text)
    label.setProperty("role", "caption")
    return label
