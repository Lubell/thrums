"""The application look: Fusion as a neutral base, a palette and one QSS
stylesheet generated from the theme tokens (SPEC section 10).

No colors are written here; every value comes from ``theme.py``.
"""

from __future__ import annotations

from PySide6.QtGui import QFont, QPalette
from PySide6.QtWidgets import (
    QApplication,
    QDialogButtonBox,
    QHBoxLayout,
    QProxyStyle,
    QStyle,
    QStyleOption,
    QWidget,
)

from thrums.ui.assets import font, load_fonts, qcolor
from thrums.ui.theme import Theme, mix

UI_FONT_PX = 14
RADIUS = 7  # panels and buttons (SPEC: 6 to 8 px)
BUTTON_GAP = 16  # between any two buttons side by side, so a shaky click hits the right one
DIALOG_BUTTON_GAP = BUTTON_GAP


def button_row() -> QHBoxLayout:
    """A row for buttons side by side, BUTTON_GAP apart (DECISIONS 2026-12-15)."""
    row = QHBoxLayout()
    row.setSpacing(BUTTON_GAP)
    return row


class ThrumsStyle(QProxyStyle):
    """Fusion, with more room between a dialog's buttons (DECISIONS 2026-12-14)."""

    def __init__(self) -> None:
        super().__init__("Fusion")

    def pixelMetric(  # noqa: N802 (Qt API)
        self,
        metric: QStyle.PixelMetric,
        option: QStyleOption | None = None,
        widget: QWidget | None = None,
    ) -> int:
        if metric is QStyle.PixelMetric.PM_LayoutHorizontalSpacing and isinstance(
            widget, QDialogButtonBox
        ):
            return DIALOG_BUTTON_GAP
        return super().pixelMetric(metric, option, widget)


def palette(theme: Theme) -> QPalette:
    c = theme.colors
    pal = QPalette()
    roles = {
        QPalette.ColorRole.Window: c.paper_shade,
        QPalette.ColorRole.WindowText: c.ink,
        QPalette.ColorRole.Base: c.paper,
        QPalette.ColorRole.AlternateBase: c.paper_shade,
        QPalette.ColorRole.Text: c.ink,
        QPalette.ColorRole.PlaceholderText: c.ink_soft,
        QPalette.ColorRole.Button: c.paper_shade,
        QPalette.ColorRole.ButtonText: c.ink,
        QPalette.ColorRole.BrightText: c.paper,
        QPalette.ColorRole.Highlight: c.accent,
        QPalette.ColorRole.HighlightedText: c.paper,
        QPalette.ColorRole.ToolTipBase: c.paper,
        QPalette.ColorRole.ToolTipText: c.ink,
        QPalette.ColorRole.Link: c.accent,
        QPalette.ColorRole.Mid: c.rule_strong,
        QPalette.ColorRole.Midlight: c.rule_fine,
        QPalette.ColorRole.Dark: c.rule_strong,
        QPalette.ColorRole.Light: c.paper,
        QPalette.ColorRole.Shadow: c.rule_strong,
    }
    for role, value in roles.items():
        pal.setColor(role, qcolor(value))
    for role in (
        QPalette.ColorRole.WindowText,
        QPalette.ColorRole.Text,
        QPalette.ColorRole.ButtonText,
    ):
        pal.setColor(QPalette.ColorGroup.Disabled, role, qcolor(c.ink_soft))
    return pal


def surfaces(theme: Theme) -> dict[str, str]:
    """The tinted backgrounds behind text when the pointer is over something, for the
    contrast checks as well as the stylesheet."""
    c = theme.colors
    return {
        "hover": mix(c.paper_shade, c.accent_warm, 0.14),
        "pressed": mix(c.paper_shade, c.accent, 0.18),
        "checked": mix(c.paper_shade, c.accent, 0.16),
        "menu_selected": mix(c.paper, c.accent, 0.16),
    }


