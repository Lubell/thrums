"""Stage 15: warp and weft quantities (``core/quantities.py``) and the plan's rules."""

from __future__ import annotations

import dataclasses
import math

import pytest

from tests.helpers import load_fixture
from thrums.core.model import (
    DEFAULT_LOOM_WASTE_CM,
    DEFAULT_WARP_ALLOWANCE_PCT,
    DEFAULT_WEFT_TAKEUP_PCT,
    Draft,
    PaletteEntry,
    PutUp,
    PutUpUnit,
    QuantityPlan,
)
from thrums.core.quantities import compare, compute_quantities, quantities_text
from thrums.core.yarn import CountSystem, Fiber, Yarn, YarnCount

COTTON = Yarn(
    "test/cotton-8-2", "8/2 cotton", Fiber.COTTON, count=YarnCount(CountSystem.COTTON, 8, 2)
)
LINEN = Yarn("test/linen-16-1", "16/1 linen", Fiber.LINEN, count=YarnCount(CountSystem.LINEN, 16))
NO_COUNT = Yarn("test/mystery", "Mystery yarn", Fiber.OTHER)


def _draft(**plan: object) -> Draft:
    """200 ends at 8 per cm (25 cm in the reed), 40 picks at 8 per cm."""
    d = Draft.new(load_fixture("twill_2_2").draft.loom, 200, 40)
    d.sett_epcm = 8.0
    d.ppcm = 8.0
    d.plan = QuantityPlan(**plan)  # type: ignore[arg-type]
    return d


def test_starting_values_are_the_cited_ones() -> None:
    plan = QuantityPlan()
    assert plan.warp_allowance_pct == DEFAULT_WARP_ALLOWANCE_PCT == 10.0
    assert plan.weft_takeup_pct == DEFAULT_WEFT_TAKEUP_PCT == 10.0
    assert plan.loom_waste_cm == pytest.approx(DEFAULT_LOOM_WASTE_CM) == pytest.approx(68.58)
    assert plan.finished_length_cm is None
    assert plan.pieces == 1


def test_worked_example() -> None:
    q = compute_quantities(_draft(finished_length_cm=100.0, pieces=2, extra_per_piece_cm=10.0))
    assert q.missing == ()
    on_loom = 110 / 0.9  # the allowance is a share of the on-loom length
    assert q.on_loom_per_piece_cm == pytest.approx(on_loom)
    assert q.warp_length_cm == pytest.approx(2 * on_loom + 68.58)
    assert q.width_in_reed_cm == pytest.approx(25.0)
    assert q.weft_per_pick_cm == pytest.approx(27.5)
    assert q.picks_woven == pytest.approx(8 * on_loom * 2)
    warp, weft = q.lines  # default colors: warp color 1, weft color 2
    assert warp.warp_ends == 200
    assert warp.warp_m == pytest.approx(200 * (2 * on_loom + 68.58) / 100)
    assert warp.weft_m == 0
    assert weft.warp_ends == 0
    assert weft.weft_m == pytest.approx(8 * on_loom * 2 * 27.5 / 100)
    assert warp.grams is None  # no yarn linked


def test_missing_inputs_are_named() -> None:
    d = _draft()
    d.sett_epcm = None
    d.ppcm = None
    q = compute_quantities(d)
    assert q.missing == (
        "Enter the finished length of a piece.",
        "Set the sett in the Cloth section to work out the weft.",
        "Set the picks per cm in the Cloth section to work out the weft.",
    )
    assert q.warp_length_cm is None
    assert all(line.total_m == 0 for line in q.lines)
    d.plan = QuantityPlan(finished_length_cm=50.0)
    q = compute_quantities(d)
    assert q.warp_length_cm is not None
    assert q.lines[0].warp_m > 0  # the warp needs no sett
    assert q.lines[1].weft_m == 0


def test_yarns_group_colors_and_give_weights_and_cones() -> None:
    d = _draft(
        finished_length_cm=100.0,
        put_ups={
            COTTON.id: PutUp(454.0, PutUpUnit.GRAMS),
            LINEN.id: PutUp(500.0, PutUpUnit.METERS),
        },
    )
    d.yarns = {COTTON.id: COTTON, LINEN.id: LINEN}
    base = d.palette[0]
    d.palette = [
        dataclasses.replace(base, yarn_id=COTTON.id),
        dataclasses.replace(d.palette[1], yarn_id=LINEN.id),
        PaletteEntry(base.color, yarn_id=COTTON.id),  # a second color in the same yarn
    ]
    d.warp_colors[100:] = 2
    q = compute_quantities(d)
    cotton, linen = q.lines
    assert cotton.key == COTTON.id
    assert cotton.warp_ends == 200  # both colors
    per_kg = COTTON.meters_per_kg()
    assert per_kg is not None
    assert cotton.grams == pytest.approx(cotton.total_m / per_kg * 1000)
    grams = cotton.grams
    assert grams is not None
    assert cotton.to_buy == math.ceil(grams / 454.0)
    assert linen.to_buy == math.ceil(linen.total_m / 500.0)


