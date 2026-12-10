"""Stage 16: sett from the yarn count by Ashenhurst's rules (``core/sett.py``)."""

from __future__ import annotations

import numpy as np
import pytest

from tests.helpers import load_fixture
from thrums.core.loom import LoomProfile, LoomType
from thrums.core.model import ControlMode, Draft, PaletteEntry, ShedType
from thrums.core.sett import (
    CLOSEST_NOTE,
    Structure,
    Weave,
    draft_weave,
    estimate_sett,
    threads_per_inch,
    yards_per_pound,
)
from thrums.core.validate import validate
from thrums.core.yarn import CountSystem, Fiber, Yarn, YarnCount


def _yarn(fiber: Fiber, system: CountSystem, count: float, ply: int = 1, **kw: object) -> Yarn:
    return Yarn(
        "test/y",
        "Test yarn",
        fiber,
        count=YarnCount(system, count, ply),
        **kw,  # type: ignore[arg-type]
    )


@pytest.mark.parametrize(
    ("fiber", "system", "count", "expected"),
    [
        # Ashenhurst's own worked figures (Appendix A and the tables).
        (Fiber.WOOL, CountSystem.WORSTED, 40, 135),  # "the answer will be 135"
        (Fiber.WOOL, CountSystem.WORSTED, 30, 117),  # "exactly as in my table"
        (Fiber.COTTON, CountSystem.COTTON, 80, 233),  # table: 234
        (Fiber.LINEN, CountSystem.LINEN, 40, 98.6),  # table: 98
    ],
)
def test_diameters_match_ashenhurst(
    fiber: Fiber, system: CountSystem, count: float, expected: float
) -> None:
    tpi = threads_per_inch(_yarn(fiber, system, count))
    assert tpi == pytest.approx(expected, abs=1.0)


def test_his_twill_example() -> None:
    # 30's worsted, 4-end twill, 2 intersections: "As 6:4::117:78".
    y = _yarn(Fiber.WOOL, CountSystem.WORSTED, 30)
    e = estimate_sett(y, Structure.TWILL)
    assert e is not None
    assert e.epi == pytest.approx(78, abs=0.5)
    assert e.closest
    assert e.note == CLOSEST_NOTE
    assert "Ashenhurst" in e.basis
    assert "4 ends and 2 intersections per repeat" in e.basis


def test_plied_yarns_use_their_own_yards_per_pound() -> None:
    single = _yarn(Fiber.COTTON, CountSystem.COTTON, 8)
    plied = _yarn(Fiber.COTTON, CountSystem.COTTON, 8, ply=2)
    assert yards_per_pound(single) == pytest.approx(8 * 840)
    assert yards_per_pound(plied) == pytest.approx(8 * 840 / 2)
    assert threads_per_inch(plied) == pytest.approx(np.sqrt(3360) * 0.9)


@pytest.mark.parametrize(
    ("fiber", "system"),
    [
        (Fiber.WOOL, CountSystem.METRIC),  # woollen: his tables follow no stated rule
        (Fiber.SILK, CountSystem.METRIC),  # spun and reeled silk cannot be told apart
        (Fiber.ALPACA, CountSystem.METRIC),
        (Fiber.BAMBOO_VISCOSE, CountSystem.COTTON),
    ],
)
def test_yarns_the_rule_does_not_cover(fiber: Fiber, system: CountSystem) -> None:
    y = _yarn(fiber, system, 20, 2)
    assert threads_per_inch(y) is None
    assert estimate_sett(y, Structure.PLAIN) is None


def test_measured_wpi_comes_before_the_count() -> None:
    y = _yarn(Fiber.COTTON, CountSystem.COTTON, 8, 2, wpi=40.0, source="measured")
    e = estimate_sett(y, Structure.PLAIN)
    assert e is not None
    assert e.epi == 20.0
    assert not e.closest


def _draft(threading: list[int], treadling: list[list[int]], shafts: int) -> Draft:
    loom = LoomProfile("t", LoomType.CUSTOM, shafts, None, ControlMode.LIFTPLAN, ShedType.RISING)
    d = Draft.new(loom, len(threading), len(treadling))
    d.threading[np.arange(len(threading)), threading] = True
    for pick, up in enumerate(treadling):
        d.liftplan[pick, up] = True
    return d


def test_weave_from_the_draft_repeat() -> None:
    assert draft_weave(load_fixture("plain_weave").draft) == Weave(2, 2.0)
    assert draft_weave(load_fixture("twill_2_2").draft) == Weave(4, 2.0)
    # A 5-end satin, threaded twice: 5 ends and 2 intersections per pick.
    satin = _draft([i % 5 for i in range(10)], [[(2 * p) % 5] for p in range(10)], shafts=5)
    weave = draft_weave(satin)
    assert weave == Weave(5, 2.0)
    assert weave.factor == pytest.approx(5 / 7)
    empty = Draft.new(load_fixture("twill_2_2").draft.loom, 4, 4)
    assert draft_weave(empty) is None


def test_other_structures_use_the_draft() -> None:
    satin = _draft([i % 5 for i in range(10)], [[(2 * p) % 5] for p in range(10)], shafts=5)
    y = _yarn(Fiber.COTTON, CountSystem.COTTON, 20, 2)
    assert estimate_sett(y, Structure.SATIN) is None  # no draft, no repeat
    e = estimate_sett(y, Structure.SATIN, satin)
    tpi = threads_per_inch(y)
    assert e is not None
    assert tpi is not None
    assert e.epi == pytest.approx(tpi * 5 / 7)
    assert "the draft has 5 ends and 2 intersections" in e.basis
    measured = _yarn(Fiber.COTTON, CountSystem.COTTON, 20, 2, wpi=70.0, source="measured")
    e = estimate_sett(measured, Structure.SATIN, satin)
    assert e is not None
    assert e.epi == pytest.approx(50.0)  # 70 x 5/7
    assert e.basis.startswith("WPI x ends / (ends + intersections)")


def _warned(d: Draft) -> list[str]:
    return [v.message for v in validate(d) if v.rule == "sett_far_from_estimate"]


def test_the_closest_sett_warns_only_when_denser() -> None:
    d = load_fixture("twill_2_2").draft
    y = _yarn(Fiber.COTTON, CountSystem.COTTON, 8, 2)
    d.yarns = {y.id: y}
    d.palette = [PaletteEntry(d.palette[0].color, y.id), d.palette[1]]
    d.structure = Structure.PLAIN
    closest = estimate_sett(y, Structure.PLAIN, d)
    assert closest is not None
    d.sett_epcm = closest.epcm * 0.6  # much more open: the weaver's choice
    assert _warned(d) == []
    d.sett_epcm = closest.epcm * 1.5
    (message,) = _warned(d)
    assert "50% denser than the closest sett" in message
