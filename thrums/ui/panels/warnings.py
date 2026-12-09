"""The Warnings panel: soft violations, with a click to show where (SPEC 6.3)."""

from __future__ import annotations

from PySide6.QtCore import QPointF, Qt, Signal
from PySide6.QtGui import QIcon, QPainter, QPen, QPixmap, QPolygonF
from PySide6.QtWidgets import QLabel, QListWidget, QListWidgetItem, QVBoxLayout, QWidget

from thrums.core.validate import INFORMATIONAL_RULES, Severity, Violation
from thrums.ui.assets import qcolor
from thrums.ui.theme import Theme

_INDEX = Qt.ItemDataRole.UserRole


def warning_icon(theme: Theme, informational: bool) -> QIcon:
    """A small triangle for warnings, a hollow circle for notes (shape, not just color)."""
    c = theme.colors
    pix = QPixmap(32, 32)
    pix.fill(Qt.GlobalColor.transparent)
    qp = QPainter(pix)
    qp.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    qp.setPen(QPen(qcolor(c.ink_soft), 2.0))
    if informational:
        qp.setBrush(Qt.BrushStyle.NoBrush)
        qp.drawEllipse(QPointF(16, 16), 9, 9)
    else:
        qp.setBrush(qcolor(c.warn))
        qp.drawPolygon(QPolygonF([QPointF(16, 5), QPointF(28, 27), QPointF(4, 27)]))
    qp.end()
    return QIcon(pix)


class WarningsPanel(QWidget):
    """Lists warnings (most important first) and notes; emits ``chosen`` on click."""

    chosen = Signal(object)  # the Violation

    def __init__(self, theme: Theme, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.theme = theme
        self.violations: list[Violation] = []
        col = QVBoxLayout(self)
        col.setContentsMargins(0, 0, 0, 0)
        self.empty = QLabel(self.tr("No warnings."))
        self.empty.setProperty("role", "caption")
        self.list = QListWidget()
        self.list.setObjectName("WarningsList")
        self.list.setWordWrap(True)
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.list.itemClicked.connect(self._on_clicked)
        self.list.itemActivated.connect(self._on_clicked)
        col.addWidget(self.empty)
        col.addWidget(self.list)

    def set_theme(self, theme: Theme) -> None:
        self.theme = theme
        self.set_violations(self.violations)

    def set_violations(self, violations: list[Violation]) -> None:
        soft = [v for v in violations if v.severity is Severity.SOFT]
        # Real warnings first, informational notes after.
        soft.sort(key=lambda v: v.rule in INFORMATIONAL_RULES)
        self.violations = soft
        self.list.clear()
        for i, v in enumerate(soft):
            item = QListWidgetItem(
                warning_icon(self.theme, v.rule in INFORMATIONAL_RULES), v.message
            )
            item.setData(_INDEX, i)
            item.setToolTip(v.message)
            self.list.addItem(item)
        self.empty.setVisible(not soft)
        self.list.setVisible(bool(soft))
        self.list.setFixedHeight(min(260, max(1, self.list.count()) * 64))

    def counts(self) -> tuple[int, int]:
        """(warnings, notes)."""
        notes = sum(v.rule in INFORMATIONAL_RULES for v in self.violations)
        return len(self.violations) - notes, notes

    def _on_clicked(self, item: QListWidgetItem) -> None:
        self.chosen.emit(self.violations[int(item.data(_INDEX))])
