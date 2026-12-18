"""All grid drawing (SPEC section 10), as functions of (draft, theme, options, viewport).

The canvas (stage 6) and the snapshot tests share ``paint_draft``; offscreen
images come from ``render_image``. Geometry comes from ``ui/layout.py``.
"""

from __future__ import annotations

import dataclasses
import math
from dataclasses import dataclass
from enum import Enum

import numpy as np
from numpy.typing import NDArray
from PySide6.QtCore import QBuffer, QIODevice, QPointF, QRectF, Qt
from PySide6.QtGui import (
    QBrush,
    QColor,
    QFont,
    QFontMetricsF,
    QImage,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPolygonF,
)

from thrums.app.highlights import Highlight
from thrums.convention import DEFAULT, Convention
from thrums.core.drawdown import compute_drawdown
from thrums.core.fabric import thread_cover
from thrums.core.model import BoolGrid, ControlMode, Draft, Quadrant, ShedType
from thrums.textview import describe_loom
from thrums.ui.assets import ensure_app, font, paper_grain_pixmap, qcolor
from thrums.ui.layout import (
    MARGIN,
    QUADRANT_AREAS,
    Area,
    Block,
    Layout,
    cloth_layout,
    compute_layout,
)
from thrums.ui.theme import LIGHT, Theme, mix, relative_luminance


class CellStyle(Enum):
    INK = "ink"  # inset square with softly rounded corners, as if inked by hand
    DOT = "dot"  # centered filled circle
    NUMERAL = "numeral"  # the shaft (or treadle) number in the cell
    MARK = "mark"  # a short diagonal stroke


class DrawdownMode(Enum):
    INK = "ink"  # interlacement in ink on paper
    COLOR = "color"  # warp and weft colors, cells abutting like cloth
    THREAD = "thread"  # each cell a short shaded thread segment, over and under
    FABRIC = "fabric"  # threads at their yarns' widths for the sett, with gaps (stage 17)


@dataclass(frozen=True)
class RenderOptions:
    convention: Convention = DEFAULT
    cell: float = 16.0  # logical pixels per cell
    strong_every: int = 4  # a stronger rule every N cells (SPEC 15: 4 or 8, configurable)
    threading_style: CellStyle = CellStyle.INK
    tieup_style: CellStyle = CellStyle.INK
    treadling_style: CellStyle = CellStyle.INK  # also used for the liftplan
    drawdown: DrawdownMode = DrawdownMode.INK
    numbers: bool = True
    colors: bool = True
    grain: bool = True
    header: bool = False  # title and loom line above the draft
    background: bool = True  # paint paper behind the draft (the canvas paints its own)
    cloth_only: bool = False  # the drawdown alone, without grids, colors or numbers
    vector: bool = False  # cloth and rules as shapes, for SVG and PDF (no blend modes)
    notation: bool = False  # a line below the drawing when filled squares mean the other
    # motion from the loom's shed (exports and `thrums render`; the canvas has its own label)


# Proportions from SPEC section 10.
INK_INSET = 0.12
INK_RADIUS = 0.15
DOT_DIAMETER = 0.56
MARK_INSET = 0.24
MARK_WIDTH = 0.13
NUMERAL_SIZE = 0.66
SWATCH_ACROSS = 0.62  # yarn swatch thickness, as a fraction of a cell
SWATCH_ALONG = 0.92
MIN_CELL_FOR_NUMBERS = 9.0  # below this, numbers would be unreadable
MIN_CELL_FOR_CLOTH_RULES = 12.0  # color drawdowns show hairlines only when zoomed in
HEADER_HEIGHT = 64.0
NOTATION_HEIGHT = 30.0  # the notation line's band, below the drawing
MIN_THREAD_PIXELS = 4  # below this many device pixels per cell, thread mode draws flat cloth
MAX_THREAD_PIXELS = 96
THREAD_WIDTH = 0.84  # of a cell; the crossing thread shows in the gap
THREAD_EDGE_SHADE = 0.42  # darkening at a thread's edges (rounded look)
THREAD_END_SHADE = 0.14  # darkening toward the ends of each segment
THREAD_GAP_SHADE = 0.55  # brightness of the thread beneath, seen in the gap


def _thread_profiles(k: int) -> tuple[NDArray[np.float32], NDArray[np.float32], NDArray[np.bool_]]:
    """Per-pixel factors across one cell: (shade across a thread, shade along it, on thread)."""
    t = (np.arange(k, dtype=np.float32) + 0.5) / k - 0.5  # -0.5 .. 0.5
    half = THREAD_WIDTH / 2
    on = np.abs(t) <= half
    across = 1 - THREAD_EDGE_SHADE * np.clip(np.abs(t) / half, 0, 1) ** 2
    along = 1 - THREAD_END_SHADE * (2 * np.abs(t)) ** 4
    return across.astype(np.float32), along.astype(np.float32), on


def _width_profiles(
    widths: NDArray[np.float32], k: int
) -> tuple[NDArray[np.float32], NDArray[np.bool_]]:
    """Shade across and on-thread masks (n, k) for threads of the given widths."""
    t = (np.arange(k, dtype=np.float32) + 0.5) / k - 0.5
    half = widths[:, None] / 2
    on = np.abs(t)[None, :] <= half
    across = 1 - THREAD_EDGE_SHADE * np.clip(np.abs(t)[None, :] / half, 0, 1) ** 2
    return across.astype(np.float32), on


