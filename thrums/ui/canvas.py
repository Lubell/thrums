"""DraftCanvas: the editable four-part grid (SPEC sections 3, 10, 14.3).

Painting goes through ``render.paint_draft`` with the same layout the tests
check, limited to the exposed region. Every edit is a command executed by the
document, so undo, redo, and HARD-rule refusals work the same everywhere.

Mouse: click or drag in the threading, tie-up, treadling, or liftplan to draw
with the current tool; middle-drag or scroll to move around; Ctrl+wheel zooms
around the pointer. Keyboard: arrows move a cell cursor, Tab moves to the next
grid, Space applies the tool, Delete erases.
"""

from __future__ import annotations

import dataclasses
import math
from enum import Enum

from PySide6.QtCore import (
    QEasingCurve,
    QPoint,
    QPointF,
    QRect,
    QRectF,
    Qt,
    QVariantAnimation,
    Signal,
)
from PySide6.QtGui import (
    QFont,
    QFontMetricsF,
    QKeyEvent,
    QMouseEvent,
    QPainter,
    QPaintEvent,
    QPen,
    QRegion,
    QResizeEvent,
    QWheelEvent,
)
from PySide6.QtWidgets import QAbstractScrollArea, QToolTip, QWidget

from thrums.app.commands import (
    DRAWING_OWNS_GRIDS,
    Command,
    PaintCells,
    PaintDrawing,
    Region,
    SetThreadingShaft,
    SetWarpColor,
    SetWeftColor,
)
from thrums.app.document import Document
from thrums.app.highlights import Highlight
from thrums.app.settings import MAX_CELL, MIN_CELL
from thrums.core.model import Quadrant, ShedType
from thrums.core.transforms import Axis, Span
from thrums.ui.assets import paper_tile, qcolor
from thrums.ui.layout import QUADRANT_AREAS, Area, Block, Layout
from thrums.ui.render import (
    RenderOptions,
    highlight_shapes,
    layout_for,
    paint_draft,
    paint_highlights,
)
from thrums.ui.style import UI_FONT_PX
from thrums.ui.theme import LIGHT, Theme

ZOOM_STEPS = (4, 5, 6, 8, 10, 12, 14, 16, 20, 24, 28, 32, 40, 48, 56, 64)
ZOOM_MS = 140
PULSE_MS = 1400
FLASH_MS = 450

EDITABLE_AREAS: dict[Area, Quadrant] = {
    Area.THREADING: Quadrant.THREADING,
    Area.TIEUP: Quadrant.TIEUP,
    Area.TREADLING: Quadrant.TREADLING,
    Area.LIFTPLAN: Quadrant.LIFTPLAN,
}
_REGION_AREAS: dict[Region, Area] = {
    Region.THREADING: Area.THREADING,
    Region.TIEUP: Area.TIEUP,
    Region.TREADLING: Area.TREADLING,
    Region.LIFTPLAN: Area.LIFTPLAN,
    Region.WARP_COLORS: Area.WARP_COLORS,
    Region.WEFT_COLORS: Area.WEFT_COLORS,
}


COLOR_BANDS = (Area.WARP_COLORS, Area.WEFT_COLORS)  # painted with the current color


class Tool(Enum):
    DRAW = "draw"
    ERASE = "erase"
    PICK = "pick"  # eyedropper: make a thread's color the current color
    SELECT = "select"  # choose a range of ends or picks for the transforms


# Where a drag selects ends, and where it selects picks (DECISIONS 2026-12-10). The
# drawdown carries a selection along while dragging but does not start one.
END_AREAS = (Area.THREADING, Area.WARP_COLORS, Area.END_NUMBERS)
PICK_AREAS = (Area.TREADLING, Area.LIFTPLAN, Area.WEFT_COLORS, Area.PICK_NUMBERS)


def thread_of(cell: tuple[Area, int, int], axis: Axis) -> int | None:
    """The end or pick a cell belongs to, or None if it is not on that axis."""
    area, r, c = cell
    if area is Area.DRAWDOWN:
        return c if axis is Axis.ENDS else r
    return r if area in (END_AREAS if axis is Axis.ENDS else PICK_AREAS) else None


Cell = tuple[Area, int, int]  # area and data (row, col)


