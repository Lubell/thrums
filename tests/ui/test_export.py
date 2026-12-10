"""Stage 13: PNG, SVG and PDF export (``ui/export.py``) and vector cloth in ``ui/render.py``."""

from __future__ import annotations

import dataclasses
import re
import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np
import pytest
from PySide6.QtGui import QImage

from tests.helpers import load_fixture
from thrums.convention import AMERICAN, EUROPEAN
from thrums.core.loom import LoomProfile, LoomType
from thrums.core.model import Color, ControlMode, Draft, PaletteEntry, ShedType
from thrums.ui.export import (
    PDF_MARGIN_POINTS,
    PDF_MAX_POINTS,
    POINTS_PER_PIXEL,
    ExportError,
    ExportSettings,
    ImageFormat,
    Paper,
    export_bytes,
    export_image,
    format_for,
    pdf_page_points,
    png_size,
    with_extension,
)
from thrums.ui.layout import MARGIN, Area, cloth_layout
from thrums.ui.render import DrawdownMode, RenderOptions, image_size, render_image
from thrums.ui.theme import THEMES

SVG = "{http://www.w3.org/2000/svg}"


def _pixels(image: QImage) -> np.ndarray:
    image = image.convertToFormat(QImage.Format.Format_ARGB32)
    data = np.frombuffer(image.constBits(), np.uint8)
    return data.reshape(image.height(), image.width(), 4).astype(int)


def _colorful(name: str) -> Draft:
    """A fixture with five colors spread over its threads, light and dark."""
    draft = load_fixture(name).draft
    extra = [Color(200, 40, 40), Color(30, 90, 200), Color(240, 220, 120)]
    palette = [*draft.palette, *(PaletteEntry(c) for c in extra)]
    rng = np.random.default_rng(7)
    return dataclasses.replace(
        draft,
        palette=palette,
        warp_colors=rng.integers(0, len(palette), draft.num_ends).astype(draft.warp_colors.dtype),
        weft_colors=rng.integers(0, len(palette), draft.num_picks).astype(draft.weft_colors.dtype),
    )


@pytest.mark.parametrize("name", ["twill_2_2", "point_twill", "twill_2_2_liftplan"])
@pytest.mark.parametrize("theme", ["light", "dark"])
@pytest.mark.parametrize("mode", [DrawdownMode.INK, DrawdownMode.COLOR])
@pytest.mark.parametrize("convention", [AMERICAN, EUROPEAN], ids=["american", "european"])
@pytest.mark.parametrize("cell", [8.0, 16.0])
def test_vector_cloth_paints_what_the_window_paints(
    qapp: object, name: str, theme: str, mode: DrawdownMode, convention: object, cell: float
) -> None:
    """SVG and PDF cannot blend, so the vector cloth works out the blended colors itself."""
    draft = _colorful(name)
    options = RenderOptions(drawdown=mode, grain=False, cell=cell, convention=convention)  # type: ignore[arg-type]
    raster = _pixels(render_image(draft, THEMES[theme], options, dpr=2))
    vector = _pixels(
        render_image(draft, THEMES[theme], dataclasses.replace(options, vector=True), dpr=2)
    )
    diff = np.abs(raster - vector).max(axis=2)
    assert (diff > 8).mean() < 0.001, f"{(diff > 8).sum()} pixels differ"


def test_cloth_only_shows_the_drawdown_alone(qapp: object) -> None:
    draft = load_fixture("point_twill").draft
    layout = cloth_layout(draft, AMERICAN)
    assert set(layout.blocks) == {Area.DRAWDOWN}
    assert (layout.width, layout.height) == (
        draft.num_ends + 2 * MARGIN,
        draft.num_picks + 2 * MARGIN,
    )
    options = RenderOptions(cloth_only=True, grain=False)
    image = render_image(draft, THEMES["light"], options)
    assert (image.width(), image.height()) == image_size(draft, options)
    whole = render_image(draft, THEMES["light"], RenderOptions(grain=False))
    assert image.width() < whole.width()
    assert image.height() < whole.height()


def test_cloth_only_follows_the_convention(qapp: object) -> None:
    draft = load_fixture("point_twill").draft
    block = cloth_layout(draft, EUROPEAN)[Area.DRAWDOWN]
    assert block.flip_rows == (not EUROPEAN.picks_top_down)
    assert block.flip_cols == EUROPEAN.end1_right


def test_format_from_the_file_name() -> None:
    assert format_for(Path("a.PNG")) is ImageFormat.PNG
    assert format_for(Path("a.svg")) is ImageFormat.SVG
    assert format_for(Path("a.pdf")) is ImageFormat.PDF
    with pytest.raises(ExportError, match=r"must end in \.png, \.svg or \.pdf"):
        format_for(Path("a.jpg"))
    assert with_extension(Path("cloth"), ImageFormat.SVG) == Path("cloth.svg")
    assert with_extension(Path("cloth.SVG"), ImageFormat.SVG) == Path("cloth.SVG")
    assert with_extension(Path("v1.2"), ImageFormat.PDF) == Path("v1.2.pdf")


def test_png_has_plain_paper_and_the_chosen_scale(qapp: object) -> None:
    draft = load_fixture("twill_2_2").draft
    settings = ExportSettings(ImageFormat.PNG, RenderOptions(header=True), scale=2.0)
    image = QImage.fromData(export_bytes(draft, settings))
    assert (image.width(), image.height()) == png_size(draft, settings)
    w, h = image_size(draft, RenderOptions(header=True))
    assert (image.width(), image.height()) == (2 * w, 2 * h)
    corner = _pixels(image)[-12:, -12:]  # bottom-right margin: paper only
    assert (corner == corner[0, 0]).all(), "no grain texture"


