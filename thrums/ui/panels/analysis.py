"""The Analysis panel: repeat size, longest floats, and the longest-float check (stage 10)."""

from __future__ import annotations

from PySide6.QtCore import QCoreApplication, Qt, QTimer, Signal
from PySide6.QtWidgets import QCheckBox, QFormLayout, QLabel, QSpinBox, QVBoxLayout, QWidget

from thrums.app.settings import MAX_FLOAT_LIMIT
from thrums.core.analysis import Float, find_repeat, float_analysis
from thrums.core.model import Draft
from thrums.ui.panels.cloth import length_text
from thrums.ui.widgets import WrappedLabel

IMMEDIATE_CELLS = 200 * 200  # larger drafts are analyzed once edits pause
DEFER_MS = 300


def _tr(text: str) -> str:
    return QCoreApplication.translate("Analysis", text)


def repeat_text(draft: Draft) -> str:
    r = find_repeat(draft)
    if not r.woven_ends or not r.woven_picks:
        return _tr("Nothing drafted yet")
    text = _tr("{0} ends x {1} picks").format(r.ends, r.picks)
    if not r.repeats:
        text += _tr(" (the whole draft)")
    return text


def float_text(f: Float | None, warp: bool, draft: Draft, imperial: bool) -> str:
    """ "3 picks, 0.4 cm (0.1 in), on end 3, from pick 1", plus "on the back" when it is."""
    if f is None:
        return _tr("None yet")
    crossed = _tr("picks") if warp else _tr("ends")
    if f.length == 1:
        crossed = _tr("pick") if warp else _tr("end")
    density = draft.ppcm if warp else draft.sett_epcm
    size = f", {length_text(f.length / density, imperial)}," if density else ""
    thread = _tr("end") if warp else _tr("pick")
    start = _tr("pick") if warp else _tr("end")
    text = _tr("{0} {1}{2} on {3} {4}, from {5} {6}").format(
        f.length, crossed, size, thread, f.thread + 1, start, f.start + 1
    )
    if not f.face:
        text += _tr(", on the back")
    return text


class AnalysisPanel(QWidget):
    """Shows the analysis of the current draft; the float check settings go out as a signal."""

    float_check_changed = Signal(object, bool)  # limit in threads or None, wraparound

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        col = QVBoxLayout(self)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(8)
        form = QFormLayout()
        form.setContentsMargins(0, 0, 0, 0)
        form.setHorizontalSpacing(12)
        form.setVerticalSpacing(8)
        self.repeat = WrappedLabel()
        self.warp_float = WrappedLabel()
        self.weft_float = WrappedLabel()
        form.addRow(_caption(self.tr("Repeat")), self.repeat)
        form.addRow(_caption(self.tr("Warp float")), self.warp_float)
        form.addRow(_caption(self.tr("Weft float")), self.weft_float)
        self.limit = QSpinBox()
        self.limit.setRange(0, MAX_FLOAT_LIMIT)
        self.limit.setSpecialValueText(self.tr("No limit"))
        self.limit.setSuffix(self.tr(" threads"))
        self.limit.setKeyboardTracking(False)
        self.limit.setToolTip(
            self.tr("Floats longer than this are listed in Warnings and marked on the drawdown")
        )
        form.addRow(_caption(self.tr("Limit")), self.limit)
        col.addLayout(form)
        self.wrap = QCheckBox(self.tr("Floats wrap around the edges"))
        self.wrap.setToolTip(
            self.tr(
                "Treat the draft as one repeat of a larger cloth, so floats continue "
                "across its edges"
            )
        )
        col.addWidget(self.wrap)
        self._pending: tuple[Draft, bool, int | None, bool] | None = None
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(DEFER_MS)
        self._timer.timeout.connect(self.refresh_now)
        self.limit.valueChanged.connect(lambda _v: self._emit())
        self.wrap.toggled.connect(lambda _on: self._emit())

    def _emit(self) -> None:
        value = self.limit.value()
        self.float_check_changed.emit(value or None, self.wrap.isChecked())

    def set_draft(self, draft: Draft, imperial: bool, limit: int | None, wrap: bool) -> None:
        """Update now if the draft is small, otherwise once edits pause (the analysis of a
        large draft takes a noticeable moment, too long to repeat on every brush stroke)."""
        self._pending = (draft, imperial, limit, wrap)
        if draft.num_ends * draft.num_picks <= IMMEDIATE_CELLS:
            self.refresh_now()
        else:
            self._timer.start()

    def refresh_now(self) -> None:
        if self._pending is None:
            return
        draft, imperial, limit, wrap = self._pending
        self._pending = None
        for box, value in ((self.limit, limit or 0), (self.wrap, wrap)):
            box.blockSignals(True)
            if isinstance(box, QSpinBox):
                if not box.hasFocus():
                    box.setValue(int(value))
            else:
                box.setChecked(bool(value))
            box.blockSignals(False)
        self.repeat.setText(repeat_text(draft))
        fa = float_analysis(draft, wrap)
        self.warp_float.setText(float_text(fa.longest_warp, True, draft, imperial))
        self.weft_float.setText(float_text(fa.longest_weft, False, draft, imperial))


def _caption(text: str) -> QLabel:
    label = QLabel(text)
    label.setProperty("role", "caption")
    label.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
    return label
