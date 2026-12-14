"""Colors: starter swatches, color-vision-deficiency checks, and color sequences.

Qt-free. The swatch values are design choices in a natural-dye spirit, not dye
standards or yarn colors. ``tests/core/test_colors.py`` checks that they stay
distinguishable under simulated color blindness (SPEC 14.4, stage 8).
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from enum import Enum

import numpy as np
from numpy.typing import NDArray

from thrums.core.model import Color

# Starter swatches offered when adding a color (DECISIONS 2026-12-09).
SWATCHES: tuple[Color, ...] = (
    Color(31, 45, 84, "Indigo"),
    Color(120, 156, 200, "Woad"),
    Color(186, 56, 40, "Madder"),
    Color(226, 162, 154, "Madder Pink"),
    Color(232, 200, 44, "Weld"),
    Color(88, 126, 62, "Weld over Woad"),
    Color(72, 48, 32, "Walnut"),
    Color(206, 140, 70, "Onion Skin"),
    Color(184, 72, 140, "Cochineal"),
    Color(96, 70, 128, "Logwood"),
    Color(234, 226, 206, "Undyed Linen"),
    Color(30, 27, 26, "Black"),
)


# ---------------------------------------------------------------- color vision deficiency


class Deficiency(Enum):
    PROTANOPIA = "protanopia"
    DEUTERANOPIA = "deuteranopia"
    TRITANOPIA = "tritanopia"


# Machado, Oliveira and Fernandes (2009), "A Physiologically-based Model for Simulation
# of Color Vision Deficiency", IEEE TVCG 15(6), Table 1, severity 1.0 (dichromacy):
# https://www.inf.ufrgs.br/~oliveira/pubs_files/CVD_Simulation/CVD_Simulation.html
# The page does not name the color space; they are applied to linear RGB here.
CVD_MATRICES: dict[Deficiency, NDArray[np.float64]] = {
    Deficiency.PROTANOPIA: np.array(
        [
            [0.152286, 1.052583, -0.204868],
            [0.114503, 0.786281, 0.099216],
            [-0.003882, -0.048116, 1.051998],
        ]
    ),
    Deficiency.DEUTERANOPIA: np.array(
        [
            [0.367322, 0.860646, -0.227968],
            [0.280085, 0.672501, 0.047413],
            [-0.011820, 0.042940, 0.968881],
        ]
    ),
    Deficiency.TRITANOPIA: np.array(
        [
            [1.255528, -0.076749, -0.178779],
            [-0.078411, 0.930809, 0.147602],
            [0.004733, 0.691367, 0.303900],
        ]
    ),
}


def _to_linear(c: NDArray[np.float64]) -> NDArray[np.float64]:
    """sRGB (0-1) to linear light (IEC 61966-2-1)."""
    out: NDArray[np.float64] = np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    return out


def _to_srgb(c: NDArray[np.float64]) -> NDArray[np.float64]:
    c = np.clip(c, 0.0, 1.0)
    out: NDArray[np.float64] = np.where(
        c <= 0.0031308, c * 12.92, 1.055 * np.power(c, 1 / 2.4) - 0.055
    )
    return out


def rgb(color: Color) -> NDArray[np.float64]:
    return np.array([color.r, color.g, color.b], dtype=np.float64) / 255.0


def simulate(color: Color, deficiency: Deficiency) -> Color:
    """How ``color`` looks with ``deficiency`` (Machado et al. 2009, severity 1.0)."""
    lin = CVD_MATRICES[deficiency] @ _to_linear(rgb(color))
    r, g, b = (round(float(v) * 255) for v in _to_srgb(lin))
    return Color(r, g, b, color.name)


def to_lab(color: Color) -> NDArray[np.float64]:
    """CIE L*a*b* (D65 white) of an sRGB color."""
    m = np.array(
        [
            [0.4124564, 0.3575761, 0.1804375],
            [0.2126729, 0.7151522, 0.0721750],
            [0.0193339, 0.1191920, 0.9503041],
        ]
    )
    xyz = m @ _to_linear(rgb(color)) / np.array([0.95047, 1.0, 1.08883])
    eps, kappa = 216 / 24389, 24389 / 27
    f = np.where(xyz > eps, np.cbrt(xyz), (kappa * xyz + 16) / 116)
    return np.array([116 * f[1] - 16, 500 * (f[0] - f[1]), 200 * (f[1] - f[2])])


def delta_e(a: Color, b: Color) -> float:
    """CIE76 color difference: about 2.3 is just noticeable; 10 or more is clearly distinct."""
    return float(np.linalg.norm(to_lab(a) - to_lab(b)))


def closest_pair(
    colors: Sequence[Color], deficiency: Deficiency | None = None
) -> tuple[float, int, int]:
    """(difference, i, j) of the two least distinguishable colors, optionally as seen with
    ``deficiency``."""
    seen = [simulate(c, deficiency) if deficiency else c for c in colors]
    best = (float("inf"), -1, -1)
    for i in range(len(seen)):
        for j in range(i + 1, len(seen)):
            d = delta_e(seen[i], seen[j])
            if d < best[0]:
                best = (d, i, j)
    return best


# ---------------------------------------------------------------- color sequences


class SequenceError(ValueError):
    """A color order the user typed could not be read. The message is meant for the user."""


def parse_sequence(text: str, names: Sequence[str]) -> list[int]:
    """Read an order such as "4 Indigo, 2 Madder" or "4 1, 2 3" into palette indices.

    Each part is an optional count (default 1) and a color: its name (case and
    spacing ignored) or its 1-based palette number. Returns one index per thread.
    """
    folded = [" ".join(n.split()).casefold() for n in names]
    out: list[int] = []
    parts = [p.strip() for p in re.split(r"[,;\n]", text) if p.strip()]
    if not parts:
        raise SequenceError("Type a color order, for example: 4 Indigo, 2 Madder")
    for part in parts:
        m = re.fullmatch(r"(?:(\d+)\s*x?\s+)?(.+)", part)
        assert m is not None
        count = int(m.group(1)) if m.group(1) else 1
        color = " ".join(m.group(2).split())
        if count < 1:
            raise SequenceError(f"“{part}”: the count must be at least 1")
        if color.isdigit():
            index = int(color) - 1
            if not 0 <= index < len(names):
                raise SequenceError(f"“{part}”: there is no color {color} in the palette")
        elif color.casefold() in folded:
            index = folded.index(color.casefold())
        else:
            listed = ", ".join(names)
            raise SequenceError(
                f"“{part}”: no palette color is called “{color}”. "
                f"The palette has {listed}; or use a palette number."
            )
        out += [index] * count
    return out


def repeat_to(sequence: Sequence[int], length: int) -> list[int]:
    """``sequence`` repeated (and cut) to exactly ``length`` threads."""
    if not sequence:
        raise ValueError("the color order is empty")
    return [sequence[i % len(sequence)] for i in range(length)]