def fabric_pixels(
    part: BoolGrid,
    warp: NDArray[np.float32],
    weft: NDArray[np.float32],
    k: int,
    warp_width: NDArray[np.float32],
    weft_width: NDArray[np.float32],
    warp_sized: NDArray[np.bool_] | None = None,
    weft_sized: NDArray[np.bool_] | None = None,
) -> NDArray[np.uint32]:
    """Like ``thread_pixels``, but each end and pick has its own width (a fraction of its
    cell), and where neither thread covers a pixel it is transparent, so whatever is behind
    the cloth (the canvas paper, its grain) shows through the holes.

    A thread whose width is a guess (``*_sized`` False) fills its whole space beneath the
    other thread, as in the thread drawdown, so guesses never open holes.
    """
    h, w = part.shape
    _, along, _ = _thread_profiles(k)
    wa, won = _width_profiles(warp_width, k)  # (w, k) across x
    fa, fon = _width_profiles(weft_width, k)  # (h, k) across y
    # Beneath the top thread, a guessed width fills the cell (no hole).
    wbelow = won.copy()
    fbelow = fon.copy()
    if warp_sized is not None:
        wbelow[~warp_sized] = True
    if weft_sized is not None:
        fbelow[~weft_sized] = True
    top_warp = part[:, None, :, None]  # (h, 1, w, 1)
    # Warp at pixel (y, x) of cell (r, c): across x from wa[c], along y.
    warp_shade = along[None, :, None, None] * wa[None, None, :, :]  # (1, k, w, k)
    warp_on = np.broadcast_to(won[None, None, :, :], (1, k, w, k))
    weft_shade = fa[:, :, None, None] * along[None, None, None, :]  # (h, k, 1, k)
    weft_on = np.broadcast_to(fon[:, :, None, None], (h, k, 1, k))
    wc = warp[None, None, :, None, :]
    fc = weft[:, None, None, None, :]
    warp_below = np.broadcast_to(wbelow[None, None, :, :], (1, k, w, k))
    weft_below = np.broadcast_to(fbelow[:, :, None, None], (h, k, 1, k))
    top_on = np.where(top_warp, warp_on, weft_on)
    under_on = np.where(top_warp, weft_below, warp_below)
    top = np.where(top_warp[..., None], wc * warp_shade[..., None], fc * weft_shade[..., None])
    under = np.where(top_warp[..., None], fc, wc) * THREAD_GAP_SHADE
    color = np.where(top_on[..., None], top, under)  # (h, k, w, k, 3)
    c = np.clip(color, 0, 255).astype(np.uint32).reshape(h * k, w * k, 3)
    covered = (top_on | under_on).reshape(h * k, w * k)
    out: NDArray[np.uint32] = np.where(
        covered,
        np.uint32(0xFF000000) | (c[..., 0] << 16) | (c[..., 1] << 8) | c[..., 2],
        np.uint32(0),  # transparent (premultiplied)
    ).astype(np.uint32)
    return out


def thread_pixels(
    part: BoolGrid, warp: NDArray[np.float32], weft: NDArray[np.float32], k: int
) -> NDArray[np.uint32]:
    """ARGB pixels (h*k, w*k) for a drawdown window drawn as threads.

    ``part`` is warp-on-top per cell (h, w); ``warp`` (w, 3) and ``weft`` (h, 3)
    are RGB colors 0-255. A warp-on-top cell shows a vertical segment shaded
    across its width, with the weft in shadow at its sides; a weft-on-top cell
    the same, turned.
    """
    h, w = part.shape
    across, along, on = _thread_profiles(k)
    top_warp = part[:, None, :, None]  # (h, 1, w, 1) broadcast over pixel rows/cols
    # Pixel (y, x) inside a cell: warp segments vary with x across, y along; weft the reverse.
    warp_shade = along[:, None] * across[None, :]  # (k, k): rows y, cols x
    weft_shade = across[:, None] * along[None, :]
    warp_on = np.broadcast_to(on[None, :], (k, k))
    weft_on = np.broadcast_to(on[:, None], (k, k))
    wc = warp[None, None, :, None, :]  # (1, 1, w, 1, 3)
    fc = weft[:, None, None, None, :]  # (h, 1, 1, 1, 3)
    shade = np.where(top_warp, warp_shade[None, :, None, :], weft_shade[None, :, None, :])
    on_top = np.where(top_warp, warp_on[None, :, None, :], weft_on[None, :, None, :])
    top = np.where(top_warp[..., None], wc, fc)
    under = np.where(top_warp[..., None], fc, wc)
    color = np.where(
        on_top[..., None], top * shade[..., None], under * THREAD_GAP_SHADE
    )  # (h, k, w, k, 3)
    c = np.clip(color, 0, 255).astype(np.uint32).reshape(h * k, w * k, 3)
    out: NDArray[np.uint32] = (
        np.uint32(0xFF000000) | (c[..., 0] << 16) | (c[..., 1] << 8) | c[..., 2]
    ).astype(np.uint32)
    return out


def layout_for(draft: Draft, options: RenderOptions) -> Layout:
    if options.cloth_only:
        return cloth_layout(draft, options.convention)
    return compute_layout(draft, options.convention, numbers=options.numbers, colors=options.colors)


def image_size(draft: Draft, options: RenderOptions, theme: Theme = LIGHT) -> tuple[int, int]:
    """Logical size of a full render (wide enough for the header text, if shown)."""
    layout = layout_for(draft, options)
    width = layout.width * options.cell
    height = layout.height * options.cell
    if options.header:
        height += HEADER_HEIGHT
    margin = MARGIN * options.cell
    texts: list[tuple[QFont, str]] = []
    if options.header:
        title, detail = _header_text(draft)
        texts += [(_title_font(theme), title), (_detail_font(theme), detail)]
    note = notation_line(draft, options)
    if note is not None:
        height += NOTATION_HEIGHT
        texts.append((_notation_font(theme), note))
    for f, text in texts:
        width = max(width, 2 * margin + QFontMetricsF(f).horizontalAdvance(text))
    return math.ceil(width), math.ceil(height)


def notation_line(draft: Draft, options: RenderOptions) -> str | None:
    """ "Filled tie-up squares: shafts that rise", below the drawing, when the layout's
    filled squares mean the other motion from the loom's shed, so nobody ties up the loom
    from a picture with the wrong shafts (DECISIONS 2026-12-15). None when they agree, or
    for the cloth alone."""
    notation = options.convention.filled_means
    if not options.notation or options.cloth_only or notation is draft.loom.shed_type:
        return None
    grid = "tie-up" if draft.control_mode is ControlMode.TREADLE else "liftplan"
    motion = "rise" if notation is ShedType.RISING else "sink"
    return f"Filled {grid} squares: shafts that {motion}"


def render_image(
    draft: Draft,
    theme: Theme = LIGHT,
    options: RenderOptions | None = None,
    dpr: float = 1.0,
) -> QImage:
    """The whole draft as an image, ``dpr`` device pixels per logical pixel."""
    ensure_app()
    options = options or RenderOptions()
    width, height = image_size(draft, options, theme)
    image = QImage(
        round(width * dpr), round(height * dpr), QImage.Format.Format_ARGB32_Premultiplied
    )
    image.setDevicePixelRatio(dpr)
    image.fill(qcolor(theme.colors.paper))
    painter = QPainter(image)
    try:
        paint_page(painter, draft, theme, options, dpr=dpr)
    finally:
        painter.end()
    return image


