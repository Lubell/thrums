"""Offscreen rendering: cell-by-cell correctness for every convention, and snapshots."""

from __future__ import annotations

import dataclasses
import itertools

import numpy as np
import pytest
from PySide6.QtCore import QRect
from PySide6.QtGui import QColor, QImage, QPainter

from tests.helpers import load_fixture
from tests.ui.snapshots import assert_snapshot, pixels
from thrums.convention import AMERICAN, EUROPEAN, Convention
from thrums.core.drawdown import color_drawdown, compute_drawdown
from thrums.core.model import Color, Draft, PaletteEntry, ShedType, resize
from thrums.resources import FONTS_DIR, ICONS_DIR, LICENSES_DIR
from thrums.ui.assets import icon_image, icon_names, load_fonts
from thrums.ui.layout import Area
from thrums.ui.render import (
    CellStyle,
    DrawdownMode,
    RenderOptions,
    image_size,
    layout_for,
    paint_draft,
    render_image,
)
from thrums.ui.theme import EVENING, LIGHT, THEMES, Theme, mix, rgb

FIXTURES = ["plain_weave", "twill_2_2", "point_twill", "twill_2_2_liftplan", "twill_2_2_sinking"]
CONVENTIONS = [
    Convention(above, right, top, filled)
    for above, right, top, filled in itertools.product(
        (True, False), (True, False), (True, False), ShedType
    )
]
PLAIN = RenderOptions(cell=12, grain=False)


def twill_sample(ends: int = 24, picks: int = 24) -> Draft:
    """The 2/2 twill fixture repeated to a size that shows the look of a real draft."""
    draft = resize(load_fixture("twill_2_2").draft, num_ends=ends, num_picks=picks)
    draft.threading[:] = False
    draft.threading[np.arange(ends), np.arange(ends) % 4] = True
    draft.treadling[:] = False
    draft.treadling[np.arange(picks), np.arange(picks) % 4] = True
    return draft


