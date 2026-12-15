"""The Yarns panel: the yarns in this draft, with their colors as small skeins (SPEC 7.5)."""

from __future__ import annotations

from PySide6.QtCore import QRectF, QSize, Qt, Signal
from PySide6.QtGui import QKeyEvent, QMouseEvent, QPainter, QPaintEvent
from PySide6.QtWidgets import QFrame, QHBoxLayout, QMenu, QPushButton, QVBoxLayout, QWidget

from thrums.core.model import Color, Draft
from thrums.core.yarn import Yarn
from thrums.ui.panels.palette import color_name, paint_skein
from thrums.ui.style import button_row
from thrums.ui.theme import Theme
from thrums.ui.widgets import WrappedLabel

SKEIN_W, SKEIN_H = 22, 13
MAX_SKEINS = 6


def yarn_colors(draft: Draft, yarn: Yarn) -> list[Color]:
    """The palette colors linked to ``yarn``, then the yarn's own colors not already shown."""
    linked = [e.color for e in draft.palette if e.yarn_id == yarn.id]
    rgb = {(c.r, c.g, c.b) for c in linked}
    return linked + [c for c in yarn.colors if (c.r, c.g, c.b) not in rgb]


def yarn_summary(draft: Draft, yarn: Yarn) -> str:
    parts = [yarn.count.label() if yarn.count else None]
    if yarn.wpi:
        parts.append(f"{yarn.wpi:g} WPI")
    ends = sum(
        int((draft.warp_colors == i).sum())
        for i, e in enumerate(draft.palette)
        if e.yarn_id == yarn.id
    )
    picks = sum(
        int((draft.weft_colors == i).sum())
        for i, e in enumerate(draft.palette)
        if e.yarn_id == yarn.id
    )
    if ends:
        parts.append(f"{ends} ends")
    if picks:
        parts.append(f"{picks} picks")
    if not ends and not picks:
        linked = any(e.yarn_id == yarn.id for e in draft.palette)
        parts.append("not used yet" if linked else "not linked to a color yet")
    return ", ".join(p for p in parts if p)


class Skeins(QWidget):
    def __init__(self, colors: list[Color], theme: Theme) -> None:
        super().__init__()
        self.colors = colors[:MAX_SKEINS]
        self.theme = theme
        n = max(1, len(self.colors))
        self.setFixedSize(QSize(n * (SKEIN_W + 2), SKEIN_H + 4))

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: N802 (Qt API)
        if not self.colors:
            return
        qp = QPainter(self)
        for i, c in enumerate(self.colors):
            paint_skein(qp, QRectF(i * (SKEIN_W + 2), 2, SKEIN_W, SKEIN_H), c, self.theme)
        qp.end()


class YarnRow(QFrame):
    """One yarn: name, count and use, color skeins. Click or Enter selects; double-click edits."""

    clicked = Signal()
    activated = Signal()

    def __init__(self, draft: Draft, yarn: Yarn, theme: Theme) -> None:
        super().__init__()
        self.yarn = yarn
        self.setObjectName("WarningRow")  # shares the hover and focus look
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setProperty("selected", False)
        col = QVBoxLayout(self)
        col.setContentsMargins(6, 4, 6, 4)
        col.setSpacing(2)
        top = QHBoxLayout()
        self.name = WrappedLabel(yarn.name)
        top.addWidget(self.name, 1)
        colors = yarn_colors(draft, yarn)
        if colors:
            top.addWidget(Skeins(colors, theme), 0, Qt.AlignmentFlag.AlignTop)
        col.addLayout(top)
        self.detail = WrappedLabel(yarn_summary(draft, yarn))
        self.detail.setProperty("role", "caption")
        col.addWidget(self.detail)

    def set_selected(self, selected: bool) -> None:
        self.setProperty("selected", selected)
        self.setFrameShape(QFrame.Shape.Box if selected else QFrame.Shape.NoFrame)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:  # noqa: N802 (Qt API)
        if event.button() is Qt.MouseButton.LeftButton:
            self.clicked.emit()
        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:  # noqa: N802 (Qt API)
        self.activated.emit()

    def keyPressEvent(self, event: QKeyEvent) -> None:  # noqa: N802 (Qt API)
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.activated.emit()
            return
        if event.key() == Qt.Key.Key_Space:
            self.clicked.emit()
            return
        super().keyPressEvent(event)

    def focusInEvent(self, event: object) -> None:  # noqa: N802 (Qt API)
        super().focusInEvent(event)  # type: ignore[arg-type]
        self.clicked.emit()


