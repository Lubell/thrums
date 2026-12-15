"""The Palette panel: the draft's colors as small skeins; choose, add, edit, remove (SPEC 10)."""

from __future__ import annotations

from PySide6.QtCore import QCoreApplication, QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import (
    QColor,
    QIcon,
    QPainter,
    QPainterPath,
    QPaintEvent,
    QPen,
    QPixmap,
    QResizeEvent,
)
from PySide6.QtWidgets import (
    QAbstractButton,
    QButtonGroup,
    QGridLayout,
    QMenu,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from thrums.core.colors import SWATCHES
from thrums.core.model import Color, Draft
from thrums.core.validate import format_indices
from thrums.ui.assets import qcolor
from thrums.ui.style import button_row
from thrums.ui.theme import Theme, relative_luminance
from thrums.ui.widgets import WrappedLabel

CHIP = 34  # logical pixels
CHIP_WIDTH = CHIP + 6
CHIP_SPACING = 2


def _hex(c: Color) -> str:
    return f"#{c.r:02X}{c.g:02X}{c.b:02X}"


def color_name(draft: Draft, index: int) -> str:
    c = draft.palette[index].color
    return c.name or QCoreApplication.translate("Palette", "Color {0}").format(index + 1)


def paint_skein(qp: QPainter, rect: QRectF, color: Color, theme: Theme) -> None:
    """A small twisted skein: a rounded body with a few strands, outlined softly."""
    base = QColor(color.r, color.g, color.b)
    dark = base.darker(135)
    light = base.lighter(118)
    qp.save()
    qp.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    body = QPainterPath()
    body.addRoundedRect(rect, rect.height() * 0.32, rect.height() * 0.32)
    qp.fillPath(body, base)
    qp.setClipPath(body)
    w = max(1.0, rect.width() / 14)
    for i in range(-2, 9):
        x = rect.left() + i * rect.width() / 6
        qp.setPen(QPen(dark if i % 2 else light, w))
        qp.drawLine(QPointF(x, rect.bottom()), QPointF(x + rect.width() * 0.45, rect.top()))
    qp.setClipping(False)
    qp.setPen(QPen(qcolor(theme.colors.rule_strong), 1.0))
    qp.setBrush(Qt.BrushStyle.NoBrush)
    qp.drawPath(body)
    qp.restore()


def skein_icon(color: Color, theme: Theme, size: int = 20, dpr: float = 2.0) -> QIcon:
    pix = QPixmap(round(size * 1.6 * dpr), round(size * dpr))
    pix.fill(Qt.GlobalColor.transparent)
    pix.setDevicePixelRatio(dpr)
    qp = QPainter(pix)
    paint_skein(qp, QRectF(1, 2, size * 1.6 - 2, size - 4), color, theme)
    qp.end()
    return QIcon(pix)


class SwatchChip(QAbstractButton):
    """One palette color. Checked means current: shown by a ring and a check mark."""

    def __init__(self, index: int, color: Color, theme: Theme, parent: QWidget | None = None):
        super().__init__(parent)
        self.index = index
        self.color = color
        self.theme = theme
        self.setCheckable(True)
        self.setFixedSize(QSize(CHIP_WIDTH, CHIP))
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: N802 (Qt API)
        qp = QPainter(self)
        qp.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        c = self.theme.colors
        r = QRectF(self.rect()).adjusted(5, 7, -5, -7)
        paint_skein(qp, r, self.color, self.theme)
        if self.isChecked() or self.hasFocus():
            qp.setPen(QPen(qcolor(c.accent), 2.0 if self.isChecked() else 1.0))
            qp.setBrush(Qt.BrushStyle.NoBrush)
            qp.drawRoundedRect(QRectF(self.rect()).adjusted(1.5, 3, -1.5, -3), 9, 9)
        if self.isChecked():
            lum = relative_luminance(_hex(self.color))
            # The theme's darker and lighter of ink and paper, whichever stands out on the chip.
            dark, light = sorted((c.ink, c.paper), key=relative_luminance)
            mark = qcolor(dark if lum > 0.4 else light)
            qp.setPen(QPen(mark, 2.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            cx, cy = r.center().x(), r.center().y()
            qp.drawPolyline(
                [QPointF(cx - 5, cy), QPointF(cx - 1.5, cy + 3.5), QPointF(cx + 5, cy - 4)]
            )
        qp.end()


class PalettePanel(QWidget):
    """Chips for the palette; signals ask the window to run the commands."""

    current_changed = Signal(int)
    add_requested = Signal(object)  # Color, or None for "Other Color..."
    edit_requested = Signal(int)
    remove_requested = Signal(int)

    def __init__(self, theme: Theme, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.theme = theme
        self.current = 0
        self.chips: list[SwatchChip] = []
        self._draft: Draft | None = None
        self._key: tuple[object, ...] = ()
        col = QVBoxLayout(self)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(8)
        self.grid_host = QWidget()
        self.grid = QGridLayout(self.grid_host)
        self.grid.setContentsMargins(0, 0, 0, 0)
        self.grid.setHorizontalSpacing(CHIP_SPACING)
        self.grid.setVerticalSpacing(CHIP_SPACING)
        self.grid.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
        self._columns = 5
        self.group = QButtonGroup(self)
        self.group.setExclusive(True)
        col.addWidget(self.grid_host)
        self.info = WrappedLabel()
        self.info.setProperty("role", "caption")
        col.addWidget(self.info)
        row = button_row()
        self.add_button = QPushButton(self.tr("Add"))
        self.add_menu = QMenu(self.add_button)
        self.add_button.setMenu(self.add_menu)
        self.edit_button = QPushButton(self.tr("Edit..."))
        self.remove_button = QPushButton(self.tr("Remove..."))
        self.edit_button.clicked.connect(lambda: self.edit_requested.emit(self.current))
        self.remove_button.clicked.connect(lambda: self.remove_requested.emit(self.current))
        # Two rows, so the buttons never squeeze in the narrow sidebar.
        row.addWidget(self.add_button, 1)
        row.addWidget(self.edit_button, 1)
        col.addLayout(row)
        second = button_row()
        second.addWidget(self.remove_button, 1)
        second.addStretch(1)
        col.addLayout(second)
        self._fill_add_menu()

    def _fill_add_menu(self) -> None:
        self.add_menu.clear()
        for color in SWATCHES:
            action = self.add_menu.addAction(skein_icon(color, self.theme), color.name or "")
            action.triggered.connect(lambda _c=False, color=color: self.add_requested.emit(color))
        self.add_menu.addSeparator()
        other = self.add_menu.addAction(self.tr("Other Color..."))
        other.triggered.connect(lambda: self.add_requested.emit(None))

    def set_theme(self, theme: Theme) -> None:
        self.theme = theme
        self._fill_add_menu()
        self._key = ()
        if self._draft is not None:
            self.set_draft(self._draft)

    def set_draft(self, draft: Draft) -> None:
        """Show ``draft``'s palette (rebuilt only when the colors change)."""
        self._draft = draft
        key = tuple((e.color.r, e.color.g, e.color.b, e.color.name) for e in draft.palette)
        if key != self._key:
            self._key = key
            for chip in self.chips:
                self.group.removeButton(chip)
                chip.deleteLater()
            self.chips = []
            for i, entry in enumerate(draft.palette):
                chip = SwatchChip(i, entry.color, self.theme, self.grid_host)
                chip.clicked.connect(lambda _c=False, i=i: self.set_current(i, emit=True))
                chip.setToolTip(color_name(draft, i))
                self.group.addButton(chip)
                self.chips.append(chip)
            self._place_chips()
        self.set_current(min(self.current, len(draft.palette) - 1))
        self.remove_button.setEnabled(len(draft.palette) > 1)

    def columns_for(self, width: int) -> int:
        return max(1, (width + CHIP_SPACING) // (CHIP_WIDTH + CHIP_SPACING))

    def _place_chips(self) -> None:
        for chip in self.chips:
            self.grid.removeWidget(chip)
        for i, chip in enumerate(self.chips):
            self.grid.addWidget(chip, i // self._columns, i % self._columns)

    def resizeEvent(self, event: QResizeEvent) -> None:  # noqa: N802 (Qt API)
        super().resizeEvent(event)
        columns = self.columns_for(self.width())
        if columns != self._columns:
            self._columns = columns
            self._place_chips()

    def minimumSizeHint(self) -> QSize:  # noqa: N802 (Qt API)
        # Chips wrap to the width, so only one chip's width is required.
        hint = super().minimumSizeHint()
        return QSize(CHIP_WIDTH, hint.height())

    def set_current(self, index: int, *, emit: bool = False) -> None:
        if not self.chips:
            return
        index = max(0, min(index, len(self.chips) - 1))
        self.current = index
        self.chips[index].setChecked(True)
        self._update_info()
        if emit:
            self.current_changed.emit(index)

    def _update_info(self) -> None:
        d = self._draft
        if d is None or not self.chips:
            return
        i = self.current
        ends = [int(e) for e in (d.warp_colors == i).nonzero()[0]]
        picks = [int(p) for p in (d.weft_colors == i).nonzero()[0]]
        parts = [color_name(d, i)]
        parts.append(
            self.tr("ends {0}").format(format_indices(ends)) if ends else self.tr("no ends")
        )
        parts.append(
            self.tr("picks {0}").format(format_indices(picks)) if picks else self.tr("no picks")
        )
        self.info.setText(self.tr("{0}: {1}; {2}").format(*parts))
