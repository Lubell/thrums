"""The keyboard shortcuts overlay, opened with ? (SPEC 14.3)."""

from __future__ import annotations

from PySide6.QtCore import QCoreApplication, QRectF, Qt
from PySide6.QtGui import (
    QFont,
    QFontMetricsF,
    QKeyEvent,
    QKeySequence,
    QMouseEvent,
    QPainter,
    QPaintEvent,
)
from PySide6.QtWidgets import QWidget

from thrums.ui.assets import font, qcolor
from thrums.ui.theme import Theme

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
        self.entries: list[tuple[str, list[tuple[str, str]]]] = []
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.hide()

    def open(self, entries: list[tuple[str, list[tuple[str, str]]]]) -> None:
        self.entries = entries
        parent = self.parentWidget()
        assert parent is not None
        self.setGeometry(parent.rect())
        self.show()
        self.raise_()
        self.setFocus()

    def all_entries(self) -> list[tuple[str, str]]:
        return [row for _, rows in self.entries for row in rows]

    def keyPressEvent(self, event: QKeyEvent) -> None:  # noqa: N802 (Qt API)
        self.hide()

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        self.hide()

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
        line = 24.0 * k
        col_w = 400.0 * k
        columns = 2 if self.width() > 2 * col_w + 120 else 1
        sections = self.entries
        # Split sections over the columns, keeping sections whole.
        heights = [line * (len(rows) + 1.6) for _, rows in sections]
        total = sum(heights)
        cols: list[list[int]] = [[] for _ in range(columns)]
        acc, ci = 0.0, 0
        for i, h in enumerate(heights):
            if columns > 1 and ci == 0 and acc + h / 2 > total / 2 and cols[0]:
                ci = 1
            cols[ci].append(i)
            acc += h
        col_heights = [sum(heights[i] for i in col) for col in cols]
        card_w = columns * col_w + 72
        card_h = max(col_heights or [0]) + 110 * k
        card = QRectF(
            (self.width() - card_w) / 2, max(20.0, (self.height() - card_h) / 2), card_w, card_h
        )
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
        p.drawText(
            QRectF(card.left() + 36, card.bottom() - 34 * k, card_w - 72, 20 * k),
            self.tr("Press any key to close"),
        )
        key_w = 200.0 * k
        for ci, col in enumerate(cols):
            x = card.left() + 36 + ci * col_w
            y = card.top() + 74 * k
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