class YarnsPanel(QWidget):
    library_requested = Signal()
    new_requested = Signal()
    edit_requested = Signal(str)  # yarn id
    remove_requested = Signal(str)
    link_requested = Signal(int, object)  # palette index, yarn id or None

    def __init__(self, theme: Theme, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.theme = theme
        self.rows: list[YarnRow] = []
        self.selected: str | None = None
        self._key: tuple[object, ...] = ()
        self._draft: Draft | None = None
        col = QVBoxLayout(self)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(6)
        self.list = QVBoxLayout()
        self.list.setSpacing(2)
        col.addLayout(self.list)
        self.empty = WrappedLabel(
            self.tr(
                "No yarns yet. Add one from the library, then use Colors to choose "
                "which palette colors are this yarn."
            )
        )
        self.empty.setProperty("role", "caption")
        col.addWidget(self.empty)
        row = button_row()
        self.library_button = QPushButton(self.tr("Library..."))
        self.new_button = QPushButton(self.tr("New..."))
        self.library_button.clicked.connect(self.library_requested.emit)
        self.new_button.clicked.connect(self.new_requested.emit)
        row.addWidget(self.library_button, 1)
        row.addWidget(self.new_button, 1)
        col.addLayout(row)
        row2 = button_row()
        self.colors_button = QPushButton(self.tr("Colors"))
        self.colors_button.setToolTip(self.tr("Choose which palette colors are the selected yarn"))
        self.colors_menu = QMenu(self.colors_button)
        self.colors_menu.aboutToShow.connect(self.fill_colors_menu)
        self.colors_button.setMenu(self.colors_menu)
        row2.addWidget(self.colors_button, 1)
        self.edit_button = QPushButton(self.tr("Edit..."))
        self.remove_button = QPushButton(self.tr("Remove"))
        self.edit_button.clicked.connect(self._edit)
        self.remove_button.clicked.connect(self._remove)
        row2.addWidget(self.edit_button, 1)
        col.addLayout(row2)
        row3 = button_row()  # two buttons per row fit the sidebar even with a scroll bar
        row3.addWidget(self.remove_button, 1)
        row3.addStretch(1)
        col.addLayout(row3)

    def fill_colors_menu(self) -> None:
        """One checkable entry per palette color; checked means it is the selected yarn."""
        self.colors_menu.clear()
        d = self._draft
        if d is None or self.selected is None or self.selected not in d.yarns:
            return
        yarn = d.yarns[self.selected]
        heading = self.colors_menu.addAction(self.tr("Colors that are {0}:").format(yarn.name))
        heading.setEnabled(False)
        self.colors_menu.addSeparator()
        for i, entry in enumerate(d.palette):
            text = f"{i + 1}  {color_name(d, i)}"
            other = d.yarns.get(entry.yarn_id) if entry.yarn_id else None
            if other is not None and other.id != yarn.id:
                text += self.tr(" (now {0})").format(other.name)
            linked = entry.yarn_id == yarn.id
            action = self.colors_menu.addAction(text)
            action.setCheckable(True)
            action.setChecked(linked)
            action.toggled.connect(
                lambda on, i=i, yid=yarn.id: self.link_requested.emit(i, yid if on else None)
            )

    def _edit(self) -> None:
        if self.selected:
            self.edit_requested.emit(self.selected)

    def _remove(self) -> None:
        if self.selected:
            self.remove_requested.emit(self.selected)

    def set_theme(self, theme: Theme) -> None:
        self.theme = theme
        self._key = ()
        if self._draft is not None:
            self.set_draft(self._draft)

    def set_draft(self, draft: Draft) -> None:
        self._draft = draft
        key = (
            tuple(sorted(draft.yarns.items(), key=lambda kv: kv[0])),
            tuple(draft.palette),
            draft.warp_colors.tobytes(),
            draft.weft_colors.tobytes(),
        )
        if key == self._key:
            return
        self._key = key
        for r in self.rows:
            self.list.removeWidget(r)
            r.deleteLater()
        self.rows = []
        for yarn in sorted(draft.yarns.values(), key=lambda y: y.name.casefold()):
            r = YarnRow(draft, yarn, self.theme)
            r.clicked.connect(lambda yid=yarn.id: self.select(yid))
            r.activated.connect(lambda yid=yarn.id: self.edit_requested.emit(yid))
            self.list.addWidget(r)
            self.rows.append(r)
        if self.selected not in draft.yarns:
            self.selected = self.rows[0].yarn.id if self.rows else None
        self.select(self.selected)
        self.empty.setVisible(not self.rows)

    def select(self, yarn_id: str | None) -> None:
        self.selected = yarn_id
        for r in self.rows:
            r.set_selected(r.yarn.id == yarn_id)
        self.colors_button.setEnabled(yarn_id is not None)
        self.edit_button.setEnabled(yarn_id is not None)
        self.remove_button.setEnabled(yarn_id is not None)
