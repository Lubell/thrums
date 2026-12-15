"""Loom cards on paper (stage 14): a PDF with as many pages as the cards need.

The content comes from ``thrums/cards.py``. Rows flow down columns and onto
new pages; every pick has a box to tick. Pages are laid out first, so each
footer can say "page 2 of 5".
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QMarginsF, QPointF, QRectF, Qt
from PySide6.QtGui import (
    QFont,
    QFontMetricsF,
    QPagedPaintDevice,
    QPageLayout,
    QPageSize,
    QPainter,
    QPdfWriter,
    QPen,
)

from thrums.cards import (
    ENDS_PER_LINE,
    LoomCards,
    RepeatMark,
    Step,
    end_text,
    items_text,
    repeat_text,
    tieup_text,
)
from thrums.ui.assets import ensure_app, font, qcolor
from thrums.ui.export import Paper
from thrums.ui.theme import LIGHT

POINTS = 72  # the writer's resolution: one unit is one point
MARGIN = 36.0  # half an inch
FOOTER = 18.0
COLUMN_GAP = 18.0
ROW = 16.0  # height of a pick or threading line
TIEUP_ROW = 15.0
MARK_ROW = 17.0
BOX = 8.5  # the tick box beside each pick


@dataclass(frozen=True)
class Text:
    rect: QRectF
    text: str
    font: QFont
    color: str
    align: Qt.AlignmentFlag = Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter


@dataclass(frozen=True)
class Box:
    rect: QRectF


@dataclass(frozen=True)
class Rule:
    x1: float
    x2: float
    y: float


Op = Text | Box | Rule
RowPainter = Callable[[float, float], list[Op]]


# Text sizes in points. Nothing below 10 pt: the cards are read at the loom, often at
# arm's length (DECISIONS 2026-12-14).
CARD_FONT_SIZES: dict[str, float] = {
    "title": 18,
    "meta": 10,
    "heading": 11,
    "note": 10,
    "mark": 10,
    "label": 10,
    "number": 10.5,
    "footer": 10,
}


def _card_font(name: str, family: str, weight: QFont.Weight = QFont.Weight.Normal) -> QFont:
    return font(family, CARD_FONT_SIZES[name], weight)


@dataclass
class _Fonts:
    title: QFont = field(
        default_factory=lambda: _card_font("title", LIGHT.fonts.heading, QFont.Weight.DemiBold)
    )
    meta: QFont = field(default_factory=lambda: _card_font("meta", LIGHT.fonts.ui))
    heading: QFont = field(
        default_factory=lambda: _card_font("heading", LIGHT.fonts.ui, QFont.Weight.DemiBold)
    )
    note: QFont = field(default_factory=lambda: _card_font("note", LIGHT.fonts.ui))
    mark: QFont = field(
        default_factory=lambda: _card_font("mark", LIGHT.fonts.ui, QFont.Weight.DemiBold)
    )
    label: QFont = field(default_factory=lambda: _card_font("label", LIGHT.fonts.ui))
    number: QFont = field(default_factory=lambda: _card_font("number", LIGHT.fonts.numerals))
    footer: QFont = field(default_factory=lambda: _card_font("footer", LIGHT.fonts.ui))


def page_points(paper: Paper) -> tuple[float, float]:
    """Portrait page size in points."""
    if paper is Paper.FIT:
        raise ValueError("loom cards go on Letter or A4 paper")
    size_id = QPageSize.PageSizeId.Letter if paper is Paper.LETTER else QPageSize.PageSizeId.A4
    size = QPageSize(size_id).size(QPageSize.Unit.Point)
    return size.width(), size.height()


class _Flow:
    """Places rows top to bottom, in columns, page after page."""

    def __init__(self, width: float, height: float) -> None:
        self.left = MARGIN
        self.width = width - 2 * MARGIN
        self.top = MARGIN
        self.bottom = height - MARGIN - FOOTER
        self.pages: list[list[Op]] = [[]]
        self.y = self.top

    def new_page(self) -> None:
        self.pages.append([])
        self.y = self.top

    def room(self, height: float) -> None:
        """Start a new page unless ``height`` fits below the cursor."""
        if self.y + height > self.bottom and self.y > self.top:
            self.new_page()

    def line(self, height: float, ops: Callable[[float, float, float], list[Op]]) -> None:
        """A full-width line."""
        self.room(height)
        self.pages[-1].extend(ops(self.left, self.y, self.width))
        self.y += height

    def columns(
        self, rows: list[tuple[float, RowPainter, bool]], column_width: float, keep: float
    ) -> None:
        """Rows (height, painter, is a mark) flowing down as many columns as fit.

        A mark is never left at the foot of a column: it moves on with the row
        it introduces (``keep`` is that row's height).
        """
        count = max(1, int((self.width + COLUMN_GAP) // (column_width + COLUMN_GAP)))
        self.room(keep)
        start = self.y
        column, y, lowest = 0, start, start
        for height, paint, is_mark in rows:
            need = height + (keep if is_mark else 0.0)
            if y + need > self.bottom and y > start:
                column += 1
                y = start
                if column == count:
                    self.new_page()
                    start = y = self.top
                    column, lowest = 0, self.top
            x = self.left + column * (column_width + COLUMN_GAP)
            self.pages[-1].extend(paint(x, y))
            y += height
            lowest = max(lowest, y)
        self.y = lowest


def _width(f: QFont, text: str) -> float:
    return QFontMetricsF(f).horizontalAdvance(text)


def _mark_label(mark: RepeatMark) -> str:
    return f"Repeat {mark.index} of {mark.count}" + (" (part)" if mark.partial else "")


def layout_pages(cards: LoomCards, paper: Paper = Paper.LETTER) -> list[list[Op]]:
    """Every page's text, boxes and rules, without the footers."""
    ensure_app()
    c = LIGHT.colors
    f = _Fonts()
    width, height = page_points(paper)
    flow = _Flow(width, height)
    left = Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
    right = Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter

    def text_line(text: str, fnt: QFont, color: str) -> Callable[[float, float, float], list[Op]]:
        return lambda x, y, w: [Text(QRectF(x, y, w, ROW + 4), text, fnt, color, left)]

    flow.line(28, text_line(cards.title, f.title, c.ink))
    flow.line(15, text_line(cards.loom, f.meta, c.ink_soft))
    flow.line(15, text_line(cards.size, f.meta, c.ink_soft))
    for note in cards.notes:
        flow.line(15, text_line(note, f.note, c.ink))

    def heading(text: str, summary: str | None) -> None:
        flow.y += 12
        flow.room(24 + (15 if summary else 0) + ROW)
        flow.line(
            20,
            lambda x, y, w: [
                Text(QRectF(x, y, w, 18), text, f.heading, c.ink, left),
                Rule(x, x + w, y + 19),
            ],
        )
        flow.y += 4
        if summary:
            flow.line(15, text_line(summary, f.note, c.ink_soft))

    def mark_row(label: str) -> tuple[float, RowPainter, bool]:
        def paint(x: float, y: float) -> list[Op]:
            return [Text(QRectF(x, y + 3, 400, MARK_ROW - 3), label, f.mark, c.ink_soft, left)]

        return MARK_ROW, paint, True

    # Tie-up.
    if cards.tieup:
        heading(cards.tieup_heading, None)
        texts = [tieup_text(t, cards.tieup_verbs) for t in cards.tieup]
        col_w = max(_width(f.label, t) for t in texts) + 4
        tie_rows = [(TIEUP_ROW, _text_row(t, col_w, f.label), False) for t in texts]
        flow.columns(tie_rows, col_w, TIEUP_ROW)

    # Threading.
    heading("Threading: the shafts for each end, end 1 first", repeat_text(cards.threading, "ends"))
    if not cards.threading.steps:
        flow.line(ROW, text_line("No ends.", f.label, c.ink_soft))
    else:
        n = len(cards.threading.steps)
        label_w = _width(f.label, f"Ends {n}-{n}") + 10
        cell_w = max(_width(f.number, end_text(s)) for s in cards.threading.steps) + 9
        col_w = label_w + ENDS_PER_LINE * cell_w
        thread_rows: list[tuple[float, RowPainter, bool]] = []
        for mark, line in cards.threading.lines(ENDS_PER_LINE):
            if mark is not None:
                thread_rows.append(mark_row(_mark_label(mark)))
            thread_rows.append((ROW, _thread_row(line, label_w, cell_w, f, left, right), False))
        flow.columns(thread_rows, col_w, ROW)

    # Treadling or liftplan.
    heading(cards.treadling_heading, repeat_text(cards.treadling, "picks"))
    if not cards.treadling.steps:
        flow.line(ROW, text_line("No picks.", f.label, c.ink_soft))
    else:
        n = len(cards.treadling.steps)
        label_w = _width(f.label, f"Pick {n}") + 6
        items_w = max(_width(f.number, items_text(s.items)) for s in cards.treadling.steps)
        marks = cards.treadling.marks()
        mark_w = max((_width(f.mark, _mark_label(m)) for m in marks), default=0.0)
        col_w = max(BOX + 6 + label_w + 10 + items_w, mark_w) + 4
        pick_rows: list[tuple[float, RowPainter, bool]] = []
        for mark, line in cards.treadling.lines(1):
            if mark is not None:
                pick_rows.append(mark_row(_mark_label(mark)))
            pick_rows.append((ROW, _pick_row(line[0], label_w, f, right), False))
        flow.columns(pick_rows, col_w, ROW)
    return flow.pages


def _text_row(text: str, width: float, fnt: QFont) -> RowPainter:
    def paint(x: float, y: float) -> list[Op]:
        return [Text(QRectF(x, y, width, TIEUP_ROW), text, fnt, LIGHT.colors.ink)]

    return paint


def _thread_row(
    line: tuple[Step, ...],
    label_w: float,
    cell_w: float,
    f: _Fonts,
    left: Qt.AlignmentFlag,
    right: Qt.AlignmentFlag,
) -> RowPainter:
    c = LIGHT.colors
    a, b = line[0].number, line[-1].number
    label = f"End {a}" if a == b else f"Ends {a}-{b}"

    def paint(x: float, y: float) -> list[Op]:
        ops: list[Op] = [Text(QRectF(x, y, label_w, ROW), label, f.label, c.ink_soft, left)]
        for i, step in enumerate(line):
            cell = QRectF(x + label_w + i * cell_w, y, cell_w - 3, ROW)
            ops.append(Text(cell, end_text(step), f.number, c.ink, right))
        return ops

    return paint


def _pick_row(step: Step, label_w: float, f: _Fonts, right: Qt.AlignmentFlag) -> RowPainter:
    c = LIGHT.colors
    left = Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter

    def paint(x: float, y: float) -> list[Op]:
        box = QRectF(x, y + (ROW - BOX) / 2, BOX, BOX)
        label = QRectF(x + BOX + 6, y, label_w, ROW)
        items = QRectF(label.right() + 10, y, 400, ROW)
        return [
            Box(box),
            Text(label, f"Pick {step.number}", f.label, c.ink_soft, right),
            Text(items, items_text(step.items), f.number, c.ink, left),
        ]

    return paint


def cards_pdf_bytes(cards: LoomCards, paper: Paper = Paper.LETTER) -> bytes:
    """The cards as a PDF document."""
    data = QByteArray()
    buffer = QBuffer(data)
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    writer = QPdfWriter(buffer)
    writer.setResolution(POINTS)
    writer.setTitle(f"{cards.title}: loom cards")
    writer.setCreator("Thrums")
    paint_cards(writer, cards, paper)
    buffer.close()
    return bytes(data.data())


def paint_cards(device: QPagedPaintDevice, cards: LoomCards, paper: Paper) -> int:
    """Paint the cards onto ``device`` (a PDF writer or a printer), one page after
    another. The device must be set to 72 dots per inch, so one unit is one point.
    Returns the number of pages."""
    pages = layout_pages(cards, paper)
    width, height = page_points(paper)
    page = QPageSize(
        QPageSize.PageSizeId.Letter if paper is Paper.LETTER else QPageSize.PageSizeId.A4
    )
    device.setPageLayout(QPageLayout(page, QPageLayout.Orientation.Portrait, QMarginsF(0, 0, 0, 0)))
    c = LIGHT.colors
    f = _Fonts()
    painter = QPainter()
    if not painter.begin(device):
        raise OSError("the printer could not start")
    try:
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        for number, ops in enumerate(pages, start=1):
            if number > 1:
                device.newPage()
            for op in ops:
                _paint(painter, op)
            footer = f"{cards.title} · loom cards · page {number} of {len(pages)}"
            _paint(
                painter,
                Text(
                    QRectF(MARGIN, height - MARGIN - FOOTER + 6, width - 2 * MARGIN, FOOTER - 6),
                    footer,
                    f.footer,
                    c.ink_soft,
                    Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                ),
            )
    finally:
        painter.end()
    return len(pages)


def _paint(painter: QPainter, op: Op) -> None:
    c = LIGHT.colors
    if isinstance(op, Text):
        painter.setFont(op.font)
        painter.setPen(qcolor(op.color))
        painter.drawText(op.rect, op.align, op.text)
    elif isinstance(op, Box):
        painter.setPen(QPen(qcolor(c.ink_soft), 0.75))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRoundedRect(op.rect, 1.5, 1.5)
    else:
        painter.setPen(QPen(qcolor(c.rule_strong), 0.75))
        painter.drawLine(QPointF(op.x1, op.y), QPointF(op.x2, op.y))