def striped(draft: Draft) -> Draft:
    """Indigo and madder warp stripes, linen weft, for color mode."""
    d = draft.copy()
    d.palette = [
        PaletteEntry(Color(62, 92, 118, "Indigo")),
        PaletteEntry(Color(232, 222, 204, "Linen")),
        PaletteEntry(Color(181, 101, 58, "Madder")),
    ]
    d.warp_colors = np.where((np.arange(d.num_ends) // 4) % 3 == 2, 2, 0).astype(np.intp)
    d.weft_colors = np.ones(d.num_picks, dtype=np.intp)
    return d


def _center(
    image_px: np.ndarray, options: RenderOptions, draft: Draft, area: Area, r: int, c: int
) -> tuple[int, int, int]:
    block = layout_for(draft, options)[area]
    dr, dc = block.to_display(r, c)
    s = options.cell
    x = round(block.x * s) + dc * s + s / 2
    y = round(block.y * s) + dr * s + s / 2
    b, g, rr, _ = image_px[int(y), int(x)]
    return int(rr), int(g), int(b)


def _close(actual: tuple[int, int, int], hex_value: str, tol: int = 3) -> bool:
    return all(abs(a - e) <= tol for a, e in zip(actual, rgb(hex_value), strict=True))


# ---------------------------------------------------------------- correctness


@pytest.mark.parametrize("name", FIXTURES)
@pytest.mark.parametrize("convention", CONVENTIONS, ids=lambda c: repr(c)[10:].replace(" ", ""))
def test_every_cell_is_drawn_where_the_layout_says(
    qapp: object, name: str, convention: Convention
) -> None:
    draft = load_fixture(name).draft
    options = dataclasses.replace(PLAIN, convention=convention)
    px = pixels(render_image(draft, LIGHT, options))
    ink, paper = LIGHT.colors.ink, LIGHT.colors.paper

    def check(area: Area, grid: np.ndarray) -> None:
        for r, c in np.ndindex(grid.shape):
            got = _center(px, options, draft, area, r, c)
            assert _close(got, ink if grid[r, c] else paper), (area, r, c, got)

    check(Area.THREADING, draft.threading)
    check(Area.DRAWDOWN, compute_drawdown(draft))
    shed = draft.loom.shed_type
    if draft.num_treadles:
        check(Area.TIEUP, convention.displayed_selection(draft.tieup, shed))
        check(Area.TREADLING, draft.treadling)
    else:
        check(Area.LIFTPLAN, convention.displayed_selection(draft.liftplan, shed))


@pytest.mark.parametrize("convention", [AMERICAN, EUROPEAN], ids=["american", "european"])
def test_color_drawdown_shows_the_visible_thread(qapp: object, convention: Convention) -> None:
    draft = striped(twill_sample(12, 8))
    options = dataclasses.replace(PLAIN, convention=convention, drawdown=DrawdownMode.COLOR)
    px = pixels(render_image(draft, LIGHT, options))
    idx = color_drawdown(draft, compute_drawdown(draft))
    for r, c in np.ndindex(idx.shape):
        e = draft.palette[idx[r, c]].color
        got = _center(px, options, draft, Area.DRAWDOWN, r, c)
        assert all(abs(a - b) <= 3 for a, b in zip(got, (e.r, e.g, e.b), strict=True))


@pytest.mark.parametrize("dpr", [1.0, 1.5, 2.0])
@pytest.mark.parametrize("header", [False, True])
def test_image_size(qapp: object, dpr: float, header: bool) -> None:
    draft = load_fixture("twill_2_2").draft
    options = RenderOptions(header=header)
    w, h = image_size(draft, options)
    image = render_image(draft, LIGHT, options, dpr)
    assert (image.width(), image.height()) == (round(w * dpr), round(h * dpr))
    assert image.devicePixelRatio() == dpr


def test_empty_draft_renders(qapp: object) -> None:
    draft = Draft.new(load_fixture("twill_2_2").draft.loom, 0, 0)
    image = render_image(draft, LIGHT, RenderOptions(header=True))
    assert not image.isNull()


def test_painting_respects_the_clip(qapp: object) -> None:
    """The canvas repaints only exposed regions; nothing outside the clip changes."""
    draft = twill_sample(8, 8)
    w, h = image_size(draft, PLAIN)
    image = QImage(w, h, QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(QColor(255, 0, 255))
    painter = QPainter(image)
    painter.setClipRect(QRect(10, 10, 30, 30))
    paint_draft(painter, draft, LIGHT, PLAIN)
    painter.end()
    px = pixels(image)
    outside = np.ones(px.shape[:2], dtype=bool)
    outside[10:40, 10:40] = False
    magenta = np.array([255, 0, 255, 255], dtype=np.uint8)  # B, G, R, A
    assert (px[outside] == magenta).all()
    assert not (px[10:40, 10:40] == magenta).all(axis=-1).any()


def test_strong_rules_count_from_end_1(qapp: object) -> None:
    """With end 1 on the right, the strong rule after end 4 is 4 cells from the right edge."""
    draft = twill_sample(8, 4)
    options = dataclasses.replace(PLAIN, numbers=False, colors=False)
    px = pixels(render_image(draft, LIGHT, options))
    block = layout_for(draft, options)[Area.THREADING]
    s = int(options.cell)
    x0, y = round(block.x * s), round(block.y * s) + s // 2
    strong_x = x0 + 4 * s  # 8 ends: boundary after end 4 is in the middle either way
    assert _close(_bgr(px[y, strong_x]), LIGHT.colors.rule_strong)
    draft6 = twill_sample(6, 4)
    px6 = pixels(render_image(draft6, LIGHT, options))
    # 6 ends, end 1 at the right: the strong rule is 4 cells from the right, 2 from the left.
    assert _close(_bgr(px6[y, x0 + 2 * s]), LIGHT.colors.rule_strong)
    assert _close(_bgr(px6[y, x0 + 4 * s]), LIGHT.colors.rule_fine)


def _bgr(p: np.ndarray) -> tuple[int, int, int]:
    return int(p[2]), int(p[1]), int(p[0])


# ---------------------------------------------------------------- assets


def test_bundled_fonts_load(qapp: object) -> None:
    families = load_fonts()
    assert {LIGHT.fonts.ui, LIGHT.fonts.heading, LIGHT.fonts.numerals} <= families


def test_every_bundled_asset_has_a_license() -> None:
    licenses = {p.name for p in LICENSES_DIR.iterdir()}
    for font_file in FONTS_DIR.glob("*.ttf"):
        prefix = "IBM-Plex" if font_file.name.startswith("IBMPlex") else font_file.name[:8]
        assert any(name.startswith(prefix) for name in licenses), font_file.name
    assert any(ICONS_DIR.glob("*.svg"))
    assert "Phosphor-MIT.txt" in licenses
    for name in licenses:
        assert (LICENSES_DIR / name).read_text(encoding="utf-8").strip()


@pytest.mark.parametrize("name", ["pencil-simple", "eraser", "eyedropper", "paint-bucket"])
@pytest.mark.parametrize("t", [LIGHT, EVENING], ids=["light", "dark"])
def test_icons_take_the_theme_color(qapp: object, name: str, t: Theme) -> None:
    image = icon_image(name, t.colors.accent, 24, dpr=2.0)
    assert (image.width(), image.height()) == (48, 48)
    px = pixels(image)
    solid = px[px[..., 3] == 255]
    assert len(solid) > 20
    assert all(_close(_bgr(p), t.colors.accent, tol=1) for p in solid)


def test_tool_icons_exist() -> None:
    names = set(icon_names())
    assert {"pencil-simple", "eraser", "selection", "paint-bucket", "eyedropper"} <= names


def test_unknown_icon(qapp: object) -> None:
    with pytest.raises(KeyError, match="no bundled icon named 'nope'"):
        icon_image("nope", LIGHT.colors.ink, 16)


# ---------------------------------------------------------------- snapshots
# Reference renders for human review (stage 5) and regression checks.

SNAPSHOTS: dict[str, tuple[str, Theme, RenderOptions, float]] = {
    "twill-light-1x": ("twill", LIGHT, RenderOptions(header=True), 1.0),
    "twill-light-2x": ("twill", LIGHT, RenderOptions(header=True), 2.0),
    "twill-dark-1x": ("twill", EVENING, RenderOptions(header=True), 1.0),
    "twill-dark-2x": ("twill", EVENING, RenderOptions(header=True), 2.0),
    "twill-european-light-1x": (
        "twill",
        LIGHT,
        RenderOptions(header=True, convention=EUROPEAN),
        1.0,
    ),
    "fixture-twill-light-2x": ("twill_2_2", LIGHT, RenderOptions(cell=20), 2.0),
    "fixture-liftplan-dark-1x": ("twill_2_2_liftplan", EVENING, RenderOptions(cell=20), 1.0),
    "fixture-sinking-light-1x": ("twill_2_2_sinking", LIGHT, RenderOptions(cell=20), 1.0),
    "styles-light-1x": (
        "point_twill",
        LIGHT,
        RenderOptions(
            cell=22,
            threading_style=CellStyle.NUMERAL,
            tieup_style=CellStyle.DOT,
            treadling_style=CellStyle.MARK,
        ),
        1.0,
    ),
    "color-light-1x": (
        "striped",
        LIGHT,
        RenderOptions(header=True, drawdown=DrawdownMode.COLOR),
        1.0,
    ),
    "color-dark-2x": ("striped", EVENING, RenderOptions(drawdown=DrawdownMode.COLOR), 2.0),
    "thread-light-1x": (
        "striped",
        LIGHT,
        RenderOptions(header=True, drawdown=DrawdownMode.THREAD),
        1.0,
    ),
    "thread-dark-2x": ("striped", EVENING, RenderOptions(drawdown=DrawdownMode.THREAD), 2.0),
}


def _snapshot_draft(source: str) -> Draft:
    if source == "twill":
        return twill_sample()
    if source == "striped":
        d = striped(twill_sample())
        d.meta.title = "Striped twill"
        return d
    return load_fixture(source).draft


@pytest.mark.parametrize("name", list(SNAPSHOTS))
def test_snapshot(qapp: object, request: pytest.FixtureRequest, name: str) -> None:
    source, t, options, dpr = SNAPSHOTS[name]
    assert t in THEMES.values()
    assert_snapshot(render_image(_snapshot_draft(source), t, options, dpr), name, request)


@pytest.mark.parametrize("t", [LIGHT, EVENING], ids=["light", "dark"])
def test_faint_rules_run_behind_ink_drawdown_cells(qapp: object, t: Theme) -> None:
    """Review of stage 5: rules show faintly across ink, and paper cells are untouched.

    The cloth is drawn in Light's colors in every theme, dark on light (DECISIONS
    2026-12-18): in Evening too, raised warp is dark, not the theme's cream ink.
    """
    cloth = LIGHT
    draft = twill_sample(8, 8)
    options = dataclasses.replace(PLAIN, numbers=False, colors=False)
    px = pixels(render_image(draft, t, options))
    block = layout_for(draft, options)[Area.DRAWDOWN]
    s = int(options.cell)
    x0, y0 = round(block.x * s), round(block.y * s)
    dd = compute_drawdown(draft)
    fine_t, _ = cloth.ink_rule_mix
    expected_ink_rule = mix(cloth.colors.ink, cloth.colors.paper, fine_t)
    checked_ink = checked_paper = 0
    for r, c in np.ndindex(dd.shape):
        dr, dc = block.to_display(r, c)
        middle = _bgr(px[y0 + dr * s + s // 2, x0 + dc * s + s // 2])
        assert _close(middle, cloth.colors.ink if dd[r, c] else cloth.colors.paper), (r, c)
        # The fine rule on the left edge of a cell whose left neighbor has the same state.
        if dc == 0 or (dc % 4) == 0:
            continue
        lr, lc = block.to_data(dr, dc - 1)
        if dd[lr, lc] != dd[r, c]:
            continue
        got = _bgr(px[y0 + dr * s + s // 2, x0 + dc * s])
        if dd[r, c]:
            assert _close(got, expected_ink_rule), (r, c, got)
            checked_ink += 1
        else:
            assert _close(got, cloth.colors.rule_fine), (r, c, got)
            checked_paper += 1
    assert checked_ink
    assert checked_paper


@pytest.mark.parametrize(
    "convention", CONVENTIONS[::3], ids=lambda c: repr(c)[10:].replace(" ", "")
)
@pytest.mark.parametrize("drawdown", list(DrawdownMode))
def test_clipped_painting_matches_the_full_render(
    qapp: object, convention: Convention, drawdown: DrawdownMode
) -> None:
    """Painting only a clip region gives exactly the pixels of a full render there."""
    draft = striped(twill_sample(20, 18))
    options = RenderOptions(cell=14, convention=convention, drawdown=drawdown, grain=False)
    full = pixels(render_image(draft, LIGHT, options))
    w, h = image_size(draft, options)
    for clip in (QRect(37, 41, 90, 70), QRect(w - 80, h - 60, 80, 60), QRect(0, 0, 25, h)):
        image = QImage(w, h, QImage.Format.Format_ARGB32_Premultiplied)
        image.fill(QColor(LIGHT.colors.paper))
        painter = QPainter(image)
        painter.setClipRect(clip)
        paint_draft(painter, draft, LIGHT, options, drawdown=compute_drawdown(draft))
        painter.end()
        part = pixels(image)
        x0, y0, x1, y1 = clip.left(), clip.top(), clip.right() + 1, clip.bottom() + 1
        assert np.array_equal(part[y0:y1, x0:x1], full[y0:y1, x0:x1]), clip


@pytest.mark.parametrize("t", [LIGHT, EVENING], ids=["light", "dark"])
@pytest.mark.parametrize("cell", [8, 16])
def test_color_drawdown_of_paper_colored_cloth_stays_visible(
    qapp: object, t: Theme, cell: int
) -> None:
    """Stage 6 review: a new draft (all weft, weft the color of the paper) must not vanish."""
    draft = Draft.new(load_fixture("twill_2_2").draft.loom, 6, 6)
    paper = rgb(t.colors.paper)
    draft.palette = [
        PaletteEntry(Color(*rgb(t.colors.ink), "Dark")),
        PaletteEntry(Color(*paper, "Same as paper")),
    ]
    options = RenderOptions(
        cell=cell, drawdown=DrawdownMode.COLOR, numbers=False, colors=False, grain=False
    )
    px = pixels(render_image(draft, t, options))
    block = layout_for(draft, options)[Area.DRAWDOWN]
    x0, y0 = round(block.x * cell), round(block.y * cell)
    x1, y1 = x0 + block.cols * cell, y0 + block.rows * cell
    # The edge just outside the cloth is drawn.
    mid = cell // 2  # sample mid-cell, away from crossing grid lines
    assert _close(_bgr(px[y0 + mid, x0 - 1]), t.colors.rule_strong)
    assert _close(_bgr(px[y1, x0 + mid]), t.colors.rule_strong)
    assert _close(_bgr(px[y0 + mid, x1]), t.colors.rule_strong)
    if cell >= 12:  # zoomed in: the grid shows across the cloth too
        assert _close(_bgr(px[y0 + cell // 2, x0 + cell]), t.colors.rule_fine, tol=6)
