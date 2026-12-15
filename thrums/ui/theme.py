"""Every color, font, and size the interface uses (SPEC section 10), as plain data.

No other module hard-codes a color. This module does not import Qt, so the
contrast checks run without a display.
"""

from __future__ import annotations

from dataclasses import dataclass, fields

Hex = str  # "#RRGGBB"


@dataclass(frozen=True)
class Colors:
    paper: Hex  # canvas background
    paper_shade: Hex  # panels, sidebars
    ink: Hex  # filled cells, primary text
    ink_soft: Hex  # secondary text, grid numerals
    rule_fine: Hex  # minor grid lines
    rule_strong: Hex  # every Nth grid line
    accent: Hex  # selection, focus, active tool
    accent_warm: Hex  # highlights, hover
    warn: Hex  # SOFT violation highlight (used at low alpha)
    error: Hex  # rejected-edit flash

    def items(self) -> list[tuple[str, Hex]]:
        return [(f.name, getattr(self, f.name)) for f in fields(self)]


@dataclass(frozen=True)
class Fonts:
    """Family names as registered by the bundled font files."""

    ui: str = "IBM Plex Sans"
    heading: str = "Fraunces 72pt Soft"
    numerals: str = "IBM Plex Mono"


@dataclass(frozen=True)
class Theme:
    name: str
    colors: Colors
    fonts: Fonts = Fonts()
    grain_opacity: float = 0.05  # paper texture strength (SPEC: about 3 to 5%)
    warn_alpha: float = 0.28
    # Rules across ink drawdown cells, as how far ink moves toward paper (fine, strong).
    # Kept faint so the grid reads as lying behind the cloth.
    ink_rule_mix: tuple[float, float] = (0.16, 0.26)


LIGHT = Theme(
    name="light",
    colors=Colors(
        paper="#F4EDE1",  # unbleached linen
        paper_shade="#EAE0D0",
        ink="#2F2A26",  # warm near-black, iron-gall brown
        ink_soft="#6B5F55",
        rule_fine="#D8CCBA",
        rule_strong="#B9A88F",
        accent="#3E5C76",  # indigo
        accent_warm="#B5653A",  # madder / rust
        warn="#C9A227",  # weld / ochre
        error="#9E3B2F",
    ),
)

EVENING = Theme(
    name="dark",
    colors=Colors(
        paper="#2A241F",  # walnut
        paper_shade="#332C26",
        ink="#EDE3D2",  # cream
        ink_soft="#B3A592",
        rule_fine="#3F3730",
        rule_strong="#5E5144",
        accent="#7FA2C2",  # indigo, lightened
        accent_warm="#D48B5F",  # madder, lightened
        warn="#DDB847",  # weld, lightened
        error="#E07B69",  # lightened from #D9705F for text on panels (4.5:1)
    ),
)

THEMES: dict[str, Theme] = {"light": LIGHT, "dark": EVENING}


# ---------------------------------------------------------------- contrast (WCAG 2.x)


def rgb(color: Hex) -> tuple[int, int, int]:
    value = color.lstrip("#")
    if len(value) != 6:
        raise ValueError(f"expected #RRGGBB, got {color!r}")
    return int(value[0:2], 16), int(value[2:4], 16), int(value[4:6], 16)


def mix(a: Hex, b: Hex, t: float) -> Hex:
    """The color ``t`` of the way from ``a`` to ``b`` (0 gives ``a``, 1 gives ``b``)."""
    ca, cb = rgb(a), rgb(b)
    r, g, bl = (round(x + (y - x) * t) for x, y in zip(ca, cb, strict=True))
    return f"#{r:02X}{g:02X}{bl:02X}"


def relative_luminance(color: Hex) -> float:
    def channel(c: int) -> float:
        s = c / 255
        return s / 12.92 if s <= 0.04045 else ((s + 0.055) / 1.055) ** 2.4

    r, g, b = (channel(c) for c in rgb(color))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast_ratio(a: Hex, b: Hex) -> float:
    la, lb = sorted((relative_luminance(a), relative_luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


# Pairs that must stay readable (SPEC 14.3): (foreground, background, minimum ratio).
# 4.5 is WCAG AA for text; 3.0 is AA for UI components and graphics.
TEXT = 4.5
GRAPHIC = 3.0
REQUIRED_CONTRAST: tuple[tuple[str, str, float], ...] = (
    ("ink", "paper", TEXT),
    ("ink", "paper_shade", TEXT),
    ("ink_soft", "paper", TEXT),
    ("ink_soft", "paper_shade", TEXT),
    ("accent", "paper", GRAPHIC),
    ("accent", "paper_shade", GRAPHIC),
    ("accent_warm", "paper", GRAPHIC),
    ("error", "paper", TEXT),  # error messages in dialogs are text
    ("error", "paper_shade", TEXT),
)