def test_png_too_large_is_refused(qapp: object) -> None:
    loom = LoomProfile("big", LoomType.CUSTOM, 8, 8, ControlMode.TREADLE, ShedType.RISING)
    draft = Draft.new(loom, 600, 40)
    settings = ExportSettings(ImageFormat.PNG, RenderOptions(cell=64), scale=4.0)
    with pytest.raises(ExportError, match="too large for a PNG"):
        export_bytes(draft, settings)


@pytest.mark.parametrize("mode", list(DrawdownMode))
def test_svg_is_vector_except_for_thread_pictures(qapp: object, mode: DrawdownMode) -> None:
    draft = load_fixture("twill_2_2").draft
    options = RenderOptions(drawdown=mode, header=True)
    root = ET.fromstring(export_bytes(draft, ExportSettings(ImageFormat.SVG, options)))
    w, h = image_size(draft, options)
    assert root.get("viewBox") == f"0 0 {w} {h}"
    assert root.findtext(f"{SVG}title") == draft.meta.title
    images = root.findall(f".//{SVG}image")
    assert len(images) == (1 if mode in (DrawdownMode.THREAD, DrawdownMode.FABRIC) else 0)
    assert root.findall(f".//{SVG}path"), "the cloth is drawn as shapes"


def _media_box(pdf: bytes) -> tuple[float, float]:
    boxes = re.findall(rb"/MediaBox \[0 0 ([\d.]+) ([\d.]+)\]", pdf)
    assert len(boxes) == 1, "one page"
    return float(boxes[0][0]), float(boxes[0][1])


@pytest.mark.parametrize(
    ("paper", "short", "long"), [(Paper.LETTER, 612.0, 792.0), (Paper.A4, 595.0, 842.0)]
)
def test_pdf_on_paper_turns_the_page_to_the_picture(
    qapp: object, paper: Paper, short: float, long: float
) -> None:
    wide = load_fixture("twill_2_2").draft  # the header makes it wider than tall
    settings = ExportSettings(ImageFormat.PDF, RenderOptions(header=True), paper=paper)
    pdf = export_bytes(wide, settings)
    assert pdf.startswith(b"%PDF")
    width, height = _media_box(pdf)
    assert (round(width), round(height)) == (round(long), round(short))
    tall = dataclasses.replace(settings, options=RenderOptions(header=False, cloth_only=True))
    loom = LoomProfile("t", LoomType.CUSTOM, 4, 4, ControlMode.TREADLE, ShedType.RISING)
    width, height = _media_box(export_bytes(Draft.new(loom, 4, 60), tall))
    assert (round(width), round(height)) == (round(short), round(long))


def test_pdf_pictures_shrink_to_fit_paper_but_never_grow(qapp: object) -> None:
    loom = LoomProfile("x", LoomType.CUSTOM, 8, 8, ControlMode.TREADLE, ShedType.RISING)
    small = ExportSettings(ImageFormat.PDF, RenderOptions(), paper=Paper.LETTER)
    assert pdf_page_points(Draft.new(loom, 8, 8), small)[2] == 1.0
    big_draft = Draft.new(loom, 400, 300)
    page_w, page_h, scale = pdf_page_points(big_draft, small)
    w, h = image_size(big_draft, RenderOptions())
    assert scale < 1
    assert w * POINTS_PER_PIXEL * scale <= page_w - 2 * PDF_MARGIN_POINTS + 1e-6
    assert h * POINTS_PER_PIXEL * scale <= page_h - 2 * PDF_MARGIN_POINTS + 1e-6


def test_pdf_page_the_size_of_the_picture(qapp: object) -> None:
    draft = load_fixture("point_twill").draft
    settings = ExportSettings(ImageFormat.PDF, RenderOptions(), paper=Paper.FIT)
    w, h = image_size(draft, RenderOptions())
    width, height = _media_box(export_bytes(draft, settings))
    assert width == pytest.approx(w * POINTS_PER_PIXEL, abs=0.01)
    assert height == pytest.approx(h * POINTS_PER_PIXEL, abs=0.01)
    loom = LoomProfile("x", LoomType.CUSTOM, 8, 8, ControlMode.TREADLE, ShedType.RISING)
    huge = Draft.new(loom, 2000, 10)
    page_w, _, scale = pdf_page_points(huge, settings)
    assert page_w == pytest.approx(PDF_MAX_POINTS)
    assert scale < 1


@pytest.mark.parametrize("mode", list(DrawdownMode))
def test_pdf_embeds_a_picture_only_for_threads(qapp: object, mode: DrawdownMode) -> None:
    draft = load_fixture("twill_2_2").draft
    pdf = export_bytes(draft, ExportSettings(ImageFormat.PDF, RenderOptions(drawdown=mode)))
    assert (b"/Subtype /Image" in pdf) == (mode in (DrawdownMode.THREAD, DrawdownMode.FABRIC))


def test_export_image_writes_the_file(qapp: object, tmp_path: Path) -> None:
    draft = load_fixture("twill_2_2").draft
    path = tmp_path / "out.svg"
    path.write_text("old", encoding="utf-8")
    export_image(draft, path, ExportSettings(ImageFormat.SVG))
    assert ET.parse(path).getroot().tag == f"{SVG}svg"
