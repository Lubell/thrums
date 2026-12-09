"""Qt-side loading of bundled fonts, icons, and textures (SPEC section 10)."""

from __future__ import annotations

from functools import cache

from PySide6.QtCore import QByteArray, QRectF, Qt
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontDatabase,
    QGuiApplication,
    QImage,
    QPainter,
    QPixmap,
)
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QApplication

from thrums.resources import FONTS_DIR, ICONS_DIR, TEXTURES_DIR
from thrums.ui.theme import Fonts

_app: QGuiApplication | None = None


def ensure_app() -> QGuiApplication:
    """The running Qt application, or a headless one for offscreen rendering.

    A full QApplication, so widgets can be created later in the same process.
    """
    global _app
    existing = QGuiApplication.instance()
    if isinstance(existing, QGuiApplication):
        return existing
    _app = QApplication(["thrums", "-platform", "offscreen"])
    return _app


@cache
def load_fonts() -> frozenset[str]:
    """Register every bundled font once; returns the families now available.

    Raises ``RuntimeError`` if a file cannot be loaded, since every render
    depends on these exact fonts.
    """
    ensure_app()
    families: set[str] = set()
    for path in sorted(FONTS_DIR.glob("*.ttf")):
        font_id = QFontDatabase.addApplicationFont(str(path))
        if font_id < 0:
            raise RuntimeError(f"could not load bundled font {path.name}")
        families.update(QFontDatabase.applicationFontFamilies(font_id))
    missing = {Fonts().ui, Fonts().heading, Fonts().numerals} - families
    if missing:
        raise RuntimeError(f"bundled fonts are missing: {', '.join(sorted(missing))}")
    return frozenset(families)


def font(family: str, pixel_size: float, weight: QFont.Weight = QFont.Weight.Normal) -> QFont:
    """A bundled font at an exact pixel size, rendered the same on every machine."""
    load_fonts()
    f = QFont(family)
    f.setPixelSize(max(1, round(pixel_size)))
    f.setWeight(weight)
    f.setHintingPreference(QFont.HintingPreference.PreferNoHinting)
    f.setStyleStrategy(QFont.StyleStrategy.PreferAntialias | QFont.StyleStrategy.NoFontMerging)
    f.setKerning(True)
    return f


def icon_names() -> list[str]:
    return sorted(p.stem for p in ICONS_DIR.glob("*.svg"))


@cache
def _icon_svg(name: str) -> str:
    path = ICONS_DIR / f"{name}.svg"
    if not path.is_file():
        raise KeyError(f"no bundled icon named {name!r}")
    return path.read_text(encoding="utf-8")


def icon_image(name: str, color: str, size: int, dpr: float = 1.0) -> QImage:
    """A bundled icon recolored to ``color`` (a theme hex value), ``size`` logical px square."""
    ensure_app()
    svg = _icon_svg(name).replace("currentColor", color)
    renderer = QSvgRenderer(QByteArray(svg.encode("utf-8")))
    px = max(1, round(size * dpr))
    image = QImage(px, px, QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(Qt.GlobalColor.transparent)
    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    renderer.render(painter, QRectF(0, 0, px, px))
    painter.end()
    image.setDevicePixelRatio(dpr)
    return image


@cache
def paper_grain() -> QImage:
    ensure_app()
    image = QImage(str(TEXTURES_DIR / "paper-grain.png"))
    if image.isNull():
        raise RuntimeError("could not load the paper texture")
    return image


@cache
def paper_grain_pixmap() -> QPixmap:
    """The paper texture as a pixmap, converted once (the canvas paints it often)."""
    return QPixmap.fromImage(paper_grain())


@cache
def paper_tile(paper: str, opacity: float) -> QPixmap:
    """Paper with the grain already blended in (SoftLight at ``opacity``), as an
    opaque tile. Copying it is much cheaper than blending on every repaint."""
    grain = paper_grain()
    tile = QImage(grain.size(), QImage.Format.Format_ARGB32_Premultiplied)
    tile.fill(qcolor(paper))
    painter = QPainter(tile)
    painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SoftLight)
    painter.setOpacity(opacity)
    painter.drawImage(0, 0, grain)
    painter.end()
    return QPixmap.fromImage(tile)


def qcolor(hex_value: str, alpha: float = 1.0) -> QColor:
    c = QColor(hex_value)
    c.setAlphaF(alpha)
    return c
