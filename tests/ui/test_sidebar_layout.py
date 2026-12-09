"""The sidebar grows with its content: wrapped text is never squeezed or clipped."""

from __future__ import annotations

from PySide6.QtWidgets import QScrollArea, QVBoxLayout, QWidget
from pytestqt.qtbot import QtBot

from tests.ui.gui import open_window
from thrums.core.colors import SWATCHES
from thrums.core.loom import LoomProfile, LoomType
from thrums.core.model import Draft, PaletteEntry
from thrums.ui.application import ThrumsApp
from thrums.ui.widgets import WrappedLabel

LONG = "Picks 2-10, 12-20, 22-30 raise no shafts, so the weft does not interlace. " * 3


def _many_warnings() -> Draft:
    d = Draft.new(LoomProfile.of_type(LoomType.FLOOR_JACK, 8, 10), 30, 30)
    for e in range(0, 30, 3):
        d.threading[e, e % 8] = True
    for p in range(0, 30, 2):
        d.treadling[p, p % 10] = True
    d.tieup[0, 0] = True
    d.palette = [PaletteEntry(c) for c in SWATCHES]
    return d


def test_wrapped_label_claims_its_height_in_a_scroll_area(qtbot: QtBot) -> None:
    area = QScrollArea()
    area.setWidgetResizable(True)
    inner = QWidget()
    col = QVBoxLayout(inner)
    label = WrappedLabel(LONG)
    col.addWidget(label)
    col.addStretch(1)
    area.setWidget(inner)
    qtbot.addWidget(area)
    area.resize(180, 60)  # far too short: the content must scroll, not squeeze
    area.show()
    qtbot.waitExposed(area)
    qtbot.wait(20)
    assert label.height() >= label.heightForWidth(label.width())
    assert inner.height() > area.viewport().height()


def test_sidebar_rows_are_never_squeezed(thrums_app: ThrumsApp, qtbot: QtBot) -> None:
    w = open_window(thrums_app, qtbot, _many_warnings())
    w.refresh_warnings()
    for height in (760, 420):
        w.resize(1100, height)
        qtbot.wait(30)
        side = w.sidebar
        rows = side.warnings.rows
        assert len(rows) >= 3
        for row in rows:
            assert row.text.height() >= row.text.heightForWidth(row.text.width())
        # Nothing is wider than the visible part of the sidebar (no clipped buttons).
        inner = side.widget()
        assert inner is not None
        assert inner.width() <= side.viewport().width()
        assert inner.minimumSizeHint().width() <= side.viewport().width()


def test_palette_chips_wrap_to_the_sidebar(thrums_app: ThrumsApp, qtbot: QtBot) -> None:
    w = open_window(thrums_app, qtbot, _many_warnings())
    qtbot.wait(30)
    panel = w.sidebar.palette_panel
    assert len(panel.chips) == 12
    right = max(c.geometry().right() for c in panel.chips)
    assert right <= panel.grid_host.width()
    assert panel.chips[0].geometry().left() == 0  # packed to the left, not spread out
