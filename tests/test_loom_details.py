"""Loom details in headers, said once (DECISIONS 2026-12-15): a preset's name already
holds its shafts and treadles, so the loom card, image and text headers do not repeat
them. Exported images also carry the notation line when the layout and shed disagree."""

from __future__ import annotations

import dataclasses
from typing import Any

import pytest

from tests.helpers import load_fixture
from thrums.cards import cards_text, loom_cards
from thrums.convention import AMERICAN, EUROPEAN
from thrums.core.loom import load_presets
from thrums.core.model import Draft, ShedType
from thrums.resources import LOOM_PRESETS_DIR
from thrums.textview import describe_loom
from thrums.ui.export import ExportSettings, ImageFormat, export_options
from thrums.ui.render import RenderOptions, _header_text, image_size, notation_line


def _on(name: str) -> Draft:
    preset = load_presets(LOOM_PRESETS_DIR, None).find(name)
    assert preset is not None, name
    return Draft.new(preset.profile, 8, 8)


@pytest.mark.parametrize(
    ("loom", "expected"),
    [
        (
            "Generic jack loom, 4 shafts, 6 treadles",
            "Generic jack loom, 4 shafts, 6 treadles, rising shed, treadling",
        ),
        (
            "Generic computer dobby, 24 shafts",
            "Generic computer dobby, 24 shafts, rising shed, liftplan",
        ),
    ],
)
def test_counts_in_the_loom_name_are_not_repeated(loom: str, expected: str) -> None:
    draft = _on(loom)
    assert describe_loom(draft) == expected
    assert loom_cards(draft).loom == expected
    assert expected in cards_text(loom_cards(draft))
    _, detail = _header_text(draft)
    assert detail.startswith(expected + " · ")
    assert detail.count("shafts") == 1


def test_counts_missing_from_the_name_are_added() -> None:
    draft = load_fixture("twill_2_2").draft
    loom = draft.loom
    draft.loom = dataclasses.replace(loom, name="Loom with 24 shafts in the shed")
    text = describe_loom(draft)
    assert f", {loom.num_shafts} shafts, {loom.num_treadles} treadles," in text  # 4 is not 24
    draft.loom = dataclasses.replace(loom, name="")
    assert describe_loom(draft).startswith(f"floor jack, {loom.num_shafts} shafts, ")


# ---------------------------------------------------------------- the notation line


@pytest.mark.parametrize(
    ("convention", "shed", "fixture", "line"),
    [
        (AMERICAN, ShedType.RISING, "twill_2_2", None),
        (AMERICAN, ShedType.SINKING, "twill_2_2", "Filled tie-up squares: shafts that rise"),
        (EUROPEAN, ShedType.RISING, "twill_2_2", "Filled tie-up squares: shafts that sink"),
        (EUROPEAN, ShedType.SINKING, "twill_2_2", None),
        (
            AMERICAN,
            ShedType.SINKING,
            "twill_2_2_liftplan",
            "Filled liftplan squares: shafts that rise",
        ),
    ],
)
def test_the_notation_line_says_what_filled_squares_mean(
    convention: Any, shed: ShedType, fixture: str, line: str | None, qapp: object
) -> None:
    draft = load_fixture(fixture).draft
    draft.loom = dataclasses.replace(draft.loom, shed_type=shed)
    options = RenderOptions(convention=convention, notation=True)
    assert notation_line(draft, options) == line
    plain = dataclasses.replace(options, notation=False)
    assert notation_line(draft, plain) is None
    # The image grows by the line's band only when there is a line.
    taller = image_size(draft, options)[1] - image_size(draft, plain)[1]
    assert taller == (0 if line is None else 30)


def test_exports_carry_the_notation_line_but_not_for_the_cloth_alone(qapp: object) -> None:
    draft = load_fixture("twill_2_2").draft
    draft.loom = dataclasses.replace(draft.loom, shed_type=ShedType.SINKING)
    for fmt in ImageFormat:
        options = export_options(ExportSettings(fmt, RenderOptions(header=False)))
        assert notation_line(draft, options) == "Filled tie-up squares: shafts that rise"
    cloth = export_options(ExportSettings(ImageFormat.PNG, RenderOptions(cloth_only=True)))
    assert notation_line(draft, cloth) is None


def test_the_notation_line_is_painted_below_the_drawing(qapp: object) -> None:
    from thrums.ui.render import render_image
    from thrums.ui.theme import LIGHT

    draft = load_fixture("twill_2_2").draft
    draft.loom = dataclasses.replace(draft.loom, shed_type=ShedType.SINKING)
    options = RenderOptions(notation=True, grain=False)
    plain = render_image(draft, LIGHT, dataclasses.replace(options, notation=False))
    image = render_image(draft, LIGHT, options)
    assert image.height() == plain.height() + 30
    band = [
        image.pixelColor(x, y).lightness()
        for y in range(plain.height(), image.height())
        for x in range(image.width())
    ]
    assert min(band) < 100  # dark text in the band
    # Above the band the picture is the same as without the line.
    assert all(
        image.pixelColor(x, y) == plain.pixelColor(x, y)
        for y in range(0, plain.height(), 7)
        for x in range(0, plain.width(), 7)
    )