def stylesheet(theme: Theme, scale: float = 1.0) -> str:
    """``scale`` is View > Text Size: text and the padding around it grow together."""

    def px(value: float) -> str:
        return f"{round(value * scale)}px"

    c = theme.colors
    tint = surfaces(theme)
    hover, pressed, checked, menu_sel = (
        tint["hover"],
        tint["pressed"],
        tint["checked"],
        tint["menu_selected"],
    )
    f = theme.fonts
    return f"""
QWidget {{ font-family: "{f.ui}"; font-size: {px(UI_FONT_PX)}; color: {c.ink}; }}
QMainWindow, QDialog {{ background: {c.paper_shade}; }}
QToolTip {{ background: {c.paper}; color: {c.ink}; border: 1px solid {c.rule_strong};
    border-radius: 5px; padding: {px(4)} {px(8)}; }}

QMenuBar {{ background: {c.paper_shade}; padding: 2px 6px; }}
QMenuBar::item {{ padding: {px(5)} {px(10)}; border-radius: 5px; background: transparent; }}
QMenuBar::item:selected {{ background: {hover}; }}
QMenu {{ background: {c.paper}; border: 1px solid {c.rule_fine}; border-radius: 8px;
    padding: 6px; }}
QMenu::item {{ padding: {px(6)} {px(28)} {px(6)} {px(22)}; border-radius: 5px; }}
QMenu::item:selected {{ background: {menu_sel}; color: {c.ink}; }}
QMenu::item:disabled {{ color: {c.ink_soft}; }}
QMenu::separator {{ height: 1px; background: {c.rule_fine}; margin: 5px 8px; }}

QStatusBar {{ background: {c.paper_shade}; color: {c.ink_soft}; }}
QStatusBar QLabel {{ color: {c.ink_soft}; padding: 0 10px; }}

#ToolRail {{ background: {c.paper_shade}; }}
#ToolRail QToolButton {{ border: none; border-radius: {RADIUS + 3}px; margin: 3px 6px;
    padding: 8px; background: transparent; }}
#ToolRail QToolButton:hover {{ background: {hover}; }}
#ToolRail QToolButton:pressed {{ background: {pressed}; }}
#ToolRail QToolButton:checked {{ background: {checked}; }}

#Sidebar, #Sidebar > QWidget > QWidget {{ background: {c.paper_shade}; }}
#Section {{ background: {c.paper}; border-radius: {RADIUS + 1}px; }}
#SectionHeader, #SectionHeader:checked, #SectionHeader:pressed {{ border: none;
    background: transparent; text-align: left;
    font-family: "{f.heading}"; font-size: {px(17)}; font-weight: 600;
    padding: {px(8)} {px(14)} {px(5)}; }}
#SectionHeader:hover {{ color: {c.accent}; background: transparent; }}
#SectionBody QLabel {{ color: {c.ink}; }}
#SectionBody QLabel[role="caption"] {{ color: {c.ink_soft}; }}
#WarningRow {{ border-radius: 5px; border: 1px solid transparent; }}
#WarningRow:hover {{ background: {hover}; }}
#WarningRow:focus {{ border: 1px solid {c.accent}; }}

QLabel[role="caption"] {{ color: {c.ink_soft}; }}
QLabel[role="heading"] {{ font-family: "{f.heading}"; font-size: {px(17)}; font-weight: 600; }}
QLabel[role="error"] {{ color: {c.error}; }}

QLineEdit, QPlainTextEdit, QAbstractSpinBox, QComboBox {{ background: {c.paper};
    border: 1px solid {c.rule_strong}; border-radius: 5px; padding: {px(4)} {px(6)};
    selection-background-color: {c.accent}; selection-color: {c.paper}; }}
QLineEdit:focus, QPlainTextEdit:focus, QAbstractSpinBox:focus, QComboBox:focus {{
    border: 1px solid {c.accent}; }}
/* Numbers are typed, or stepped with the arrow keys and wheel; no tiny arrow buttons. */
QAbstractSpinBox {{ qproperty-buttonSymbols: NoButtons; }}
QComboBox QAbstractItemView {{ background: {c.paper}; border: 1px solid {c.rule_fine};
    selection-background-color: {menu_sel}; selection-color: {c.ink}; }}

QPushButton {{ background: {c.paper}; border: 1px solid {c.rule_strong};
    border-radius: {RADIUS}px; padding: {px(6)} {px(16)}; }}
QPushButton:hover {{ background: {hover}; }}
QPushButton:pressed {{ background: {pressed}; }}
QPushButton:default {{ border: 1px solid {c.accent}; }}
QPushButton:focus {{ border: 1px solid {c.accent}; }}
/* The draft size in the sidebar: a link that opens Resize Draft, no taller than a row of
   text plus the click target minimum (DECISIONS 2026-12-15). */
#size_value, #size_value:pressed {{ border: 1px solid transparent; background: transparent;
    color: {c.accent}; text-decoration: underline; text-align: left;
    padding: 0 {px(2)}; min-height: 24px; }}
#size_value:hover {{ background: {hover}; }}
#size_value:focus {{ border: 1px solid {c.accent}; }}

QScrollBar:vertical {{ background: transparent; width: 12px; margin: 2px; }}
QScrollBar:horizontal {{ background: transparent; height: 12px; margin: 2px; }}
QScrollBar::handle {{ background: {c.rule_strong}; border-radius: 4px; min-height: 28px;
    min-width: 28px; }}
QScrollBar::handle:hover {{ background: {c.ink_soft}; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
QAbstractScrollArea {{ border: none; }}

QMessageBox QLabel {{ color: {c.ink}; }}
"""


def apply_theme(app: QApplication, theme: Theme, scale: float = 1.0) -> None:
    """Fusion style, palette, font, and stylesheet for the whole application.
    ``scale`` is View > Text Size."""
    load_fonts()
    if not isinstance(app.style(), ThrumsStyle):
        app.setStyle(ThrumsStyle())
    app.setPalette(palette(theme))
    base = font(theme.fonts.ui, UI_FONT_PX * scale)
    base.setHintingPreference(QFont.HintingPreference.PreferDefaultHinting)
    app.setFont(base)
    app.setStyleSheet(stylesheet(theme, scale))