def paint_page(
    painter: QPainter, draft: Draft, theme: Theme, options: RenderOptions, *, dpr: float = 1.0
) -> None:
    """The draft with its header (if any), filling ``image_size`` from (0, 0)."""
    if options.background:
        width, height = image_size(draft, options, theme)
        painter.fillRect(QRectF(0, 0, width, height), qcolor(theme.colors.paper))
    origin = QPointF(0, HEADER_HEIGHT if options.header else 0.0)
    paint_draft(painter, draft, theme, options, origin=origin, dpr=dpr)
    if options.header:
        _paint_header(painter, draft, theme, options)
    note = notation_line(draft, options)
    if note is not None:
        painter.save()
        painter.setPen(qcolor(theme.colors.ink))
        painter.setFont(_notation_font(theme))
        _, height = image_size(draft, options, theme)
        painter.drawText(QPointF(MARGIN * options.cell, height - 12), note)
        painter.restore()


def png_bytes(image: QImage) -> bytes:
    """Encode ``image`` as PNG."""
    buffer = QBuffer()
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    # The stubs say bytes, but PySide6 6.12 accepts only str here at runtime.
    if not image.save(buffer, "PNG"):  # type: ignore[call-overload]
        raise RuntimeError("could not encode the image as PNG")
    return bytes(buffer.data().data())


def paint_draft(
    painter: QPainter,
    draft: Draft,
    theme: Theme,
    options: RenderOptions,
    *,
    origin: QPointF | None = None,
    dpr: float = 1.0,
    layout: Layout | None = None,
    drawdown: BoolGrid | None = None,
) -> None:
    """Paint the draft with its top-left corner at ``origin`` (logical pixels).

    Respects the painter's clip: only cells inside it are drawn, so a canvas can
    repaint a small part of a large draft quickly. ``drawdown`` may pass a cached
    drawdown (it must match ``draft``).
    """
    layout = layout or layout_for(draft, options)
    p = _Painter(painter, theme, options, layout, origin or QPointF(0, 0), dpr)
    p.paint(draft, drawdown)


# ---------------------------------------------------------------- internals


