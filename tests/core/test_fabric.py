"""Stage 17: thread cover for the fabric simulation (``core/fabric.py``)."""

from __future__ import annotations

import math

import numpy as np
import pytest

from tests.helpers import load_fixture
from thrums.core.fabric import (
    DEFAULT_COVER,
    MIN_COVER,
    cover_text,
    thread_cover,
    yarn_diameter_cm,
)
from thrums.core.model import Draft, PaletteEntry
from thrums.core.sett import threads_per_inch
from thrums.core.yarn import CountSystem, Fiber, Yarn, YarnCount

COTTON = Yarn("t/c", "8/2 cotton", Fiber.COTTON, count=YarnCount(CountSystem.COTTON, 8, 2))
MEASURED = Yarn("t/m", "Measured", Fiber.WOOL, wpi=10.0, source="measured")
UNSIZED = Yarn("t/u", "Unsized", Fiber.ALPACA, count=YarnCount(CountSystem.METRIC, 8, 2))


def test_diameter_from_wpi_then_the_count() -> None:
    assert yarn_diameter_cm(MEASURED) == pytest.approx(0.254)
    tpi = threads_per_inch(COTTON)
    assert tpi is not None
    assert yarn_diameter_cm(COTTON) == pytest.approx(2.54 / tpi)
    assert yarn_diameter_cm(UNSIZED) is None


def _draft(warp: Yarn | None, weft: Yarn | None) -> Draft:
    d = load_fixture("twill_2_2").draft  # 4 ends, palette 0 warp, 1 weft
    d.yarns = {y.id: y for y in (warp, weft) if y is not None}
    d.palette = [
        PaletteEntry(d.palette[0].color, warp.id if warp else None),
        PaletteEntry(d.palette[1].color, weft.id if weft else None),
    ]
    d.warp_colors[:] = 0
    d.weft_colors[:] = 1
    return d


def test_cover_is_diameter_times_spacing() -> None:
    d = _draft(MEASURED, MEASURED)
    d.sett_epcm = 2.0  # 0.254 cm yarn, 0.5 cm apart
    d.ppcm = 3.0
    cover = thread_cover(d)
    assert cover.known
    assert np.allclose(cover.warp, 0.508)
    assert np.allclose(cover.weft, 0.762)
    assert "drawn at their yarns' sizes" in cover_text(cover)


def test_cover_is_capped_and_floored() -> None:
    d = _draft(MEASURED, MEASURED)
    d.sett_epcm = 10.0  # denser than the yarn: threads touch
    d.ppcm = 0.1  # very open: still visible
    cover = thread_cover(d)
    assert np.allclose(cover.warp, 1.0)
    assert np.allclose(cover.weft, MIN_COVER)


def test_unknowns_fall_back_with_notes() -> None:
    d = _draft(UNSIZED, None)
    d.sett_epcm = 4.0
    d.ppcm = None
    cover = thread_cover(d)
    assert not cover.known
    assert np.allclose(cover.warp, DEFAULT_COVER)
    assert np.allclose(cover.weft, DEFAULT_COVER)
    text = cover_text(cover)
    assert "4 warp threads have no yarn with a WPI or a count" in text
    assert "Set the picks per cm in the Cloth section" in text


def test_mixed_warp() -> None:
    d = _draft(COTTON, MEASURED)
    d.palette.append(PaletteEntry(d.palette[0].color, None))
    d.warp_colors[1] = 2
    d.sett_epcm = 8.0
    d.ppcm = 3.0
    cover = thread_cover(d)
    expected = 2.54 / (threads_per_inch(COTTON) or math.inf) * 8.0
    assert cover.warp[0] == pytest.approx(expected)
    assert cover.warp[1] == pytest.approx(DEFAULT_COVER)
    assert cover.notes == (
        "1 warp thread has no yarn with a WPI or a count Thrums can size, "
        "so they are drawn at a usual width.",
    )
