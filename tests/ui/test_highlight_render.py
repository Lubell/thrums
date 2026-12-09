"""Soft-warning highlights are drawn with hatching and a marker, not color alone."""

from __future__ import annotations

from PySide6.QtGui import QImage, QPainter

from tests.helpers import load_fixture
from thrums.app.highlights import Highlight
from thrums.core.model import Quadrant
from thrums.ui.assets import ensure_app, qcolor
from thrums.ui.layout import Area
from thrums.ui.render import (
    RenderOptions,
    highlight_shapes,
    layout_for,
    paint_draft,
    paint_highlights,
)
from thrums.ui.theme import LIGHT

CELL = 16


def _render(highlights: list[Highlight]) -> QImage:
    ensure_app()
    d = load_fixture("twill_2_2").draft
    opt = RenderOptions(cell=CELL, grain=False)
    lay = layout_for(d, opt)
    img = QImage(
        int(lay.width * CELL), int(lay.height * CELL), QImage.Format.Format_ARGB32_Premultiplied
    )
    img.fill(qcolor(LIGHT.colors.paper))
    qp = QPainter(img)
    paint_draft(qp, d, LIGHT, opt, layout=lay)
    paint_highlights(qp, highlights, LIGHT, opt, layout=lay)
    qp.end()
    return img


def test_highlighted_column_is_hatched_and_others_are_not() -> None:
    d = load_fixture("twill_2_2").draft
    opt = RenderOptions(cell=CELL, grain=False)
    lay = layout_for(d, opt)
    h = Highlight(Quadrant.DRAWDOWN, (), (3,), "end_never_interlaces")
    plain, marked = _render([]), _render([h])
    shapes = highlight_shapes([h], opt, lay)
    (rect,) = shapes.rects
    block = lay[Area.DRAWDOWN]
    assert rect.height() == block.rows * CELL
    assert rect.width() == CELL
    # Somewhere in the column a paper-colored cell now shows two tones: wash and hatch.
    r = rect.toAlignedRect()
    changed = [
        (x, y)
        for x in range(r.left(), r.right())
        for y in range(r.top(), r.bottom())
        if plain.pixel(x, y) != marked.pixel(x, y)
    ]
    assert changed
    tones = {marked.pixel(x, y) for x, y in changed}
    assert len(tones) >= 2  # hatching, not a flat color wash
    # Outside the column and the marker, nothing changes.
    other = rect.translated(2 * CELL, 0).toAlignedRect()
    assert all(
        plain.pixel(x, y) == marked.pixel(x, y)
        for x in range(other.left(), other.right())
        for y in range(other.top(), other.bottom())
    )


def test_marker_sits_by_the_number_and_points_at_the_grid() -> None:
    d = load_fixture("twill_2_2").draft
    opt = RenderOptions(cell=CELL, grain=False)
    lay = layout_for(d, opt)
    h = Highlight(Quadrant.DRAWDOWN, (), (3,), "end_never_interlaces")
    (marker,) = highlight_shapes([h], opt, lay).markers
    band = lay[Area.END_NUMBERS]
    _, dc = band.to_display(3, 0)
    number_cell_x = band.x * CELL + dc * CELL
    assert number_cell_x <= marker.boundingRect().center().x() <= number_cell_x + CELL


def test_highlights_beyond_the_draft_are_ignored() -> None:
    d = load_fixture("twill_2_2").draft
    opt = RenderOptions(cell=CELL, grain=False)
    lay = layout_for(d, opt)
    stale = Highlight(Quadrant.DRAWDOWN, (), (d.num_ends + 5,), "end_never_interlaces")
    assert highlight_shapes([stale], opt, lay).rects == ()
