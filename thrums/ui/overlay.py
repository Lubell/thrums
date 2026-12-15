"""The keyboard shortcuts overlay, opened with ? (SPEC 14.3)."""

from __future__ import annotations

from typing import ClassVar

from PySide6.QtCore import QCoreApplication, QRectF, Qt
from PySide6.QtGui import (
    QFont,
    QFontMetricsF,
    QKeyEvent,
    QKeySequence,
    QMouseEvent,
    QPainter,
    QPaintEvent,
    QWheelEvent,
)
from PySide6.QtWidgets import QWidget

from thrums.ui.assets import font, qcolor
from thrums.ui.theme import Theme

CHROME = 126.0  # the card's title, footer and margins around the rows, at Normal size

# Text sizes in pixels; nothing smaller than the interface's body text.
OVERLAY_FONT_PX = {"title": 24, "heading": 14, "key": 14, "text": 14}


def canvas_keys() -> list[tuple[str, str]]:
    """Keys handled inside the canvas (not menu actions)."""
    t = QCoreApplication.translate
    return [
        (t("Shortcuts", "Arrow keys"), t("Shortcuts", "Move the cell cursor")),
        (t("Shortcuts", "Tab, Shift+Tab"), t("Shortcuts", "Next or previous grid")),
        (t("Shortcuts", "Space or Enter"), t("Shortcuts", "Apply the tool at the cursor")),
        (t("Shortcuts", "Delete"), t("Shortcuts", "Erase at the cursor")),
        (t("Shortcuts", "Ctrl+wheel"), t("Shortcuts", "Zoom around the pointer")),
        (t("Shortcuts", "Middle drag"), t("Shortcuts", "Move around the draft")),
    ]


def key_text(seq: QKeySequence) -> str:
    return seq.toString(QKeySequence.SequenceFormat.NativeText).replace(", ", " or ")


