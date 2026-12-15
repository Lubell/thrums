"""Pictures of a draft as PNG, SVG or PDF files (stage 13).

All three use the renderer the window and the snapshot tests share. Exports
have plain paper (no grain), so SVG and PDF stay vector: their cloth is drawn
with ``RenderOptions.vector``. Thread drawdowns are pictures of threads, so
in SVG and PDF that part is an embedded image.
"""

from __future__ import annotations

import dataclasses
from dataclasses import dataclass
from enum import Enum
from pathlib import Path

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QMarginsF, QRectF, QSize, QSizeF
from PySide6.QtGui import QPageLayout, QPageSize, QPainter, QPdfWriter
from PySide6.QtSvg import QSvgGenerator

from thrums.core.model import Draft
from thrums.io.native import atomic_write_bytes
from thrums.ui.assets import ensure_app
from thrums.ui.render import RenderOptions, image_size, paint_page, png_bytes, render_image
from thrums.ui.theme import LIGHT, Theme

CSS_DPI = 96  # one logical pixel is 1/96 inch, as in SVG and CSS
POINTS_PER_PIXEL = 72 / CSS_DPI
VECTOR_DPR = 2.0  # SVG and PDF rules: fine half a pixel, strong one pixel
PDF_MARGIN_POINTS = 36.0  # half an inch on paper
PDF_MAX_POINTS = 14400.0  # 200 inches, the largest page PDF readers accept
MAX_PNG_SIDE = 32767
MAX_PNG_PIXELS = 200_000_000


class ImageFormat(Enum):
    PNG = "png"
    SVG = "svg"
    PDF = "pdf"

    @property
    def extension(self) -> str:
        return "." + self.value


class Paper(Enum):
    LETTER = "letter"
    A4 = "a4"
    FIT = "fit"  # a page the size of the picture


class ExportError(Exception):
    """The picture could not be made (for example, too large for a PNG)."""


@dataclass(frozen=True)
class ExportSettings:
    format: ImageFormat = ImageFormat.PNG
    options: RenderOptions = dataclasses.field(default_factory=RenderOptions)
    scale: float = 2.0  # PNG: device pixels per logical pixel
    paper: Paper = Paper.LETTER  # PDF only


def format_for(path: Path) -> ImageFormat:
    """The format a file name asks for, from its extension."""
    suffix = path.suffix.lower()
    for fmt in ImageFormat:
        if suffix == fmt.extension:
            return fmt
    raise ExportError(f"{path.name}: the file name must end in .png, .svg or .pdf")


def with_extension(path: Path, fmt: ImageFormat) -> Path:
    """``path``, ending in the format's extension."""
    return (
        path if path.suffix.lower() == fmt.extension else path.with_name(path.name + fmt.extension)
    )


def export_options(settings: ExportSettings) -> RenderOptions:
    """The render options an export uses: plain paper, vector cloth for SVG and PDF, and
    the notation line when the layout and the shed disagree."""
    return dataclasses.replace(
        settings.options,
        grain=False,
        background=True,
        vector=settings.format is not ImageFormat.PNG,
        notation=True,
    )


def png_size(draft: Draft, settings: ExportSettings, theme: Theme = LIGHT) -> tuple[int, int]:
    """Pixel size of a PNG export."""
    width, height = image_size(draft, export_options(settings), theme)
    return round(width * settings.scale), round(height * settings.scale)


def pdf_page_points(
    draft: Draft, settings: ExportSettings, theme: Theme = LIGHT
) -> tuple[float, float, float]:
    """(page width, page height, scale) of a PDF export, in points.

    On paper the picture is turned to match the page's longer side, kept within
    the margins and shrunk if it would not fit (never enlarged). A page the
    size of the picture is shrunk only past what PDF readers accept.
    """
    width, height = image_size(draft, export_options(settings), theme)
    w_pt, h_pt = width * POINTS_PER_PIXEL, height * POINTS_PER_PIXEL
    if settings.paper is Paper.FIT:
        scale = min(1.0, PDF_MAX_POINTS / max(w_pt, h_pt, 1.0))
        return w_pt * scale, h_pt * scale, scale
    size = QPageSize(
        QPageSize.PageSizeId.Letter if settings.paper is Paper.LETTER else QPageSize.PageSizeId.A4
    ).size(QPageSize.Unit.Point)
    short, long = sorted((size.width(), size.height()))
    page_w, page_h = (long, short) if w_pt > h_pt else (short, long)
    room_w, room_h = page_w - 2 * PDF_MARGIN_POINTS, page_h - 2 * PDF_MARGIN_POINTS
    scale = min(1.0, room_w / max(w_pt, 1.0), room_h / max(h_pt, 1.0))
    return page_w, page_h, scale