class DraftCanvas(QAbstractScrollArea):
    hover_changed = Signal(str)  # "End 12, Pick 30", or "" off the grid
    message = Signal(str)  # a short notice for the status bar (for example a refused edit)
    zoom_changed = Signal(int)
    color_picked = Signal(int)  # the eyedropper chose this palette index
    selection_changed = Signal()
    delete_selection_requested = Signal()

    def __init__(
        self,
        document: Document,
        theme: Theme = LIGHT,
        options: RenderOptions | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._theme = theme
        base = options or RenderOptions()
        self._options = dataclasses.replace(base, background=False, header=False)
        self._layout: Layout = layout_for(document.draft, self._options)
        self.tool = Tool.DRAW
        self.current_color = 0  # palette index painted on the color bands
        self.color_tip = ""  # the color tooltip shown while hovering, if any
        self.animate_zoom = True
        self.text_scale = 1.0  # View > Text Size, for the notation label
        self.cursor_cell: Cell | None = None
        self.hover_cell: Cell | None = None
        self._stroke_id = 0
        self._stroke: _Stroke | None = None
        self._pan_from: QPoint | None = None
        self._flash: tuple[Cell, float] | None = None  # cell and opacity
        self._target_cell = float(self._options.cell)
        self._zoom_anim = QVariantAnimation(self)
        self._zoom_anim.setDuration(ZOOM_MS)
        self._zoom_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._zoom_anim.valueChanged.connect(self._on_zoom_step)
        self._zoom_anchor = QPointF()
        self._flash_anim = QVariantAnimation(self)
        self._flash_anim.setDuration(FLASH_MS)
        self._flash_anim.setStartValue(1.0)
        self._flash_anim.setEndValue(0.0)
        self._flash_anim.valueChanged.connect(self._on_flash_step)
        self._highlights: list[Highlight] = []
        self.selection: tuple[Axis, Span] | None = None
        self._select_anchor: int | None = None  # thread where the selection drag began
        self._pulse: tuple[list[QRectF], float] | None = None  # revealed shapes and opacity
        self._pulse_anim = QVariantAnimation(self)
        self._pulse_anim.setDuration(PULSE_MS)
        self._pulse_anim.setStartValue(1.0)
        self._pulse_anim.setEndValue(0.0)
        self._pulse_anim.setEasingCurve(QEasingCurve.Type.InQuad)
        self._pulse_anim.valueChanged.connect(self._on_pulse_step)

        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.viewport().setMouseTracking(True)
        self.viewport().setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent)
        self.horizontalScrollBar().setSingleStep(16)
        self.verticalScrollBar().setSingleStep(16)
        self.horizontalScrollBar().valueChanged.connect(lambda _: self.viewport().update())
        self.verticalScrollBar().valueChanged.connect(lambda _: self.viewport().update())

        self._document = document
        self._unsubscribe = document.on_changed(self._on_document_changed)
        self._update_scrollbars()

    # ------------------------------------------------------------ public state

    @property
    def document(self) -> Document:
        return self._document

    def set_document(self, document: Document) -> None:
        self._unsubscribe()
        self._document = document
        self._unsubscribe = document.on_changed(self._on_document_changed)
        self.cursor_cell = self.hover_cell = None
        self._relayout()

    def detach(self) -> None:
        """Stop listening to the document (before the canvas is thrown away)."""
        self._unsubscribe()
        self._unsubscribe = lambda: None

    @property
    def theme(self) -> Theme:
        return self._theme

    def set_theme(self, theme: Theme) -> None:
        self._theme = theme
        self.viewport().update()

    @property
    def options(self) -> RenderOptions:
        return self._options

    def set_options(self, options: RenderOptions) -> None:
        """New display options (convention, drawdown mode, ...). The zoom is kept."""
        self._options = dataclasses.replace(
            options, cell=self._options.cell, background=False, header=False
        )
        self._relayout()

    @property
    def layout_cells(self) -> Layout:
        return self._layout

    @property
    def cell(self) -> float:
        return self._options.cell

    # ------------------------------------------------------------ geometry

    def origin(self) -> QPointF:
        """Where the draft's top-left corner is, in viewport pixels (centered when it fits)."""
        vw, vh = self.viewport().width(), self.viewport().height()
        w, h = self._content_size()
        x = (vw - w) // 2 if w < vw else -self.horizontalScrollBar().value()
        y = (vh - h) // 2 if h < vh else -self.verticalScrollBar().value()
        return QPointF(x, y)

    def _content_size(self) -> tuple[int, int]:
        return (
            math.ceil(self._layout.width * self.cell),
            math.ceil(self._layout.height * self.cell),
        )

    def cell_at(self, pos: QPointF | QPoint) -> Cell | None:
        """The block and data cell under a viewport position."""
        o = self.origin()
        x = (pos.x() - o.x()) / self.cell
        y = (pos.y() - o.y()) / self.cell
        return self._layout.hit(x, y)

    def cell_rect(self, cell: Cell) -> QRectF:
        """A data cell's rectangle in viewport pixels."""
        area, r, c = cell
        block = self._layout[area]
        dr, dc = block.to_display(r, c)
        return self._display_rect(block, dr, dc)

    def cell_center(self, cell: Cell) -> QPoint:
        return self.cell_rect(cell).center().toPoint()

    def _display_rect(self, block: Block, dr: int, dc: int, rows: int = 1, cols: int = 1) -> QRectF:
        o, s = self.origin(), self.cell
        return QRectF(
            o.x() + round(block.x * s) + dc * s,
            o.y() + round(block.y * s) + dr * s,
            cols * s,
            rows * s,
        )

    def block_rect(self, area: Area) -> QRectF:
        block = self._layout[area]
        return self._display_rect(block, 0, 0, block.rows, block.cols)

    def _relayout(self) -> None:
        self._layout = layout_for(self._document.draft, self._options)
        self._clamp_selection()
        for attr in ("cursor_cell", "hover_cell"):
            cell = getattr(self, attr)
            if cell is not None and not self._valid(cell):
                setattr(self, attr, None)
        self._update_scrollbars()
        self.viewport().update()

    def _valid(self, cell: Cell) -> bool:
        area, r, c = cell
        if area not in self._layout:
            return False
        block = self._layout[area]
        rows, cols = (block.cols, block.rows) if block.transposed else (block.rows, block.cols)
        return 0 <= r < rows and 0 <= c < cols

    def _update_scrollbars(self) -> None:
        w, h = self._content_size()
        vw, vh = self.viewport().width(), self.viewport().height()
        for bar, content, view in (
            (self.horizontalScrollBar(), w, vw),
            (self.verticalScrollBar(), h, vh),
        ):
            bar.setRange(0, max(0, content - view))
            bar.setPageStep(max(1, view))

    def resizeEvent(self, event: QResizeEvent) -> None:  # noqa: N802 (Qt API)
        super().resizeEvent(event)
        self._update_scrollbars()

    # ------------------------------------------------------------ zoom

    def set_zoom(
        self, cell: float, anchor: QPointF | None = None, *, animate: bool = False
    ) -> None:
        """Set the cell size in logical pixels, keeping the point under ``anchor`` still."""
        target = float(min(MAX_CELL, max(MIN_CELL, round(cell))))
        anchor = anchor if anchor is not None else QPointF(self.viewport().rect().center())
        self._zoom_anchor = anchor
        self._target_cell = target
        if animate and self.animate_zoom and target != self.cell:
            self._zoom_anim.stop()
            self._zoom_anim.setStartValue(float(self.cell))
            self._zoom_anim.setEndValue(target)
            self._zoom_anim.start()
        else:
            self._zoom_anim.stop()
            self._apply_zoom(target, anchor)

    def _on_zoom_step(self, value: object) -> None:
        if isinstance(value, float):
            self._apply_zoom(value, self._zoom_anchor)

    def _apply_zoom(self, cell: float, anchor: QPointF) -> None:
        old_o, old_cell = self.origin(), self.cell
        # The draft point (in cells) under the anchor stays under it.
        px = (anchor.x() - old_o.x()) / old_cell
        py = (anchor.y() - old_o.y()) / old_cell
        self._options = dataclasses.replace(self._options, cell=cell)
        self._update_scrollbars()
        self.horizontalScrollBar().setValue(round(px * cell - anchor.x()))
        self.verticalScrollBar().setValue(round(py * cell - anchor.y()))
        self.viewport().update()
        if cell == self._target_cell:
            self.zoom_changed.emit(int(cell))

    def zoom_in(self, anchor: QPointF | None = None) -> None:
        bigger = [z for z in ZOOM_STEPS if z > self._target_cell]
        if bigger:
            self.set_zoom(bigger[0], anchor, animate=True)

    def zoom_out(self, anchor: QPointF | None = None) -> None:
        smaller = [z for z in ZOOM_STEPS if z < self._target_cell]
        if smaller:
            self.set_zoom(smaller[-1], anchor, animate=True)

    def zoom_to_fit(self) -> None:
        vw, vh = self.viewport().width(), self.viewport().height()
        fit = min(vw / max(self._layout.width, 1), vh / max(self._layout.height, 1))
        self.set_zoom(math.floor(fit), animate=True)

    def wheelEvent(self, event: QWheelEvent) -> None:  # noqa: N802
        if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            steps = event.angleDelta().y()
            if steps > 0:
                self.zoom_in(event.position())
            elif steps < 0:
                self.zoom_out(event.position())
            event.accept()
            return
        super().wheelEvent(event)

    # ------------------------------------------------------------ painting

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: N802
        painter = QPainter(self.viewport())
        try:
            region = event.region()
            rects = [region.boundingRect()] if region.rectCount() > 8 else _rects(region)
            for rect in rects:
                painter.save()
                painter.setClipRect(rect)
                self._paint_rect(painter, rect)
                painter.restore()
        finally:
            painter.end()

    def _paint_rect(self, painter: QPainter, rect: QRect) -> None:
        c = self._theme.colors
        o = self.origin()
        if self._options.grain and self._theme.grain_opacity > 0:
            tile = paper_tile(c.paper, self._theme.grain_opacity)
            painter.drawTiledPixmap(QRectF(rect), tile, QPointF(rect.topLeft()) - o)
        else:
            painter.fillRect(rect, qcolor(c.paper))
        paint_draft(
            painter,
            self._document.draft,
            self._theme,
            self._options,
            origin=o,
            dpr=self.devicePixelRatioF(),
            layout=self._layout,
            drawdown=self._document.drawdown(),
        )
        paint_highlights(
            painter,
            self._highlights,
            self._theme,
            self._options,
            origin=o,
            dpr=self.devicePixelRatioF(),
            layout=self._layout,
        )
        self._paint_notation(painter)
        self._paint_overlay(painter)

    def _paint_overlay(self, painter: QPainter) -> None:
        c = self._theme.colors
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        if self._flash is not None:
            cell, opacity = self._flash
            if self._valid(cell):
                painter.fillRect(self.cell_rect(cell), qcolor(c.error, 0.55 * opacity))
        if self.selection is not None:
            painter.setPen(QPen(qcolor(c.accent), 1.5))
            painter.setBrush(qcolor(c.accent, 0.16))
            for r in self.selection_rects():
                painter.drawRect(r.adjusted(0.75, 0.75, -0.75, -0.75))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(Qt.PenStyle.NoPen)
        if self._pulse is not None:
            rects, opacity = self._pulse
            painter.setPen(QPen(qcolor(c.accent_warm, opacity), 2.5))
            for r in rects:
                painter.drawRoundedRect(r.adjusted(-1, -1, 1, 1), 3, 3)
            painter.setPen(Qt.PenStyle.NoPen)
        if self.hover_cell is not None and self._hover_editable(self.hover_cell[0]):
            pen = QPen(qcolor(c.accent_warm), 1.5)
            painter.setPen(pen)
            r = self.cell_rect(self.hover_cell).adjusted(0.75, 0.75, -0.75, -0.75)
            painter.drawRoundedRect(r, 2.5, 2.5)
        if self.cursor_cell is not None and self._valid(self.cursor_cell) and self.hasFocus():
            pen = QPen(qcolor(c.accent), 2.0)
            painter.setPen(pen)
            r = self.cell_rect(self.cursor_cell).adjusted(1, 1, -1, -1)
            painter.drawRoundedRect(r, 3, 3)
        painter.restore()

    def notation_label(self) -> str | None:
        """ "Filled = shaft rises", when the tie-up or liftplan is shown in the other motion
        from the loom's shed (for example the American layout on a sinking-shed loom)."""
        notation = self._options.convention.filled_means
        if notation is self._document.draft.loom.shed_type:
            return None
        if notation is ShedType.RISING:
            return self.tr("Filled = shaft rises")
        return self.tr("Filled = shaft sinks")

    def _notation_font(self) -> QFont:
        font = QFont(self.font())
        font.setPixelSize(round(UI_FONT_PX * self.text_scale))
        return font

    def notation_rect(self) -> QRectF | None:
        """Where the notation label goes: beside the tie-up (or liftplan) numbers, on the
        side away from the grid, so it never covers a cell."""
        text = self.notation_label()
        if text is None:
            return None
        anchor_area = next(
            (a for a in (Area.RIGHT_NUMBERS, Area.TIEUP, Area.LIFTPLAN) if a in self._layout),
            None,
        )
        if anchor_area is None:
            return None
        anchor = self.block_rect(anchor_area)
        metrics = QFontMetricsF(self._notation_font())
        pad = 4.0
        w = metrics.horizontalAdvance(text) + 2 * pad
        h = metrics.height() + pad
        o = self.origin()
        w_all, h_all = self._content_size()
        x = max(o.x(), min(anchor.left(), o.x() + w_all - w))
        if self._options.convention.threading_above:
            y = max(o.y(), anchor.top() - h - 2)
        else:
            y = min(o.y() + h_all - h, anchor.bottom() + 2)
        return QRectF(x, y, w, h)

    def _paint_notation(self, painter: QPainter) -> None:
        rect = self.notation_rect()
        text = self.notation_label()
        if rect is None or text is None:
            return
        c = self._theme.colors
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(qcolor(c.paper_shade))
        painter.drawRoundedRect(rect, 4, 4)
        painter.setFont(self._notation_font())
        painter.setPen(qcolor(c.ink))
        painter.drawText(rect, int(Qt.AlignmentFlag.AlignCenter), text)
        painter.restore()

    def _hover_editable(self, area: Area) -> bool:
        if area in COLOR_BANDS:
            return True
        if self.drawing_mode:
            return area is Area.DRAWDOWN
        return area in EDITABLE_AREAS

    def _update_cell(self, cell: Cell | None) -> None:
        if cell is not None and self._valid(cell):
            self.viewport().update(self.cell_rect(cell).adjusted(-3, -3, 3, 3).toAlignedRect())

    # ------------------------------------------------------------ document changes

    def _on_document_changed(self, regions: frozenset[Region]) -> None:
        if Region.STRUCTURE in regions:
            self._relayout()
            return
        touched = self._document.last_touched
        if touched is None:
            self.viewport().update()
            return
        region = QRegion()
        for reg, area in _REGION_AREAS.items():
            if reg in regions and area in self._layout:
                region += self.block_rect(area).toAlignedRect()
        if Area.DRAWDOWN in self._layout:
            dd = self._layout[Area.DRAWDOWN]
            for end in touched.ends:
                _, dc = dd.to_display(0, end)
                region += self._display_rect(dd, 0, dc, rows=dd.rows).toAlignedRect()
            for pick in touched.picks:
                dr, _ = dd.to_display(pick, 0)
                region += self._display_rect(dd, dr, 0, cols=dd.cols).toAlignedRect()
        self.viewport().update(region.intersected(self.viewport().rect()))

    # ------------------------------------------------------------ editing

    def _displayed(self, quadrant: Quadrant, stored: bool) -> bool:
        """What a stored cell looks like in the current notation (tie-up and liftplan)."""
        if quadrant in (Quadrant.TIEUP, Quadrant.LIFTPLAN):
            notation = self._options.convention.filled_means
            if notation is not self._document.draft.loom.shed_type:
                return not stored
        return stored

    def _stored_value(self, cell: Cell) -> bool:
        area, r, c = cell
        grid = getattr(self._document.draft, EDITABLE_AREAS[area].value.lower())
        return bool(grid[r, c])

    def begin_stroke(self, cell: Cell, tool: Tool | None = None) -> None:
        """Start a stroke at ``cell`` (a click, or Space on the cell cursor)."""
        area = cell[0]
        tool = tool or self.tool
        if tool is Tool.PICK:
            self.pick_color(cell)
            return
        if tool is Tool.SELECT:
            self.begin_selection(cell)
            return
        if area in COLOR_BANDS:
            if tool is Tool.ERASE:
                self.message.emit(
                    self.tr("Thread colors are painted over: choose a color, then draw.")
                )
                return
            self._stroke_id += 1
            self._stroke = _Stroke(self._stroke_id, area, True, cell)
            self._apply(cell)
            return
        if self.drawing_mode:
            if area is Area.DRAWDOWN:
                current = bool(self._document.draft.drawing[cell[1], cell[2]])  # type: ignore[index]
                self._stroke_id += 1
                target = (not current) if tool is Tool.DRAW else False
                self._stroke = _Stroke(self._stroke_id, area, target, cell)
                self._apply(cell)
            elif area in EDITABLE_AREAS:
                self.message.emit(DRAWING_OWNS_GRIDS)
            return
        if area not in EDITABLE_AREAS:
            if area is Area.DRAWDOWN:
                self.message.emit(
                    self.tr(
                        "The drawdown follows from the threading and the treadling; edit "
                        "those to change it, or choose Draft > Draw Cloth to draw it."
                    )
                )
            return
        quadrant = EDITABLE_AREAS[area]
        shown = self._displayed(quadrant, self._stored_value(cell))
        target_shown = (not shown) if tool is Tool.DRAW else False
        self._stroke_id += 1
        self._stroke = _Stroke(self._stroke_id, area, target_shown, cell)
        self._apply(cell)

    def continue_stroke(self, cell: Cell) -> None:
        stroke = self._stroke
        if stroke is None or cell[0] is not stroke.area:
            return
        block = self._layout[stroke.area]
        start = block.to_display(stroke.last[1], stroke.last[2])
        end = block.to_display(cell[1], cell[2])
        for dr, dc in _line(start, end)[1:]:
            r, c = block.to_data(dr, dc)
            self._apply((stroke.area, r, c))
        stroke.last = cell

    def end_stroke(self) -> None:
        self._stroke = None
        self._document.end_merge()

    def _apply(self, cell: Cell) -> None:
        stroke = self._stroke
        assert stroke is not None
        area, r, c = cell
        draft = self._document.draft
        if area in COLOR_BANDS:
            self._paint_color(area, r, stroke.id)
            return
        if area is Area.DRAWDOWN:
            drawing = draft.drawing
            if drawing is None or bool(drawing[r, c]) == stroke.target_shown:
                return
            label = "Draw" if stroke.target_shown else "Erase"
            self._run(
                cell, PaintDrawing([(r, c)], stroke.target_shown, stroke=stroke.id, label=label)
            )
            return
        quadrant = EDITABLE_AREAS[area]
        if quadrant is Quadrant.THREADING:
            on_shaft = bool(draft.threading[r, c])
            if stroke.target_shown:
                if on_shaft and draft.threading[r].sum() == 1:
                    return
                cmd: SetThreadingShaft | PaintCells = SetThreadingShaft(
                    r, c, stroke=stroke.id, label="Thread"
                )
            else:
                if not on_shaft:
                    return
                cmd = SetThreadingShaft(r, None, stroke=stroke.id, label="Unthread")
        else:
            inverted = not self._displayed(quadrant, True)  # sinking notation on a rising loom
            stored = stroke.target_shown != inverted
            if bool(getattr(draft, quadrant.value.lower())[r, c]) == stored:
                return
            label = "Draw" if stroke.target_shown else "Erase"
            cmd = PaintCells(quadrant, [(r, c)], stored, stroke=stroke.id, label=label)
        self._run(cell, cmd)

    def _run(self, cell: Cell, cmd: Command) -> None:
        problems = self._document.execute(cmd)
        if problems:
            self.flash(cell)
            self.message.emit(problems[0].message)

    @property
    def drawing_mode(self) -> bool:
        """Draw cloth mode: the drawdown is drawn and the grids follow it (stage 11)."""
        return self._document.draft.drawing is not None

    # ------------------------------------------------------------ warnings

    @property
    def highlights(self) -> list[Highlight]:
        return list(self._highlights)

    def _highlight_bounds(self, highlights: list[Highlight]) -> QRegion:
        shapes = highlight_shapes(highlights, self._options, self._layout, origin=self.origin())
        region = QRegion()
        for r in shapes.bounds():
            region += r.adjusted(-2, -2, 2, 2).toAlignedRect()
        return region

    def set_highlights(self, highlights: list[Highlight]) -> None:
        """Soft warnings to mark on the canvas (repaints only what changes)."""
        if highlights == self._highlights:
            return
        region = self._highlight_bounds(self._highlights) + self._highlight_bounds(highlights)
        self._highlights = list(highlights)
        self.viewport().update(region.intersected(self.viewport().rect()))

    def reveal(self, highlight: Highlight) -> bool:
        """Scroll to a warning's cells and outline them briefly.

        Returns False if there is nothing to show.
        """
        area = QUADRANT_AREAS[highlight.quadrant]
        if area not in self._layout:
            return False
        rows, cols = highlight.rows, highlight.cols
        if not rows and not cols:
            return False
        self.ensure_visible((area, rows[0] if rows else 0, cols[0] if cols else 0))
        shapes = highlight_shapes([highlight], self._options, self._layout, origin=self.origin())
        if not shapes.rects:
            return False
        if self._pulse is not None:
            self._update_rects(self._pulse[0])
        self._pulse = (list(shapes.rects), 1.0)
        self._pulse_anim.stop()
        self._pulse_anim.start()
        self._update_rects(self._pulse[0])
        return True

    def _update_rects(self, rects: list[QRectF]) -> None:
        region = QRegion()
        for r in rects:
            region += r.adjusted(-4, -4, 4, 4).toAlignedRect()
        self.viewport().update(region.intersected(self.viewport().rect()))

    def _on_pulse_step(self, value: object) -> None:
        if self._pulse is None or not isinstance(value, float):
            return
        rects = self._pulse[0]
        self._pulse = (rects, value) if value > 0 else None
        self._update_rects(rects)

    # ------------------------------------------------------------ colors

    def color_at(self, cell: Cell) -> int | None:
        """Palette index shown at ``cell``: a band cell, or the visible thread in the drawdown."""
        area, r, c = cell
        d = self._document.draft
        if area is Area.WARP_COLORS and 0 <= r < d.num_ends:
            return int(d.warp_colors[r])
        if area is Area.WEFT_COLORS and 0 <= r < d.num_picks:
            return int(d.weft_colors[r])
        if area is Area.DRAWDOWN and 0 <= r < d.num_picks and 0 <= c < d.num_ends:
            warp_on_top = bool(self._document.drawdown()[r, c])
            return int(d.warp_colors[c] if warp_on_top else d.weft_colors[r])
        return None

    def pick_color(self, cell: Cell) -> bool:
        index = self.color_at(cell)
        if index is None:
            self.message.emit(self.tr("Pick a color from a thread or a color band."))
            return False
        self.current_color = index
        self.color_picked.emit(index)
        self.message.emit(self.tr("Current color: {0}").format(self._color_name(index)))
        return True

    def _color_name(self, index: int) -> str:
        palette = self._document.draft.palette
        if not 0 <= index < len(palette):
            return ""
        return palette[index].color.name or self.tr("Color {0}").format(index + 1)

    def _paint_color(self, area: Area, i: int, stroke: int) -> None:
        d = self._document.draft
        warp = area is Area.WARP_COLORS
        colors = d.warp_colors if warp else d.weft_colors
        if not 0 <= i < len(colors) or int(colors[i]) == self.current_color:
            return
        cmd: SetWarpColor | SetWeftColor
        if warp:
            cmd = SetWarpColor([i], self.current_color, stroke=stroke, label="Color warp")
        else:
            cmd = SetWeftColor([i], self.current_color, stroke=stroke, label="Color weft")
        problems = self._document.execute(cmd)
        if problems:
            self.flash((area, i, 0))
            self.message.emit(problems[0].message)
        self.show_color_tip(self.hover_cell)  # the color under the pointer changed

    def flash(self, cell: Cell) -> None:
        """Briefly mark a refused edit in the error color."""
        self._flash = (cell, 1.0)
        self._flash_anim.stop()
        self._flash_anim.start()
        self._update_cell(cell)

    def _on_flash_step(self, value: object) -> None:
        if self._flash is None or not isinstance(value, float):
            return
        cell = self._flash[0]
        self._flash = (cell, value) if value > 0 else None
        self._update_cell(cell)

    # ------------------------------------------------------------ selection

    def begin_selection(self, cell: Cell, *, extend: bool = False) -> None:
        """Start selecting at ``cell``; with ``extend``, grow the current selection."""
        area = cell[0]
        axis = Axis.ENDS if area in END_AREAS else Axis.PICKS if area in PICK_AREAS else None
        if axis is None:
            self.message.emit(
                self.tr(
                    "Select ends in the threading or warp colors, and picks in the "
                    "treadling or weft colors."
                )
            )
            return
        t = thread_of(cell, axis)
        assert t is not None
        if extend and self.selection is not None and self.selection[0] is axis:
            span = self.selection[1]
            anchor = span.start if t >= span.start else span.stop - 1
        else:
            anchor = t
        self._select_anchor = anchor
        self.set_selection((axis, Span(min(anchor, t), max(anchor, t) + 1)))

    def extend_selection(self, cell: Cell) -> None:
        if self._select_anchor is None or self.selection is None:
            return
        axis = self.selection[0]
        t = thread_of(cell, axis)
        if t is None:
            return
        a = self._select_anchor
        self.set_selection((axis, Span(min(a, t), max(a, t) + 1)))

    def set_selection(self, selection: tuple[Axis, Span] | None) -> None:
        if selection == self.selection:
            return
        self.selection = selection
        self._clamp_selection()
        self.viewport().update()
        self.selection_changed.emit()

    def _clamp_selection(self) -> None:
        if self.selection is None:
            return
        axis, span = self.selection
        d = self._document.draft
        n = d.num_ends if axis is Axis.ENDS else d.num_picks
        if span.start >= n:
            self.selection = None
        elif span.stop > n:
            self.selection = (axis, Span(span.start, n))

    def selection_rects(self) -> list[QRectF]:
        """The selection's band in each area along its axis, in viewport pixels."""
        if self.selection is None:
            return []
        axis, span = self.selection
        areas = (*(END_AREAS if axis is Axis.ENDS else PICK_AREAS), Area.DRAWDOWN)
        out: list[QRectF] = []
        for area in areas:
            if area not in self._layout:
                continue
            block = self._layout[area]
            if block.rows == 0 or block.cols == 0:
                continue

            def at(t: int, area: Area = area) -> tuple[int, int]:
                if area is Area.DRAWDOWN:
                    return (0, t) if axis is Axis.ENDS else (t, 0)
                return (t, 0)

            (r1, c1), (r2, c2) = (
                block.to_display(*at(span.start)),
                block.to_display(*at(span.stop - 1)),
            )
            if axis is Axis.ENDS:
                out.append(
                    self._display_rect(
                        block, 0, min(c1, c2), rows=block.rows, cols=abs(c2 - c1) + 1
                    )
                )
            else:
                out.append(
                    self._display_rect(
                        block, min(r1, r2), 0, rows=abs(r2 - r1) + 1, cols=block.cols
                    )
                )
        return out

    # ------------------------------------------------------------ mouse

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.MiddleButton:
            self._pan_from = event.position().toPoint()
            self.viewport().setCursor(Qt.CursorShape.ClosedHandCursor)
            return
        if event.button() != Qt.MouseButton.LeftButton:
            return
        cell = self.cell_at(event.position())
        if cell is None:
            return
        if self.tool is Tool.SELECT:
            extend = bool(event.modifiers() & Qt.KeyboardModifier.ShiftModifier)
            self.begin_selection(cell, extend=extend)
            return
        if cell[0] in self.editable_areas():
            self._move_cursor_to(cell)
        self.begin_stroke(cell)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        pos = event.position()
        if self._pan_from is not None:
            delta = pos.toPoint() - self._pan_from
            self._pan_from = pos.toPoint()
            h, v = self.horizontalScrollBar(), self.verticalScrollBar()
            h.setValue(h.value() - delta.x())
            v.setValue(v.value() - delta.y())
            return
        cell = self.cell_at(pos)
        self._set_hover(cell)
        if self._select_anchor is not None and cell is not None:
            self.extend_selection(cell)
        if self._stroke is not None and cell is not None:
            self.continue_stroke(cell)
            if cell[0] is self._stroke.area:
                self._move_cursor_to(cell, scroll=False)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.MiddleButton and self._pan_from is not None:
            self._pan_from = None
            self.viewport().unsetCursor()
            return
        if event.button() == Qt.MouseButton.LeftButton and self._stroke is not None:
            self.end_stroke()
        if event.button() == Qt.MouseButton.LeftButton:
            self._select_anchor = None

    def leaveEvent(self, event: object) -> None:  # noqa: N802
        self._set_hover(None)

    def _set_hover(self, cell: Cell | None) -> None:
        if cell == self.hover_cell:
            return
        old, self.hover_cell = self.hover_cell, cell
        self._update_cell(old)
        self._update_cell(cell)
        self.hover_changed.emit(self.describe(cell) if cell else "")
        self.show_color_tip(cell)

    def show_color_tip(self, cell: Cell | None) -> None:
        """A tooltip by the pointer naming the color: on the color bands, and in the
        drawdown while the eyedropper is chosen."""
        shows = cell is not None and (
            cell[0] in COLOR_BANDS or (self.tool is Tool.PICK and cell[0] is Area.DRAWDOWN)
        )
        if cell is None or not shows:
            if self.color_tip:
                self.color_tip = ""
                QToolTip.hideText()
            return
        index = self.color_at(cell)
        name = self._color_name(index) if index is not None else ""
        if cell[0] is Area.DRAWDOWN:
            self.color_tip = self.tr("{0}: {1} on top").format(self.describe(cell), name)
        else:
            self.color_tip = self.describe(cell)
        rect = self.cell_rect(cell)
        anchor = self.viewport().mapToGlobal(rect.bottomRight().toPoint())
        QToolTip.showText(anchor, self.color_tip, self.viewport(), rect.toAlignedRect())

    def describe(self, cell: Cell) -> str:
        """Status bar text for a cell, 1-based: "End 12, Pick 30"."""
        area, r, c = cell
        a, b = r + 1, c + 1
        if area is Area.THREADING:
            return self.tr("End {0}, Shaft {1}").format(a, b)
        if area is Area.TIEUP:
            return self.tr("Treadle {0}, Shaft {1}").format(a, b)
        if area is Area.TREADLING:
            return self.tr("Pick {0}, Treadle {1}").format(a, b)
        if area is Area.LIFTPLAN:
            return self.tr("Pick {0}, Shaft {1}").format(a, b)
        if area is Area.DRAWDOWN:
            return self.tr("End {0}, Pick {1}").format(b, a)
        if area in COLOR_BANDS:
            word = self.tr("End {0}, {1}") if area is Area.WARP_COLORS else self.tr("Pick {0}, {1}")
            return word.format(a, self._color_name(self.color_at(cell) or 0))
        if area is Area.END_NUMBERS:
            return self.tr("End {0}").format(a)
        if area is Area.PICK_NUMBERS:
            return self.tr("Pick {0}").format(a)
        if area is Area.SHAFT_NUMBERS:
            return self.tr("Shaft {0}").format(a)
        return ""

    # ------------------------------------------------------------ keyboard

    def editable_areas(self) -> list[Area]:
        """Areas the cell cursor visits with Tab, in order. The color bands come last, so
        thread colors can be painted from the keyboard too (DECISIONS 2026-12-14)."""
        areas = [Area.DRAWDOWN] if self.drawing_mode else list(EDITABLE_AREAS)
        areas += COLOR_BANDS
        return [a for a in areas if a in self._layout and self._block_size(a) > 0]

    def _block_size(self, area: Area) -> int:
        block = self._layout[area]
        return block.rows * block.cols

    def _move_cursor_to(self, cell: Cell | None, *, scroll: bool = True) -> None:
        old, self.cursor_cell = self.cursor_cell, cell
        self._update_cell(old)
        self._update_cell(cell)
        if cell is not None:
            if scroll:
                self.ensure_visible(cell)
            self.hover_changed.emit(self.describe(cell))

    def ensure_visible(self, cell: Cell) -> None:
        rect = self.cell_rect(cell)
        view = QRectF(self.viewport().rect()).adjusted(8, 8, -8, -8)
        h, v = self.horizontalScrollBar(), self.verticalScrollBar()
        if rect.left() < view.left():
            h.setValue(h.value() - math.ceil(view.left() - rect.left()))
        elif rect.right() > view.right():
            h.setValue(h.value() + math.ceil(rect.right() - view.right()))
        if rect.top() < view.top():
            v.setValue(v.value() - math.ceil(view.top() - rect.top()))
        elif rect.bottom() > view.bottom():
            v.setValue(v.value() + math.ceil(rect.bottom() - view.bottom()))

    def _first_cell(self, area: Area) -> Cell:
        r, c = self._layout[area].to_data(0, 0)
        return area, r, c

    def keyPressEvent(self, event: QKeyEvent) -> None:  # noqa: N802
        key = event.key()
        if self.selection is not None:
            if key == Qt.Key.Key_Escape:
                self.set_selection(None)
                return
            if key in (Qt.Key.Key_Delete, Qt.Key.Key_Backspace) and self.tool is Tool.SELECT:
                self.delete_selection_requested.emit()
                return
        areas = self.editable_areas()
        if not areas:
            super().keyPressEvent(event)
            return
        moves = {
            Qt.Key.Key_Left: (0, -1),
            Qt.Key.Key_Right: (0, 1),
            Qt.Key.Key_Up: (-1, 0),
            Qt.Key.Key_Down: (1, 0),
        }
        cell = self.cursor_cell if self.cursor_cell and self._valid(self.cursor_cell) else None
        if key in moves:
            if cell is None:
                self._move_cursor_to(self._first_cell(areas[0]))
            else:
                block = self._layout[cell[0]]
                dr, dc = block.to_display(cell[1], cell[2])
                mr, mc = moves[Qt.Key(key)]
                dr = min(block.rows - 1, max(0, dr + mr))
                dc = min(block.cols - 1, max(0, dc + mc))
                r, c = block.to_data(dr, dc)
                self._move_cursor_to((cell[0], r, c))
            return
        if key in (Qt.Key.Key_Tab, Qt.Key.Key_Backtab):
            step = -1 if key == Qt.Key.Key_Backtab else 1
            if cell is None or cell[0] not in areas:
                nxt = areas[0]
            else:
                nxt = areas[(areas.index(cell[0]) + step) % len(areas)]
            self._move_cursor_to(self._first_cell(nxt))
            return
        if key in (Qt.Key.Key_Space, Qt.Key.Key_Return, Qt.Key.Key_Enter) and cell is not None:
            self.begin_stroke(cell)
            self.end_stroke()
            return
        if key in (Qt.Key.Key_Delete, Qt.Key.Key_Backspace) and cell is not None:
            self.begin_stroke(cell, Tool.ERASE)
            self.end_stroke()
            return
        if key == Qt.Key.Key_Escape and cell is not None:
            self._move_cursor_to(None)
            return
        super().keyPressEvent(event)

    def focusNextPrevChild(self, next: bool) -> bool:  # noqa: N802 (Qt API)
        return False  # Tab moves between grids inside the canvas

    def focusInEvent(self, event: object) -> None:  # noqa: N802
        super().focusInEvent(event)  # type: ignore[arg-type]
        self._update_cell(self.cursor_cell)

    def focusOutEvent(self, event: object) -> None:  # noqa: N802
        super().focusOutEvent(event)  # type: ignore[arg-type]
        self._update_cell(self.cursor_cell)


@dataclasses.dataclass
class _Stroke:
    id: int
    area: Area
    target_shown: bool  # the value the cells should show when the stroke is done
    last: Cell


def _line(a: tuple[int, int], b: tuple[int, int]) -> list[tuple[int, int]]:
    """Cells on a straight line from ``a`` to ``b`` inclusive (Bresenham), so fast
    drags leave no gaps."""
    (r0, c0), (r1, c1) = a, b
    cells = []
    dr, dc = abs(r1 - r0), abs(c1 - c0)
    sr, sc = (1 if r1 > r0 else -1), (1 if c1 > c0 else -1)
    err = dc - dr
    r, c = r0, c0
    while True:
        cells.append((r, c))
        if (r, c) == (r1, c1):
            break
        e2 = 2 * err
        if e2 > -dr:
            err -= dr
            c += sc
        if e2 < dc:
            err += dc
            r += sr
    return cells


def _rects(region: QRegion) -> list[QRect]:
    return [QRect(r) for r in region]  # type: ignore[attr-defined]
