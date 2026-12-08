"""Conversion between control modes and looms (SPEC 6.4)."""

from __future__ import annotations

import dataclasses

import numpy as np
import pytest
from hypothesis import given
from hypothesis import strategies as st

from tests.helpers import load_fixture, make_draft
from tests.strategies import treadle_drafts
from thrums.core.convert import change_loom, to_liftplan, to_treadling
from thrums.core.drawdown import compute_drawdown, selected_shafts
from thrums.core.loom import LoomProfile, LoomType
from thrums.core.model import ControlMode, Draft, Quadrant, ShedType
from thrums.core.validate import Severity, has_hard, validate


def test_to_liftplan_of_twill_equals_liftplan_fixture_grids() -> None:
    lift = to_liftplan(load_fixture("twill_2_2").draft)
    expected = load_fixture("twill_2_2_liftplan").draft
    assert lift.control_mode is ControlMode.LIFTPLAN
    assert lift.loom.num_treadles is None
    np.testing.assert_array_equal(lift.liftplan, expected.liftplan)
    assert lift.tieup.shape == (0, 4)
    assert lift.treadling.shape == (4, 0)


def test_to_liftplan_keeps_sinking_shed_and_selection() -> None:
    src = load_fixture("twill_2_2_sinking").draft
    lift = to_liftplan(src)
    assert lift.loom.shed_type is src.loom.shed_type
    # The liftplan records selected shafts; the shed type still inverts them.
    np.testing.assert_array_equal(lift.liftplan, load_fixture("twill_2_2").draft.tieup)


def test_to_liftplan_on_liftplan_is_copy() -> None:
    src = load_fixture("twill_2_2_liftplan").draft
    out = to_liftplan(src)
    assert out == src
    assert out is not src


def test_to_liftplan_does_not_mutate() -> None:
    src = load_fixture("twill_2_2").draft
    before = src.copy()
    to_liftplan(src)
    assert src == before


def test_to_liftplan_makes_typed_treadle_loom_custom() -> None:
    src = load_fixture("twill_2_2").draft
    assert src.loom.loom_type is LoomType.FLOOR_JACK
    lift = to_liftplan(src)
    assert lift.loom.loom_type is LoomType.CUSTOM
    assert lift.loom.num_shafts == src.loom.num_shafts
    assert lift.loom.name == src.loom.name


# ---------------------------------------------------------------- stage 2


JACK4 = LoomProfile.of_type(LoomType.FLOOR_JACK, 4, 4, name="jack4")
JACK4_6 = LoomProfile.of_type(LoomType.FLOOR_JACK, 4, 6, name="jack4-6")
JACK8 = LoomProfile.of_type(LoomType.FLOOR_JACK, 8, 10, name="jack8")
TABLE4 = LoomProfile.of_type(LoomType.TABLE, 4, name="table4")
TABLE8 = LoomProfile.of_type(LoomType.TABLE, 8, name="table8")


def same_cloth(a: Draft, b: Draft) -> None:
    np.testing.assert_array_equal(compute_drawdown(a), compute_drawdown(b))


def test_treadling_liftplan_treadling_round_trip() -> None:
    src = load_fixture("twill_2_2").draft
    back, problems = to_treadling(to_liftplan(src), JACK4)
    assert problems == []
    assert back.control_mode is ControlMode.TREADLE
    # The twill tie-up is already in first-use order, so the grids come back exactly.
    np.testing.assert_array_equal(back.tieup, src.tieup)
    np.testing.assert_array_equal(back.treadling, src.treadling)
    same_cloth(back, src)


@given(treadle_drafts())
def test_round_trip_preserves_drawdown_and_liftplan(draft: Draft) -> None:
    lift = to_liftplan(draft)
    distinct = {tuple(r) for r in selected_shafts(draft) if r.any()}
    target = dataclasses.replace(
        draft.loom, num_treadles=max(1, len(distinct)), max_treadles_per_pick=1
    )
    back, problems = to_treadling(lift, target)
    assert problems == []
    same_cloth(back, draft)
    np.testing.assert_array_equal(selected_shafts(back), selected_shafts(draft))
    assert back.treadling.sum(axis=1).max(initial=0) <= 1


def test_to_treadling_uses_first_use_order_and_skips_empty_picks() -> None:
    d = make_draft(TABLE4, [[1], [2], [3], [4]], liftplan=[[3, 4], [], [1, 2], [3, 4]])
    out, problems = to_treadling(d, JACK4)
    assert problems == []
    assert out.tieup[:2].tolist() == [[False, False, True, True], [True, True, False, False]]
    assert not out.tieup[2:].any()
    assert out.treadling.tolist() == [
        [True, False, False, False],
        [False] * 4,
        [False, True, False, False],
        [True, False, False, False],
    ]
    same_cloth(out, d)


