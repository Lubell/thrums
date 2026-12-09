"""Theme data: contrast (SPEC 14.3), and no colors hard-coded outside theme.py."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from thrums.ui import theme
from thrums.ui.theme import (
    EVENING,
    LIGHT,
    REQUIRED_CONTRAST,
    THEMES,
    Theme,
    contrast_ratio,
    mix,
    relative_luminance,
    rgb,
)

UI_DIR = Path(theme.__file__).parent


def test_wcag_reference_values() -> None:
    assert contrast_ratio("#000000", "#FFFFFF") == pytest.approx(21.0)
    assert contrast_ratio("#777777", "#FFFFFF") == pytest.approx(4.48, abs=0.01)
    assert relative_luminance("#FFFFFF") == pytest.approx(1.0)
    assert contrast_ratio("#123456", "#123456") == pytest.approx(1.0)


@pytest.mark.parametrize("t", list(THEMES.values()), ids=list(THEMES))
@pytest.mark.parametrize(("fg", "bg", "minimum"), REQUIRED_CONTRAST)
def test_theme_contrast(t: Theme, fg: str, bg: str, minimum: float) -> None:
    ratio = contrast_ratio(getattr(t.colors, fg), getattr(t.colors, bg))
    assert ratio >= minimum, f"{t.name}: {fg} on {bg} is {ratio:.2f}:1, needs {minimum}:1"


@pytest.mark.parametrize("t", list(THEMES.values()), ids=list(THEMES))
def test_tokens_are_hex_colors(t: Theme) -> None:
    for name, value in t.colors.items():
        assert re.fullmatch(r"#[0-9A-F]{6}", value), (name, value)
        rgb(value)


def test_spec_light_palette() -> None:
    """SPEC section 10 starting values for the light theme."""
    c = LIGHT.colors
    assert (c.paper, c.paper_shade, c.ink, c.ink_soft) == (
        "#F4EDE1",
        "#EAE0D0",
        "#2F2A26",
        "#6B5F55",
    )
    assert (c.rule_fine, c.rule_strong) == ("#D8CCBA", "#B9A88F")
    assert (c.accent, c.accent_warm, c.warn, c.error) == (
        "#3E5C76",
        "#B5653A",
        "#C9A227",
        "#9E3B2F",
    )


def test_evening_theme_basics() -> None:
    assert EVENING.colors.paper == "#2A241F"
    assert EVENING.colors.ink == "#EDE3D2"
    assert THEMES == {"light": LIGHT, "dark": EVENING}


def test_rules_are_quiet_but_ordered() -> None:
    """Fine rules stay subtle; strong rules are visibly stronger (not uniform mid-gray)."""
    for t in THEMES.values():
        c = t.colors
        fine, strong = contrast_ratio(c.rule_fine, c.paper), contrast_ratio(c.rule_strong, c.paper)
        assert 1.15 < fine < strong < 3.0


def test_no_hard_coded_colors_outside_theme() -> None:
    pattern = re.compile(r"[\"']#[0-9A-Fa-f]{6}[\"']|QColor\(\s*\d")
    offenders = [
        f"{path.name}:{n}"
        for path in sorted(UI_DIR.rglob("*.py"))
        if path.name != "theme.py"
        for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1)
        if pattern.search(line)
    ]
    assert offenders == []


def test_mix() -> None:
    assert mix("#000000", "#FFFFFF", 0.0) == "#000000"
    assert mix("#000000", "#FFFFFF", 1.0) == "#FFFFFF"
    assert mix("#102030", "#304050", 0.5) == "#203040"
