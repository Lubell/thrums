"""Swatches, the color-blind check (SPEC 14.4, stage 8), and color sequences."""

from __future__ import annotations

import numpy as np
import pytest

from thrums.core.colors import (
    CVD_MATRICES,
    SWATCHES,
    Deficiency,
    SequenceError,
    closest_pair,
    delta_e,
    parse_sequence,
    repeat_to,
    simulate,
)
from thrums.core.model import Color, default_palette
from thrums.ui.theme import THEMES

# CIE76: about 2.3 is just noticeable; 10 or more is clearly distinct.
DISTINCT = 10.0
VIEWS = [None, *Deficiency]


def _c(hex_color: str) -> Color:
    h = hex_color.lstrip("#")
    return Color(int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


def _over(fg: Color, bg: Color, alpha: float) -> Color:
    def blend(f: int, b: int) -> int:
        return round(alpha * f + (1 - alpha) * b)

    return Color(blend(fg.r, bg.r), blend(fg.g, bg.g), blend(fg.b, bg.b))


def _seen(c: Color, d: Deficiency | None) -> Color:
    return simulate(c, d) if d else c


@pytest.mark.parametrize("deficiency", list(Deficiency))
def test_matrices_keep_neutral_colors(deficiency: Deficiency) -> None:
    # Each published row sums to 1, so white and grays look the same to everyone.
    assert np.allclose(CVD_MATRICES[deficiency].sum(axis=1), 1.0, atol=1e-5)
    for v in (0, 128, 255):
        assert delta_e(simulate(Color(v, v, v), deficiency), Color(v, v, v)) < 1.0


def test_simulation_merges_red_and_green_for_red_green_deficiencies() -> None:
    red, green = Color(200, 40, 40), Color(60, 140, 40)
    normal = delta_e(red, green)
    for d in (Deficiency.PROTANOPIA, Deficiency.DEUTERANOPIA):
        assert delta_e(simulate(red, d), simulate(green, d)) < normal / 2


@pytest.mark.parametrize("deficiency", VIEWS, ids=lambda d: d.value if d else "normal")
def test_swatches_stay_distinct(deficiency: Deficiency | None) -> None:
    difference, i, j = closest_pair(SWATCHES, deficiency)
    assert difference >= DISTINCT, f"{SWATCHES[i].name} and {SWATCHES[j].name}: {difference:.1f}"


def test_swatches_are_named_and_unique() -> None:
    names = [c.name for c in SWATCHES]
    assert all(names)
    assert len(set(names)) == len(names) == 12


@pytest.mark.parametrize("deficiency", VIEWS, ids=lambda d: d.value if d else "normal")
def test_default_palette_stays_distinct(deficiency: Deficiency | None) -> None:
    colors = [e.color for e in default_palette()]
    assert closest_pair(colors, deficiency)[0] >= DISTINCT


@pytest.mark.parametrize("theme", list(THEMES))
@pytest.mark.parametrize("deficiency", VIEWS, ids=lambda d: d.value if d else "normal")
def test_highlights_stay_visible(theme: str, deficiency: Deficiency | None) -> None:
    t = THEMES[theme]
    c = t.colors
    paper = _c(c.paper)
    wash = _over(_c(c.warn), paper, t.warn_alpha)
    pairs = {
        "warning wash on paper": (wash, paper),
        "warning marker on paper": (_c(c.warn), paper),
        "revealed outline against the warning": (_c(c.accent_warm), _c(c.warn)),
        "refused-edit flash on paper": (_c(c.error), paper),
    }
    for what, (a, b) in pairs.items():
        diff = delta_e(_seen(a, deficiency), _seen(b, deficiency))
        assert diff >= DISTINCT, f"{theme}: {what} differs by only {diff:.1f}"


NAMES = ["Indigo", "Undyed Linen", "Madder Pink"]


def test_parse_sequence_by_name_and_number() -> None:
    assert parse_sequence("4 Indigo, 2 undyed  linen", NAMES) == [0, 0, 0, 0, 1, 1]
    assert parse_sequence("2 3; 1 1", NAMES) == [2, 2, 0]
    assert parse_sequence("Madder Pink, 2x Indigo", NAMES) == [2, 0, 0]


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("", "Type a color order"),
        ("4 Woad", "no palette color is called “Woad”"),
        ("2 9", "there is no color 9"),
        ("0 Indigo", "at least 1"),
    ],
)
def test_parse_sequence_explains_problems(text: str, message: str) -> None:
    with pytest.raises(SequenceError, match=message):
        parse_sequence(text, NAMES)


def test_repeat_to() -> None:
    assert repeat_to([0, 0, 1], 7) == [0, 0, 1, 0, 0, 1, 0]
    assert repeat_to([2], 3) == [2, 2, 2]
    with pytest.raises(ValueError, match="empty"):
        repeat_to([], 3)