def export_bytes(draft: Draft, settings: ExportSettings, theme: Theme = LIGHT) -> bytes:
    """The exported file's contents."""
    ensure_app()
    if settings.format is ImageFormat.PNG:
        return _png(draft, settings, theme)
    if settings.format is ImageFormat.SVG:
        return _svg(draft, settings, theme)
    return _pdf(draft, settings, theme)


def export_image(draft: Draft, path: Path, settings: ExportSettings, theme: Theme = LIGHT) -> None:
    """Write the picture to ``path`` (atomically: an old file stays whole on failure)."""
    atomic_write_bytes(path, export_bytes(draft, settings, theme))


def _title(draft: Draft) -> str:
    return draft.meta.title or "Untitled draft"


def _png(draft: Draft, settings: ExportSettings, theme: Theme) -> bytes:
    width, height = png_size(draft, settings, theme)
    if max(width, height) > MAX_PNG_SIDE or width * height > MAX_PNG_PIXELS:
        raise ExportError(
            f"the picture would be {width} x {height} pixels, too large for a PNG file; "
            "choose a smaller cell size or scale, or export SVG or PDF"
        )
    image = render_image(draft, theme, export_options(settings), dpr=settings.scale)
    if image.isNull():
        raise ExportError("there was not enough memory for a picture this large")
    return png_bytes(image)


def _svg(draft: Draft, settings: ExportSettings, theme: Theme) -> bytes:
    options = export_options(settings)
    width, height = image_size(draft, options, theme)
    buffer = QBuffer()
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    generator = QSvgGenerator()
    generator.setOutputDevice(buffer)
    generator.setSize(QSize(width, height))
    generator.setViewBox(QRectF(0, 0, width, height))
    generator.setResolution(CSS_DPI)
    generator.setTitle(_title(draft))
    generator.setDescription("Made with Thrums")
    painter = QPainter(generator)
    try:
        paint_page(painter, draft, theme, options, dpr=VECTOR_DPR)
    finally:
        painter.end()
    return bytes(buffer.data().data())


def _pdf(draft: Draft, settings: ExportSettings, theme: Theme) -> bytes:
    options = export_options(settings)
    width, _ = image_size(draft, options, theme)
    page_w, page_h, scale = pdf_page_points(draft, settings, theme)
    data = QByteArray()
    buffer = QBuffer(data)
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    writer = QPdfWriter(buffer)
    writer.setResolution(CSS_DPI)
    writer.setTitle(_title(draft))
    writer.setCreator("Thrums")
    margin = 0.0 if settings.paper is Paper.FIT else PDF_MARGIN_POINTS
    page = QPageSize(
        QSizeF(page_w, page_h),
        QPageSize.Unit.Point,
        "",
        QPageSize.SizeMatchPolicy.ExactMatch,
    )
    layout = QPageLayout(
        page,
        QPageLayout.Orientation.Portrait,
        QMarginsF(margin, margin, margin, margin),
        QPageLayout.Unit.Point,
    )
    if not writer.setPageLayout(layout):
        raise ExportError("Qt could not set up the PDF page")
    painter = QPainter(writer)
    try:
        room = writer.pageLayout().paintRectPixels(CSS_DPI)
        # Centered across the page, at the top on paper.
        x = max(0.0, (room.width() - width * scale) / 2)
        painter.translate(x, 0.0)
        painter.scale(scale, scale)
        paint_page(painter, draft, theme, options, dpr=VECTOR_DPR)
    finally:
        painter.end()
    buffer.close()
    return bytes(data.data())