class ShortcutsOverlay(QWidget):
    """A calm sheet over the window listing every shortcut. Any key or click closes it."""

    def __init__(self, parent: QWidget, theme: Theme) -> None:
        super().__init__(parent)
        self.theme = theme
        self.scale = 1.0  # View > Text Size
        self.offset = 0.0  # how far a sheet taller than the window is scrolled
        self.entries: list[tuple[str, list[tuple[str, str]]]] = []
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.hide()

    def open(self, entries: list[tuple[str, list[tuple[str, str]]]]) -> None:
        self.entries = entries
        parent = self.parentWidget()
        assert parent is not None
        self.setGeometry(parent.rect())
        self.offset = 0.0
        self.show()
        self.raise_()
        self.setFocus()

    def all_entries(self) -> list[tuple[str, str]]:
        return [row for _, rows in self.entries for row in rows]

    SCROLL_KEYS: ClassVar[dict[Qt.Key, int]] = {
        Qt.Key.Key_Up: -1,
        Qt.Key.Key_Down: 1,
        Qt.Key.Key_PageUp: -8,
        Qt.Key.Key_PageDown: 8,
        Qt.Key.Key_Home: -10_000,
        Qt.Key.Key_End: 10_000,
    }

    def keyPressEvent(self, event: QKeyEvent) -> None:  # noqa: N802 (Qt API)
        """Arrow, Page and Home/End keys scroll a sheet taller than the window; any other
        key closes it."""
        step = self.SCROLL_KEYS.get(Qt.Key(event.key()))
        if step is not None and self.max_offset() > 0:
            self.scroll_by(step * self._line())
            return
        self.hide()

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        self.hide()

    def wheelEvent(self, event: QWheelEvent) -> None:  # noqa: N802
        self.scroll_by(-event.angleDelta().y() / 120 * 3 * self._line())

    def scroll_by(self, dy: float) -> None:
        self.offset = min(max(0.0, self.offset + dy), self.max_offset())
        self.update()

    # ------------------------------------------------------------ layout

    def _line(self) -> float:
        return 24.0 * self.scale

    def sheet_layout(self) -> tuple[int, float, list[list[int]], float]:
        """(columns, column width, sections per column, rows height). As many columns as
        it takes to fit the window's height, as far as its width allows."""
        k = self.scale
        line = self._line()
        col_w = 400.0 * k
        heights = [line * (len(rows) + 1.6) for _, rows in self.entries]
        most = max(1, min(4, int((self.width() - 112) // col_w)))
        room = self.height() - 40 - CHROME * k
        best: tuple[list[list[int]], float] | None = None
        for columns in range(1, most + 1):
            cols = self._split(heights, columns)
            tallest = max((sum(heights[i] for i in col) for col in cols), default=0.0)
            best = (cols, tallest)
            if tallest <= room:
                break
        assert best is not None
        cols, tallest = best
        return len(cols), col_w, cols, tallest

    @staticmethod
    def _split(heights: list[float], columns: int) -> list[list[int]]:
        """Sections in order over ``columns``, keeping sections whole."""
        target = sum(heights) / columns
        cols: list[list[int]] = [[]]
        acc = 0.0
        for i, h in enumerate(heights):
            if cols[-1] and len(cols) < columns and acc + h / 2 > target * len(cols):
                cols.append([])
            cols[-1].append(i)
            acc += h
        return cols

    def card_rect(self) -> QRectF:
        columns, col_w, _, tallest = self.sheet_layout()
        k = self.scale
        card_w = columns * col_w + 72
        card_h = min(tallest + CHROME * k, self.height() - 40.0)
        return QRectF(
            (self.width() - card_w) / 2, max(20.0, (self.height() - card_h) / 2), card_w, card_h
        )

    def max_offset(self) -> float:
        _, _, _, tallest = self.sheet_layout()
        return max(0.0, tallest + CHROME * self.scale - (self.height() - 40.0))

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: N802
        c = self.theme.colors
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.fillRect(self.rect(), qcolor(c.paper_shade, 0.82))
        k = self.scale
        px = {name: size * k for name, size in OVERLAY_FONT_PX.items()}
        title_font = font(self.theme.fonts.heading, px["title"], QFont.Weight.DemiBold)
        head_font = font(self.theme.fonts.ui, px["heading"], QFont.Weight.DemiBold)
        key_font = font(self.theme.fonts.numerals, px["key"], QFont.Weight.Medium)
        text_font = font(self.theme.fonts.ui, px["text"])
        line = self._line()
        _, col_w, cols, _ = self.sheet_layout()
        sections = self.entries
        card = self.card_rect()
        card_w = card.width()
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(qcolor(c.paper))
        p.drawRoundedRect(card, 10, 10)
        p.setPen(qcolor(c.ink))
        p.setFont(title_font)
        p.drawText(
            QRectF(card.left() + 36, card.top() + 24 * k, card_w - 72, 34 * k),
            self.tr("Keyboard shortcuts"),
        )
        p.setFont(text_font)
        p.setPen(qcolor(c.ink_soft))
        footer = (
            self.tr("Arrow keys scroll. Other keys close.")
            if self.max_offset() > 0
            else self.tr("Press any key to close")
        )
        p.drawText(QRectF(card.left() + 36, card.bottom() - 34 * k, card_w - 72, 20 * k), footer)
        # Rows start 74 px down and stop 52 px above the bottom, clear of the footer line.
        body = QRectF(card.left(), card.top() + 66 * k, card_w, card.height() - 118 * k)
        p.setClipRect(body)
        key_w = 200.0 * k
        for ci, col in enumerate(cols):
            x = card.left() + 36 + ci * col_w
            y = card.top() + 74 * k - self.offset
            for i in col:
                name, rows = sections[i]
                p.setFont(head_font)
                p.setPen(qcolor(c.accent))
                p.drawText(QRectF(x, y, col_w, line), name)
                y += line * 1.2
                for keys, text in rows:
                    p.setFont(key_font)
                    p.setPen(qcolor(c.ink))
                    keys_shown = QFontMetricsF(key_font).elidedText(
                        keys, Qt.TextElideMode.ElideRight, key_w - 8
                    )
                    p.drawText(QRectF(x, y, key_w, line), keys_shown)
                    p.setFont(text_font)
                    p.setPen(qcolor(c.ink_soft))
                    p.drawText(QRectF(x + key_w, y, col_w - key_w - 12, line), text)
                    y += line
                y += line * 0.4
        p.end()