def test_to_buy_rounds_up_but_not_past_an_exact_amount() -> None:
    d = _draft(finished_length_cm=100.0, put_ups={COTTON.id: PutUp(1.0, PutUpUnit.METERS)})
    d.yarns = {COTTON.id: COTTON}
    d.palette = [dataclasses.replace(d.palette[0], yarn_id=COTTON.id), d.palette[1]]
    line = compute_quantities(d).lines[0]
    exact = line.total_m
    d.plan = dataclasses.replace(d.plan, put_ups={COTTON.id: PutUp(exact, PutUpUnit.METERS)})
    assert compute_quantities(d).lines[0].to_buy == 1
    d.plan = dataclasses.replace(
        d.plan, put_ups={COTTON.id: PutUp(exact * 0.999, PutUpUnit.METERS)}
    )
    assert compute_quantities(d).lines[0].to_buy == 2


def test_a_weight_put_up_needs_a_count() -> None:
    d = _draft(finished_length_cm=100.0, put_ups={NO_COUNT.id: PutUp(100.0, PutUpUnit.GRAMS)})
    d.yarns = {NO_COUNT.id: NO_COUNT}
    d.palette = [dataclasses.replace(d.palette[0], yarn_id=NO_COUNT.id), d.palette[1]]
    line = compute_quantities(d).lines[0]
    assert line.grams is None
    assert line.to_buy is None
    text = quantities_text(d)
    assert "No weight: the yarn has no count." in text
    assert "To buy: the put-up is a weight, but the yarn has no count." in text


def test_weft_is_shared_as_in_the_draft() -> None:
    d = _draft(finished_length_cm=100.0)
    d.weft_colors[:10] = 0  # a quarter of the picks in the warp color
    q = compute_quantities(d)
    dark, light = q.lines
    assert q.picks_woven is not None
    assert dark.weft_picks == pytest.approx(q.picks_woven / 4)
    assert light.weft_picks == pytest.approx(q.picks_woven * 3 / 4)


def test_measured_comparison() -> None:
    cmp = compare(
        QuantityPlan(measured_on_loom_cm=120, measured_off_loom_cm=110, measured_finished_cm=99)
    )
    assert cmp.takeup_pct == pytest.approx(10 / 120 * 100)
    assert cmp.shrinkage_pct == pytest.approx(11 / 110 * 100)
    assert cmp.combined_pct == pytest.approx(21 / 120 * 100)
    partial = compare(QuantityPlan(measured_on_loom_cm=120, measured_finished_cm=108))
    assert partial.takeup_pct is None
    assert partial.shrinkage_pct is None
    assert partial.combined_pct == pytest.approx(10.0)


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"finished_length_cm": 0.0}, "finished length must be greater than 0"),
        ({"pieces": 0}, "at least 1 piece"),
        ({"extra_per_piece_cm": -1.0}, "fringe and hems cannot be negative"),
        ({"loom_waste_cm": -1.0}, "loom waste cannot be negative"),
        ({"warp_allowance_pct": 100.0}, "under 100%"),
        ({"weft_takeup_pct": -1.0}, "weft take-up"),
        ({"put_ups": {"y": PutUp(0.0, PutUpUnit.GRAMS)}}, "put-up of y must be greater than 0"),
        ({"measured_finished_cm": 0.0}, "measured lengths must be greater than 0"),
    ],
)
def test_plan_problems(change: dict[str, object], message: str) -> None:
    problems = dataclasses.replace(QuantityPlan(), **change).problems()  # type: ignore[arg-type]
    assert len(problems) == 1
    assert message in problems[0]


def test_text_report() -> None:
    d = _draft(finished_length_cm=100.0, pieces=2)
    d.meta.title = "Towels"
    text = quantities_text(d)
    lines = text.splitlines()
    assert lines[0] == "Towels"
    assert "Finished length: 100.0 cm (39.4 in) per piece" in lines
    assert "Pieces: 2" in lines
    assert "Warp take-up and shrinkage: 10%" in lines
    assert "Warp ends: 200" in lines
    assert any(line.startswith("Warp length: ") for line in lines)
    imperial = quantities_text(d, imperial=True)
    assert "Finished length: 39.4 in (100.0 cm) per piece" in imperial
    measured = dataclasses.replace(d.plan, measured_on_loom_cm=120.0, measured_finished_cm=102.0)
    d.plan = measured
    assert "Take-up and shrinkage: 15.0% (planned 10%)" in quantities_text(d)
