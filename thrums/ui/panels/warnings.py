"""The Warnings panel: soft violations, with a click to show where (SPEC 6.3)."""

from __future__ import annotations

from PySide6.QtCore import QPointF, Qt, Signal
from PySide6.QtGui import QKeyEvent, QMouseEvent, QPainter, QPen, QPixmap, QPolygonF
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from thrums.core.validate import INFORMATIONAL_RULES, Severity, Violation
from thrums.ui.assets import qcolor
from thrums.ui.theme import Theme
from thrums.ui.widgets import WrappedLabel

ICON = 16  # logical pixels


def warning_pixmap(theme: Theme, informational: bool, dpr: float = 2.0) -> QPixmap:
    """A small triangle for warnings, a hollow circle for notes (shape, not just color)."""
    c = theme.colors
    size = round(ICON * dpr)
    pix = QPixmap(size, size)
    pix.fill(Qt.GlobalColor.transparent)
    qp = QPainter(pix)
    qp.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    qp.scale(size / 32, size / 32)
    qp.setPen(QPen(qcolor(c.ink_soft), 2.0))
    if informational:
        qp.setBrush(Qt.BrushStyle.NoBrush)
        qp.drawEllipse(QPointF(16, 16), 9, 9)
    else:
        qp.setBrush(qcolor(c.warn))
        qp.drawPolygon(QPolygonF([QPointF(16, 5), QPointF(28, 27), QPointF(4, 27)]))
    qp.end()
    pix.setDevicePixelRatio(dpr)
    return pix


class WarningRow(QFrame):
    """One warning: icon and wrapped message. Click, Enter, or Space shows it on the canvas."""

    clicked = Signal()

    def __init__(self, violation: Violation, theme: Theme, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.violation = violation
        self.setObjectName("WarningRow")
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip(self.tr("Show on the draft"))
        row = QHBoxLayout(self)
        row.setContentsMargins(4, 4, 4, 4)
        row.setSpacing(8)
        self.icon = QLabel()
        self.icon.setPixmap(
            warning_pixmap(theme, violation.rule in INFORMATIONAL_RULES, self.devicePixelRatioF())
        )
        self.icon.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.text = WrappedLabel(violation.message)
        row.addWidget(self.icon)
        row.addWidget(self.text, 1)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:  # noqa: N802 (Qt API)
        if event.button() is Qt.MouseButton.LeftButton and self.rect().contains(
            event.position().toPoint()
        ):
            self.clicked.emit()
        super().mouseReleaseEvent(event)

    def keyPressEvent(self, event: QKeyEvent) -> None:  # noqa: N802 (Qt API)
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
            self.clicked.emit()
            return
        super().keyPressEvent(event)


class WarningsPanel(QWidget):
    """Lists warnings (most important first) and notes; emits ``chosen`` on click."""

    chosen = Signal(object)  # the Violation

    def __init__(self, theme: Theme, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.theme = theme
        self.violations: list[Violation] = []
        self.rows: list[WarningRow] = []
        self.col = QVBoxLayout(self)
        self.col.setContentsMargins(0, 0, 0, 0)
        self.col.setSpacing(2)
        self.empty = QLabel(self.tr("No warnings."))
        self.empty.setProperty("role", "caption")
        self.col.addWidget(self.empty)

    def set_theme(self, theme: Theme) -> None:
        self.theme = theme
        current, self.violations = self.violations, []
        self.set_violations(current)  # rebuild the rows with icons in the new colors

    def set_violations(self, violations: list[Violation]) -> None:
        soft = [v for v in violations if v.severity is Severity.SOFT]
        # Real warnings first, informational notes after.
        soft.sort(key=lambda v: v.rule in INFORMATIONAL_RULES)
        if soft == self.violations and len(self.rows) == len(soft):
            return  # unchanged: keep the rows (and keyboard focus)
        self.violations = soft
        for row in self.rows:
            self.col.removeWidget(row)
            row.deleteLater()
        self.rows = []
        for v in soft:
            row = WarningRow(v, self.theme, self)
            row.clicked.connect(lambda v=v: self.chosen.emit(v))
            self.col.addWidget(row)
            self.rows.append(row)
        self.empty.setVisible(not soft)

    def counts(self) -> tuple[int, int]:
        """(warnings, notes)."""
        notes = sum(v.rule in INFORMATIONAL_RULES for v in self.violations)
        return len(self.violations) - notes, notes