class _Painter:
    def __init__(
        self,
        painter: QPainter,
        theme: Theme,
        options: RenderOptions,
        layout: Layout,
        origin: QPointF,
        dpr: float,
    ) -> None:
        self.qp = painter
        self.theme = theme
        self.c = theme.colors
        self.opt = options
        self.layout = layout
        self.origin = origin
        self.dpr = dpr
        self.cell = options.cell
        self.clip: QRectF | None = painter.clipBoundingRect() if painter.hasClipping() else None

    # ------------------------------------------------------------ geometry

    def snap(self, v: float) -> float:
        """Round a logical coordinate to the device pixel grid."""
        return round(v * self.dpr) / self.dpr

    def block_origin(self, block: Block) -> QPointF:
        return QPointF(
            self.snap(self.origin.x() + block.x * self.cell),
            self.snap(self.origin.y() + block.y * self.cell),
        )

    def block_rect(self, block: Block) -> QRectF:
        o = self.block_origin(block)
        return QRectF(o.x(), o.y(), block.cols * self.cell, block.rows * self.cell)

    def cell_rect(self, block: Block, r: int, c: int) -> QRectF:
        """Rectangle of data cell ``(r, c)`` of ``block``."""
        dr, dc = block.to_display(r, c)
        o = self.block_origin(block)
        return QRectF(o.x() + dc * self.cell, o.y() + dr * self.cell, self.cell, self.cell)

    def display_window(self, block: Block) -> tuple[int, int, int, int] | None:
        """Displayed rows ``[r0, r1)`` and columns ``[c0, c1)`` of ``block`` inside the clip.

        None when the block is entirely outside it. One extra cell on each side
        covers marks and rules that reach just past their cell.
        """
        if block.rows == 0 or block.cols == 0:
            return None
        if self.clip is None:
            return 0, block.rows, 0, block.cols
        o = self.block_origin(block)
        s = self.cell
        c0 = max(0, math.floor((self.clip.left() - o.x()) / s) - 1)
        c1 = min(block.cols, math.ceil((self.clip.right() - o.x()) / s) + 1)
        r0 = max(0, math.floor((self.clip.top() - o.y()) / s) - 1)
        r1 = min(block.rows, math.ceil((self.clip.bottom() - o.y()) / s) + 1)
        if r0 >= r1 or c0 >= c1:
            return None
        return r0, r1, c0, c1

    @staticmethod
    def data_window(block: Block, win: tuple[int, int, int, int]) -> tuple[int, int, int, int]:
        """The data rows ``[r0, r1)`` and columns ``[c0, c1)`` shown in a display window."""
        dr0, dr1, dc0, dc1 = win
        if block.flip_rows:
            dr0, dr1 = block.rows - dr1, block.rows - dr0
        if block.flip_cols:
            dc0, dc1 = block.cols - dc1, block.cols - dc0
        if block.transposed:
            return dc0, dc1, dr0, dr1
        return dr0, dr1, dc0, dc1

    def band_range(self, block: Block) -> range:
        """Visible data indices of a one-dimensional band (colors, numbers)."""
        win = self.display_window(block)
        if win is None:
            return range(0)
        r0, r1, _, _ = self.data_window(block, win)
        return range(r0, r1)

    # ------------------------------------------------------------ painting

    def paint(self, draft: Draft, drawdown: BoolGrid | None = None) -> None:
        qp = self.qp
        qp.save()
        qp.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        qp.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        if self.opt.background:
            self.paper()
        blocks = self.layout.blocks
        if Area.THREADING not in blocks:  # cloth only
            self.drawdown(draft, blocks[Area.DRAWDOWN], drawdown)
            qp.restore()
            return
        treadle = draft.control_mode is ControlMode.TREADLE
        shed = draft.loom.shed_type
        cv = self.opt.convention

        self.grid_cells(blocks[Area.THREADING], draft.threading, self.opt.threading_style)
        if treadle:
            tieup = cv.displayed_selection(draft.tieup, shed)
            self.grid_cells(blocks[Area.TIEUP], tieup, self.opt.tieup_style)
            self.grid_cells(blocks[Area.TREADLING], draft.treadling, self.opt.treadling_style)
        else:
            liftplan = cv.displayed_selection(draft.liftplan, shed)
            self.grid_cells(blocks[Area.LIFTPLAN], liftplan, self.opt.treadling_style)
        self.drawdown(draft, blocks[Area.DRAWDOWN], drawdown)
        if Area.WARP_COLORS in blocks:
            self.swatches(draft, blocks[Area.WARP_COLORS], vertical=True)
            self.swatches(draft, blocks[Area.WEFT_COLORS], vertical=False)
        if Area.SHAFT_NUMBERS in blocks and self.cell >= MIN_CELL_FOR_NUMBERS:
            self.numbers(draft)
        qp.restore()

    def paper(self) -> None:
        qp = self.qp
        rect = QRectF(
            self.origin.x(),
            self.origin.y(),
            self.layout.width * self.cell,
            self.layout.height * self.cell,
        )
        qp.fillRect(rect, qcolor(self.c.paper))
        if self.opt.grain and self.theme.grain_opacity > 0:
            qp.save()
            qp.setCompositionMode(QPainter.CompositionMode.CompositionMode_SoftLight)
            qp.setOpacity(self.theme.grain_opacity)
            qp.drawTiledPixmap(rect, paper_grain_pixmap(), self.origin * -1)
            qp.restore()

    def rules(
        self,
        block: Block,
        *,
        color_alpha: float = 1.0,
        base: str | None = None,
        colors: tuple[str, str] | None = None,
        mode: QPainter.CompositionMode | None = None,
    ) -> None:
        """Fine rules on every cell boundary, stronger every N cells counted from cell 1.

        Rules are drawn as device-pixel-aligned filled rectangles so they stay
        crisp at any zoom: fine rules are one device pixel, strong rules one
        logical pixel.
        """
        win = self.display_window(block)
        if win is None:
            return
        r0, r1, c0, c1 = win
        qp = self.qp
        qp.save()
        qp.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        rect = self.block_rect(block)
        k = self.opt.strong_every
        fine_hex, strong_hex = colors or (
            base or self.c.rule_fine,
            base or self.c.rule_strong,
        )
        fine = qcolor(fine_hex, color_alpha)
        strong = qcolor(strong_hex, color_alpha)
        if mode is not None:
            qp.setCompositionMode(mode)
        thin = 1 / self.dpr
        thick = max(thin, self.snap(1.0))

        def line(pos: float, vertical: bool, is_strong: bool) -> None:
            w = thick if is_strong else thin
            w_dev = max(1, round(w * self.dpr))
            start = (round(pos * self.dpr) - w_dev // 2) / self.dpr  # centered, pixel-aligned
            if vertical:
                r = QRectF(start, rect.top(), w, rect.height() + thin)
            else:
                r = QRectF(rect.left(), start, rect.width() + thin, w)
            qp.fillRect(r, strong if is_strong else fine)

        # Fine first, so strong rules sit on top where they cross.
        for strong_pass in (False, True):
            for i in range(c0, c1 + 1):
                n = block.data_boundary_col(i)
                is_strong = k > 0 and n % k == 0 and 0 < n < block.cols
                if is_strong == strong_pass:
                    line(rect.left() + i * self.cell, True, is_strong)
            for i in range(r0, r1 + 1):
                n = block.data_boundary_row(i)
                is_strong = k > 0 and n % k == 0 and 0 < n < block.rows
                if is_strong == strong_pass:
                    line(rect.top() + i * self.cell, False, is_strong)
        qp.restore()

    def grid_cells(self, block: Block, grid: BoolGrid, style: CellStyle) -> None:
        self.rules(block)
        win = self.display_window(block)
        if win is None:
            return
        r0, r1, c0, c1 = self.data_window(block, win)
        qp = self.qp
        ink = qcolor(self.c.ink)
        qp.save()
        clip = qp.clipBoundingRect() if qp.hasClipping() else None
        s = self.cell
        if style is CellStyle.MARK:
            pen = QPen(ink, max(1.0, s * MARK_WIDTH))
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            qp.setPen(pen)
            qp.setBrush(Qt.BrushStyle.NoBrush)
        elif style is CellStyle.NUMERAL:
            qp.setFont(font(self.theme.fonts.numerals, s * NUMERAL_SIZE, QFont.Weight.Medium))
            qp.setPen(ink)
        else:
            qp.setPen(Qt.PenStyle.NoPen)
            qp.setBrush(ink)
        offset = np.array([r0, c0])
        for r, c in np.argwhere(grid[r0:r1, c0:c1]) + offset:
            rect = self.cell_rect(block, int(r), int(c))
            if clip is not None and not clip.intersects(rect):
                continue
            if style is CellStyle.INK:
                inner = rect.adjusted(s * INK_INSET, s * INK_INSET, -s * INK_INSET, -s * INK_INSET)
                radius = s * INK_RADIUS
                qp.drawRoundedRect(inner, radius, radius)
            elif style is CellStyle.DOT:
                d = s * DOT_DIAMETER
                qp.drawEllipse(rect.center(), d / 2, d / 2)
            elif style is CellStyle.MARK:
                m = s * MARK_INSET
                qp.drawLine(
                    QPointF(rect.left() + m, rect.bottom() - m),
                    QPointF(rect.right() - m, rect.top() + m),
                )
            else:
                qp.drawText(rect, Qt.AlignmentFlag.AlignCenter, str(int(c) + 1))
        qp.restore()

    def drawdown(self, draft: Draft, block: Block, dd: BoolGrid | None = None) -> None:
        """The cloth: one image pixel per cell, scaled up without smoothing.

        Only the part inside the clip is built, so large drafts stay fast.
        """
        win = self.display_window(block)
        if win is None:
            return
        r0, r1, c0, c1 = self.data_window(block, win)
        if dd is None:
            dd = compute_drawdown(draft)
        part = dd[r0:r1, c0:c1]
        k = round(self.cell * self.dpr)
        if self.opt.drawdown in (DrawdownMode.THREAD, DrawdownMode.FABRIC) and (
            k >= MIN_THREAD_PIXELS
        ):
            self.thread_drawdown(draft, block, part, win, (r0, c0), min(k, MAX_THREAD_PIXELS))
            self.cloth_edge(block)
            return
        if self.opt.vector:
            self.vector_drawdown(draft, block, part, win, (r0, c0))
            return
        if self.opt.drawdown is DrawdownMode.INK:
            cloth = self.ink_cloth()
            self.cloth_paper(block, win, cloth)
            self.rules(block, colors=(cloth.colors.rule_fine, cloth.colors.rule_strong))
            ink = _argb(cloth.colors.ink)
            pixels = np.where(part, ink, np.uint32(0)).astype(np.uint32)
        else:
            # Same as color_drawdown, for the visible part only.
            idx = np.where(part, draft.warp_colors[None, c0:c1], draft.weft_colors[r0:r1, None])
            lut = np.array(
                [_argb(_hex(e.color.r, e.color.g, e.color.b)) for e in draft.palette],
                dtype=np.uint32,
            )
            pixels = lut[idx]
        if block.flip_rows:
            pixels = pixels[::-1]
        if block.flip_cols:
            pixels = pixels[:, ::-1]
        image = _image_from_argb(pixels)
        dr0, dr1, dc0, dc1 = win
        o = self.block_origin(block)
        s = self.cell
        target = QRectF(o.x() + dc0 * s, o.y() + dr0 * s, (dc1 - dc0) * s, (dr1 - dr0) * s)
        qp = self.qp
        qp.save()
        qp.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, False)
        qp.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        qp.drawImage(target, image)
        qp.restore()
        if self.opt.drawdown is DrawdownMode.INK:
            self.ink_rules(block, self.ink_cloth())
        else:
            if self.cell >= MIN_CELL_FOR_CLOTH_RULES:
                # Paper-colored hairlines show on cloth that contrasts with the paper ...
                self.rules(block, color_alpha=0.22, base=self.c.paper)
                # ... and the usual grid rules show on cloth close to the paper color
                # (a light weft on linen paper), without touching contrasting cells.
                self.rules(block, mode=self._toward_ink_mode())
            self.cloth_edge(block)

    def vector_drawdown(
        self,
        draft: Draft,
        block: Block,
        part: BoolGrid,
        win: tuple[int, int, int, int],
        start: tuple[int, int],
    ) -> None:
        """The cloth as filled shapes, for SVG and PDF.

        Paints what ``drawdown`` paints, but the rules over the cloth get their
        composited color worked out here, cell by cell, instead of through a
        blend mode (SVG and PDF output ignores blend modes and clip paths).
        """
        r0, c0 = start
        h, w = part.shape
        ink_theme = self.ink_cloth()
        if self.opt.drawdown is DrawdownMode.INK:
            key = part.astype(np.int64)  # 1: ink
            fills = {1: ink_theme.colors.ink}
        else:
            key = np.where(
                part, draft.warp_colors[None, c0 : c0 + w], draft.weft_colors[r0 : r0 + h, None]
            ).astype(np.int64)
            fills = {int(u): _hex(*_rgb_of(draft, int(u))) for u in np.unique(key) if key.size}
        if block.flip_rows:
            key = key[::-1]
        if block.flip_cols:
            key = key[:, ::-1]
        dr0, _, dc0, _ = win
        o = self.block_origin(block)
        s = self.cell
        cloth_origin = QPointF(o.x() + dc0 * s, o.y() + dr0 * s)
        qp = self.qp
        if self.opt.drawdown is DrawdownMode.INK:
            self.cloth_paper(block, win, ink_theme)
            self.rules(block, colors=(ink_theme.colors.rule_fine, ink_theme.colors.rule_strong))
        qp.save()
        qp.setPen(Qt.PenStyle.NoPen)
        for value, color in fills.items():
            path = _runs_path(key == value, cloth_origin, s)
            path.setFillRule(Qt.FillRule.WindingFill)
            qp.fillPath(path, qcolor(color))
        qp.restore()
        if self.opt.drawdown is DrawdownMode.INK:
            fine_t, strong_t = ink_theme.ink_rule_mix
            ink, paper = ink_theme.colors.ink, ink_theme.colors.paper
            lines = (mix(ink, paper, fine_t), mix(ink, paper, strong_t))
            # ink_rules: Lighten on dark ink, Darken on light ink.
            dark_ink = relative_luminance(ink) < relative_luminance(paper)
            over: dict[int, tuple[str | None, ...]] = {
                1: tuple(_blend(line, ink, darken=not dark_ink) for line in lines)
            }
            self.cell_rules(block, key, win, over)
            return
        if self.cell >= MIN_CELL_FOR_CLOTH_RULES:
            self.rules(block, color_alpha=0.22, base=self.c.paper)
            # _toward_ink_mode: Darken on light paper, Lighten on dark paper.
            darken = relative_luminance(self.c.ink) < relative_luminance(self.c.paper)
            fine, strong = self.c.rule_fine, self.c.rule_strong
            cloth = {v: _over(self.c.paper, 0.22, c) for v, c in fills.items()}
            over_cloth = {
                v: (_blend(fine, c, darken=darken), _blend(strong, c, darken=darken))
                for v, c in cloth.items()
            }
            # Where the result is the hairline already drawn, nothing more is needed.
            over = {
                v: tuple(None if color == cloth[v] else color for color in pair)
                for v, pair in over_cloth.items()
            }
            self.cell_rules(block, key, win, over)
        self.cloth_edge(block)

    def cell_rules(
        self,
        block: Block,
        key: NDArray[np.int64],
        win: tuple[int, int, int, int],
        over: dict[int, tuple[str | None, ...]],
    ) -> None:
        """Rules drawn as ``rules`` places them, colored by the cell each part lies on.

        ``key`` holds a value per displayed cell of the window; ``over`` maps a
        value to its (fine, strong) rule colors, None to leave that part as it
        is. As in ``rules``, a vertical rule lies on the cell to its right and a
        horizontal rule on the cell below it; parts outside the block are left.
        """
        dr0, dr1, dc0, dc1 = win
        rect = self.block_rect(block)
        k = self.opt.strong_every
        thin = 1 / self.dpr
        thick = max(thin, self.snap(1.0))
        s = self.cell
        qp = self.qp
        qp.save()
        qp.setRenderHint(QPainter.RenderHint.Antialiasing, False)

        def start(pos: float, wide: float) -> float:
            w_dev = max(1, round(wide * self.dpr))
            return (round(pos * self.dpr) - w_dev // 2) / self.dpr

        for strong_pass in (False, True):
            wide = thick if strong_pass else thin
            paths: dict[str, QPainterPath] = {}
            colors = {v: pair[int(strong_pass)] for v, pair in over.items()}
            for i in range(dc0, dc1):  # vertical rules over column i
                n = block.data_boundary_col(i)
                if (k > 0 and n % k == 0 and 0 < n < block.cols) != strong_pass:
                    continue
                x = start(rect.left() + i * s, wide)
                for a, b, value in _value_runs(key[:, i - dc0]):
                    color = colors.get(value)
                    if color is not None:
                        paths.setdefault(color, QPainterPath()).addRect(
                            QRectF(x, rect.top() + (dr0 + a) * s, wide, (b - a) * s)
                        )
            for j in range(dr0, dr1):  # horizontal rules over row j
                n = block.data_boundary_row(j)
                if (k > 0 and n % k == 0 and 0 < n < block.rows) != strong_pass:
                    continue
                y = start(rect.top() + j * s, wide)
                for a, b, value in _value_runs(key[j - dr0, :]):
                    color = colors.get(value)
                    if color is not None:
                        paths.setdefault(color, QPainterPath()).addRect(
                            QRectF(rect.left() + (dc0 + a) * s, y, (b - a) * s, wide)
                        )
            # One shape per color keeps SVG and PDF files small.
            for color, path in paths.items():
                path.setFillRule(Qt.FillRule.WindingFill)
                qp.fillPath(path, qcolor(color))
        qp.restore()

    def thread_drawdown(
        self,
        draft: Draft,
        block: Block,
        part: BoolGrid,
        win: tuple[int, int, int, int],
        start: tuple[int, int],
        k: int,
    ) -> None:
        """The visible cloth drawn as thread segments, ``k`` device pixels per cell."""
        r0, c0 = start
        h, w = part.shape
        rgb = np.array([[e.color.r, e.color.g, e.color.b] for e in draft.palette], np.float32)
        warp = rgb[draft.warp_colors[c0 : c0 + w]]
        weft = rgb[draft.weft_colors[r0 : r0 + h]]
        if self.opt.drawdown is DrawdownMode.FABRIC:
            cover = thread_cover(draft)
            warp_w = cover.warp[c0 : c0 + w]
            weft_w = cover.weft[r0 : r0 + h]
            warp_s = cover.warp_sized[c0 : c0 + w]
            weft_s = cover.weft_sized[r0 : r0 + h]
        if block.flip_rows:
            part, weft = part[::-1], weft[::-1]
            if self.opt.drawdown is DrawdownMode.FABRIC:
                weft_w, weft_s = weft_w[::-1], weft_s[::-1]
        if block.flip_cols:
            part, warp = part[:, ::-1], warp[::-1]
            if self.opt.drawdown is DrawdownMode.FABRIC:
                warp_w, warp_s = warp_w[::-1], warp_s[::-1]
        if self.opt.drawdown is DrawdownMode.FABRIC:
            pixels = fabric_pixels(part, warp, weft, k, warp_w, weft_w, warp_s, weft_s)
        else:
            pixels = thread_pixels(part, warp, weft, k)
        image = _image_from_argb(pixels)
        dr0, dr1, dc0, dc1 = win
        o = self.block_origin(block)
        s = self.cell
        target = QRectF(o.x() + dc0 * s, o.y() + dr0 * s, (dc1 - dc0) * s, (dr1 - dr0) * s)
        qp = self.qp
        qp.save()
        qp.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        qp.drawImage(target, image)
        qp.restore()

    def _toward_ink_mode(self) -> QPainter.CompositionMode:
        """Darken on light paper, Lighten on dark paper: keeps whichever is nearer the ink."""
        if relative_luminance(self.c.ink) < relative_luminance(self.c.paper):
            return QPainter.CompositionMode.CompositionMode_Darken
        return QPainter.CompositionMode.CompositionMode_Lighten

    def cloth_edge(self, block: Block) -> None:
        """A fine line just outside the cloth, so it never vanishes into the paper
        (for example a weft the same color as the page)."""
        win = self.display_window(block)
        if win is None:
            return
        rect = self.block_rect(block)
        t = 1 / self.dpr
        qp = self.qp
        qp.save()
        qp.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        color = qcolor(self.c.rule_strong)
        left, top = rect.left() - t, rect.top() - t
        qp.fillRect(QRectF(left, top, rect.width() + 2 * t, t), color)
        qp.fillRect(QRectF(left, rect.bottom(), rect.width() + 2 * t, t), color)
        qp.fillRect(QRectF(left, top, t, rect.height() + 2 * t), color)
        qp.fillRect(QRectF(rect.right(), top, t, rect.height() + 2 * t), color)
        qp.restore()

    def ink_cloth(self) -> Theme:
        """The theme the Black and white cloth is drawn in: this one when its ink is
        dark, else Light, so raised warp is dark on light in every theme, as in the
        Color drawdown with the starting colors (DECISIONS 2026-12-18)."""
        if relative_luminance(self.c.ink) < relative_luminance(self.c.paper):
            return self.theme
        return LIGHT

    def cloth_paper(self, block: Block, win: tuple[int, int, int, int], cloth: Theme) -> None:
        """The cloth's own paper under its visible part, when it is not this theme's."""
        if cloth is self.theme:
            return
        dr0, dr1, dc0, dc1 = win
        o = self.block_origin(block)
        s = self.cell
        target = QRectF(o.x() + dc0 * s, o.y() + dr0 * s, (dc1 - dc0) * s, (dr1 - dr0) * s)
        self.qp.fillRect(target, qcolor(cloth.colors.paper))

    def ink_rules(self, block: Block, cloth: Theme) -> None:
        """Faint rules across ink cells, so the grid seems to run behind the cloth.

        The rule color lies between ink and paper and is composited with
        Lighten (dark ink) or Darken (light ink), which changes ink cells only:
        paper cells and the rules already drawn on them keep their color.
        """
        fine_t, strong_t = cloth.ink_rule_mix
        ink, paper = cloth.colors.ink, cloth.colors.paper
        dark_ink = relative_luminance(ink) < relative_luminance(paper)
        mode = (
            QPainter.CompositionMode.CompositionMode_Lighten
            if dark_ink
            else QPainter.CompositionMode.CompositionMode_Darken
        )
        self.rules(block, colors=(mix(ink, paper, fine_t), mix(ink, paper, strong_t)), mode=mode)

    def swatches(self, draft: Draft, block: Block, *, vertical: bool) -> None:
        """Warp and weft colors as small yarn-like strands."""
        colors = draft.warp_colors if vertical else draft.weft_colors
        qp = self.qp
        qp.save()
        s = self.cell
        outline = QPen(qcolor(self.c.ink_soft, 0.55), 1 / self.dpr)
        for i in self.band_range(block):
            entry = draft.palette[int(colors[i])]
            base = QColor(entry.color.r, entry.color.g, entry.color.b)
            rect = self.cell_rect(block, i, 0)
            across, along = s * SWATCH_ACROSS, s * SWATCH_ALONG
            if vertical:
                strand = QRectF(0, 0, across, along)
                grad = QLinearGradient(
                    rect.center().x() - across / 2, 0, rect.center().x() + across / 2, 0
                )
            else:
                strand = QRectF(0, 0, along, across)
                grad = QLinearGradient(
                    0, rect.center().y() - across / 2, 0, rect.center().y() + across / 2
                )
            strand.moveCenter(rect.center())
            grad.setColorAt(0.0, base.darker(112))
            grad.setColorAt(0.45, base.lighter(108))
            grad.setColorAt(1.0, base.darker(118))
            path = QPainterPath()
            path.addRoundedRect(strand, across / 2, across / 2)
            qp.fillPath(path, QBrush(grad))
            qp.strokePath(path, outline)
        qp.restore()

    def numbers(self, draft: Draft) -> None:
        """Shaft, treadle, end, and pick numbers in the numeral font."""
        qp = self.qp
        qp.save()
        s = self.cell
        size = min(13.0, max(8.0, s * 0.62))
        qp.setFont(font(self.theme.fonts.numerals, size))
        qp.setPen(qcolor(self.c.ink_soft))
        k = max(1, self.opt.strong_every)
        blocks = self.layout.blocks
        align_right = Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
        align_left = Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
        center = Qt.AlignmentFlag.AlignCenter

        shaft_block = blocks[Area.SHAFT_NUMBERS]
        for i in self.band_range(shaft_block):
            r = self.cell_rect(shaft_block, i, 0)
            qp.drawText(QRectF(r.left(), r.top(), 1.7 * s, s), align_right, str(i + 1))

        right = blocks[Area.RIGHT_NUMBERS]
        for i in self.band_range(right):
            qp.drawText(self.cell_rect(right, i, 0), center, str(i + 1))

        ends = blocks[Area.END_NUMBERS]
        for i in self.band_range(ends):
            if i == 0 or (i + 1) % k == 0:
                r = self.cell_rect(ends, i, 0)
                qp.drawText(QRectF(r.center().x() - 2 * s, r.top(), 4 * s, s), center, str(i + 1))

        picks = blocks[Area.PICK_NUMBERS]
        for i in self.band_range(picks):
            if i == 0 or (i + 1) % k == 0:
                r = self.cell_rect(picks, i, 0)
                qp.drawText(
                    QRectF(r.left() + 0.25 * s, r.top(), 2.5 * s, s), align_left, str(i + 1)
                )
        qp.restore()


def _header_text(draft: Draft) -> tuple[str, str]:
    title = draft.meta.title or "Untitled draft"
    detail = f"{describe_loom(draft)} · {draft.num_ends} ends, {draft.num_picks} picks"
    return title, detail


def _title_font(theme: Theme) -> QFont:
    return font(theme.fonts.heading, 24, QFont.Weight.DemiBold)


def _detail_font(theme: Theme) -> QFont:
    return font(theme.fonts.ui, 12.5)


def _notation_font(theme: Theme) -> QFont:
    return font(theme.fonts.ui, 13, QFont.Weight.DemiBold)


def _paint_header(painter: QPainter, draft: Draft, theme: Theme, options: RenderOptions) -> None:
    x = MARGIN * options.cell
    title, detail = _header_text(draft)
    painter.save()
    painter.setPen(qcolor(theme.colors.ink))
    painter.setFont(_title_font(theme))
    painter.drawText(QPointF(x, 34), title)
    painter.setPen(qcolor(theme.colors.ink_soft))
    painter.setFont(_detail_font(theme))
    painter.drawText(QPointF(x, 54), detail)
    painter.restore()


def _hex(r: int, g: int, b: int) -> str:
    return f"#{r:02X}{g:02X}{b:02X}"


def _argb(hex_value: str) -> np.uint32:
    value = int(hex_value.lstrip("#"), 16)
    return np.uint32(0xFF000000 | value)


def _rgb_of(draft: Draft, index: int) -> tuple[int, int, int]:
    c = draft.palette[index].color
    return c.r, c.g, c.b


def _rgb(hex_value: str) -> tuple[int, int, int]:
    value = int(hex_value.lstrip("#"), 16)
    return (value >> 16) & 0xFF, (value >> 8) & 0xFF, value & 0xFF


def _over(top: str, alpha: float, bottom: str) -> str:
    """``top`` at ``alpha`` painted over ``bottom``."""
    t, b = _rgb(top), _rgb(bottom)
    return _hex(*(round(tc * alpha + bc * (1 - alpha)) for tc, bc in zip(t, b, strict=True)))


def _blend(line: str, under: str, *, darken: bool) -> str:
    """``line`` over ``under`` in Darken or Lighten mode, channel by channel."""
    pick = min if darken else max
    return _hex(*(pick(a, b) for a, b in zip(_rgb(line), _rgb(under), strict=True)))


def _value_runs(values: NDArray[np.int64]) -> list[tuple[int, int, int]]:
    """Runs of equal values as (start, stop, value)."""
    n = len(values)
    if n == 0:
        return []
    cuts = np.flatnonzero(values[1:] != values[:-1]) + 1
    starts = np.concatenate(([0], cuts))
    stops = np.concatenate((cuts, [n]))
    return list(zip(starts.tolist(), stops.tolist(), values[starts].tolist(), strict=True))


def _runs_path(mask: NDArray[np.bool_], origin: QPointF, cell: float) -> QPainterPath:
    """One rectangle per run of True cells in each row, as a single path."""
    path = QPainterPath()
    for r in range(mask.shape[0]):
        for a, b, value in _value_runs(mask[r].astype(np.int64)):
            if value:
                path.addRect(
                    QRectF(origin.x() + a * cell, origin.y() + r * cell, (b - a) * cell, cell)
                )
    return path


def _image_from_argb(pixels: NDArray[np.uint32]) -> QImage:
    data = np.ascontiguousarray(pixels, dtype=np.uint32)
    h, w = data.shape
    image = QImage(data.data, w, h, w * 4, QImage.Format.Format_ARGB32_Premultiplied)
    return image.copy()  # detach from the NumPy buffer


# ---------------------------------------------------------------- soft-warning highlights

# The number band beside each quadrant axis: (quadrant, data axis) -> band.
# Axis 0 is the data grid's rows, axis 1 its columns (see ``validate.Location``).
_NUMBER_BAND: dict[tuple[Quadrant, int], Area] = {
    (Quadrant.DRAWDOWN, 0): Area.PICK_NUMBERS,
    (Quadrant.DRAWDOWN, 1): Area.END_NUMBERS,
    (Quadrant.TREADLING, 0): Area.PICK_NUMBERS,
    (Quadrant.TREADLING, 1): Area.RIGHT_NUMBERS,
    (Quadrant.LIFTPLAN, 0): Area.PICK_NUMBERS,
    (Quadrant.LIFTPLAN, 1): Area.RIGHT_NUMBERS,
    (Quadrant.THREADING, 0): Area.END_NUMBERS,
    (Quadrant.THREADING, 1): Area.SHAFT_NUMBERS,
    (Quadrant.TIEUP, 0): Area.RIGHT_NUMBERS,
    (Quadrant.TIEUP, 1): Area.SHAFT_NUMBERS,
}
MARKER_DEPTH = 0.3  # warning marker size, as a fraction of a cell
MARKER_WIDTH = 0.56


def _runs(indices: tuple[int, ...]) -> list[tuple[int, int]]:
    """Sorted indices as inclusive (first, last) runs."""
    out: list[tuple[int, int]] = []
    for i in sorted(set(indices)):
        if out and i == out[-1][1] + 1:
            out[-1] = (out[-1][0], i)
        else:
            out.append((i, i))
    return out


@dataclass(frozen=True)
class HighlightShapes:
    """Where highlights go, in logical pixels: washed rectangles and number markers."""

    rects: tuple[QRectF, ...]
    markers: tuple[QPolygonF, ...]

    def bounds(self) -> list[QRectF]:
        """Rectangles covering everything (for repainting)."""
        return [*self.rects, *(m.boundingRect() for m in self.markers)]


def highlight_shapes(
    highlights: list[Highlight],
    options: RenderOptions,
    layout: Layout,
    *,
    origin: QPointF | None = None,
    dpr: float = 1.0,
) -> HighlightShapes:
    painter = _Geometry(options, layout, origin or QPointF(0, 0), dpr)
    rects: list[QRectF] = []
    markers: list[QPolygonF] = []
    for h in highlights:
        area = QUADRANT_AREAS[h.quadrant]
        if area not in layout:
            continue
        block = layout[area]
        nrows, ncols = (block.cols, block.rows) if block.transposed else (block.rows, block.cols)
        # Drop indices the layout no longer has (highlights may lag behind a resize).
        h = dataclasses.replace(
            h,
            rows=tuple(r for r in h.rows if 0 <= r < nrows),
            cols=tuple(c for c in h.cols if 0 <= c < ncols),
        )
        if not h.rows and not h.cols:
            continue
        if h.rows and h.cols:
            rects += [painter.cell_rect(block, r, c) for r in h.rows for c in h.cols]
            continue
        axis = 0 if h.rows else 1
        for first, last in _runs(h.rows or h.cols):
            if axis == 0:
                a = painter.cell_rect(block, first, 0)
                b = painter.cell_rect(block, last, ncols - 1)
            else:
                a = painter.cell_rect(block, 0, first)
                b = painter.cell_rect(block, nrows - 1, last)
            rects.append(a.united(b))
        band = _NUMBER_BAND.get((h.quadrant, axis))
        if band is not None and band in layout:
            for i in h.rows or h.cols:
                markers.append(painter.marker(layout[band], i, painter.block_rect(block)))
    return HighlightShapes(tuple(rects), tuple(markers))


def paint_highlights(
    painter: QPainter,
    highlights: list[Highlight],
    theme: Theme,
    options: RenderOptions,
    *,
    origin: QPointF | None = None,
    dpr: float = 1.0,
    layout: Layout,
) -> None:
    """Soft warnings: a faint ``warn`` wash with fine hatching over the affected cells,
    and a small marker by their numbers, so color is never the only signal."""
    if not highlights:
        return
    c = theme.colors
    shapes = highlight_shapes(highlights, options, layout, origin=origin, dpr=dpr)
    clip = painter.clipBoundingRect() if painter.hasClipping() else None
    painter.save()
    wash = qcolor(c.warn, theme.warn_alpha)
    hatch = QBrush(qcolor(c.warn, min(1.0, theme.warn_alpha * 2.2)), Qt.BrushStyle.BDiagPattern)
    for r in shapes.rects:
        if clip is not None and not clip.intersects(r):
            continue
        painter.fillRect(r, wash)
        painter.fillRect(r, hatch)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.setPen(QPen(qcolor(c.ink_soft), 1.0))
    painter.setBrush(qcolor(c.warn))
    for m in shapes.markers:
        if clip is None or clip.intersects(m.boundingRect()):
            painter.drawPolygon(m)
    painter.restore()


class _Geometry(_Painter):
    """Cell geometry without a QPainter (for highlights and hit areas)."""

    def __init__(self, options: RenderOptions, layout: Layout, origin: QPointF, dpr: float):
        self.opt = options
        self.layout = layout
        self.origin = origin
        self.dpr = dpr
        self.cell = options.cell
        self.clip = None

    def marker(self, band: Block, i: int, target: QRectF) -> QPolygonF:
        """A small triangle in number cell ``i`` of ``band``, on the side facing ``target``
        and pointing at it."""
        r = self.cell_rect(band, i, 0)
        s = self.cell
        depth, half = MARKER_DEPTH * s, MARKER_WIDTH * s / 2
        cx, cy = r.center().x(), r.center().y()
        if target.left() >= r.right():  # grid to the right
            x = r.right()
            return QPolygonF(
                [QPointF(x, cy), QPointF(x - depth, cy - half), QPointF(x - depth, cy + half)]
            )
        if target.right() <= r.left():  # grid to the left
            x = r.left()
            return QPolygonF(
                [QPointF(x, cy), QPointF(x + depth, cy - half), QPointF(x + depth, cy + half)]
            )
        if target.top() >= r.bottom():  # grid below
            y = r.bottom()
            return QPolygonF(
                [QPointF(cx, y), QPointF(cx - half, y - depth), QPointF(cx + half, y - depth)]
            )
        y = r.top()  # grid above
        return QPolygonF(
            [QPointF(cx, y), QPointF(cx - half, y + depth), QPointF(cx + half, y + depth)]
        )