def test_to_treadling_over_capacity_is_hard_and_keeps_data() -> None:
    rows = [[1], [2], [3], [4], [1, 2], [1, 3]]  # 6 distinct lifts
    d = make_draft(TABLE4, [[1], [2], [3], [4]], liftplan=rows)
    out, problems = to_treadling(d, JACK4)
    assert len(problems) == 1
    assert problems[0].severity is Severity.HARD
    assert problems[0].rule == "treadle_out_of_range"
    assert "needs 6 different treadle tie-ups, but the loom has 4 treadles" in problems[0].message
    assert out == d  # unchanged
    ok, problems = to_treadling(d, JACK4_6)
    assert problems == []
    same_cloth(ok, d)


def test_to_treadling_needs_treadle_loom() -> None:
    with pytest.raises(ValueError, match="treadle loom"):
        to_treadling(load_fixture("twill_2_2").draft, TABLE4)


def test_to_treadling_shed_change_keeps_cloth() -> None:
    src = load_fixture("twill_2_2_sinking").draft
    out, problems = to_treadling(src, JACK4)
    assert problems == []
    assert out.loom.shed_type is ShedType.RISING
    same_cloth(out, src)


def test_change_loom_to_bigger_treadle_loom() -> None:
    src = load_fixture("twill_2_2").draft
    out, problems = change_loom(src, JACK8)
    assert problems == []
    assert out.loom == JACK8
    assert out.threading.shape == (4, 8)
    assert out.tieup.shape == (10, 8)
    same_cloth(out, src)
    np.testing.assert_array_equal(out.tieup[:4, :4], src.tieup)  # kept as drawn


def test_change_loom_to_smaller_loom_reports_and_keeps_data() -> None:
    src = make_draft(JACK8, [[1], [2], [7], [8]], tieup=[[1, 7], [2, 8]], treadling=[[1], [2]])
    out, problems = change_loom(src, JACK4)
    assert has_hard(problems)
    assert {v.location.quadrant for v in problems} == {Quadrant.THREADING, Quadrant.TIEUP}
    assert out == src


def test_change_loom_fewer_treadles_in_use_is_hard() -> None:
    six = make_draft(
        JACK4_6,
        [[1], [2], [3], [4]],
        tieup=[[1], [2], [3], [4], [1, 2], [3, 4]],
        treadling=[[5], [6]],
    )
    out, problems = change_loom(six, JACK4)
    assert {v.rule for v in problems} == {"treadle_out_of_range"}
    assert out == six


def test_change_loom_fewer_treadles_per_pick_is_hard() -> None:
    two_feet = dataclasses.replace(JACK4, max_treadles_per_pick=2)
    d = make_draft(two_feet, [[1], [2], [3], [4]], tieup=[[1], [2], [3], [4]], treadling=[[1, 3]])
    _, problems = change_loom(d, JACK4)
    assert [v.rule for v in problems] == ["treadles_per_pick"]


def test_change_loom_treadle_to_liftplan() -> None:
    src = load_fixture("twill_2_2").draft
    out, problems = change_loom(src, TABLE8)
    assert problems == []
    assert out.loom == TABLE8
    assert out.liftplan.shape == (4, 8)
    same_cloth(out, src)


def test_change_loom_liftplan_to_treadle() -> None:
    src = load_fixture("twill_2_2_liftplan").draft
    out, problems = change_loom(src, JACK4)
    assert problems == []
    same_cloth(out, src)


def test_change_loom_liftplan_to_smaller_liftplan() -> None:
    src = make_draft(TABLE8, [[1], [2], [3], [4]], liftplan=[[1, 8], [2]])
    out, problems = change_loom(src, TABLE4)
    assert [v.location.quadrant for v in problems] == [Quadrant.LIFTPLAN]
    assert out == src
    ok = make_draft(TABLE8, [[1], [2], [3], [4]], liftplan=[[1, 3], [2]])
    out, problems = change_loom(ok, TABLE4)
    assert problems == []
    same_cloth(out, ok)


def test_change_loom_shed_type_with_two_treadles_per_pick() -> None:
    # Inverting a tie-up does not work when picks combine treadles; the drawdown must hold.
    two = dataclasses.replace(JACK4, max_treadles_per_pick=2)
    sinking = LoomProfile("sink", LoomType.CUSTOM, 4, 4, ControlMode.TREADLE, ShedType.SINKING)
    src = make_draft(
        two, [[1], [2], [3], [4]], tieup=[[1], [2], [3], [4]], treadling=[[1, 2], [3], [2, 4]]
    )
    out, problems = change_loom(src, sinking)
    assert problems == []
    same_cloth(out, src)


@given(treadle_drafts(), st.sampled_from([JACK8, TABLE8, TABLE4, JACK4]), st.sampled_from(ShedType))
def test_change_loom_always_keeps_cloth_or_reports(
    draft: Draft, loom: LoomProfile, shed: ShedType
) -> None:
    target = dataclasses.replace(loom, shed_type=shed, loom_type=LoomType.CUSTOM)
    out, problems = change_loom(draft, target)
    if problems:
        assert has_hard(problems)
        assert out == draft
    else:
        assert out.loom == target
        same_cloth(out, draft)
        assert not has_hard(validate(out))
