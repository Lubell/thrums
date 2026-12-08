"""Drawdown tests: SPEC section 5 reference fixtures and properties."""

from __future__ import annotations

import numpy as np
import pytest
from hypothesis import given

from tests.helpers import DRAWDOWN_FIXTURES, load_fixture
from tests.strategies import treadle_drafts
from thrums.core.convert import to_liftplan
from thrums.core.drawdown import color_drawdown, compute_drawdown, lifted_shafts
from thrums.core.loom import LoomProfile, LoomType
from thrums.core.model import ControlMode, Draft, ShedType


def test_all_spec_fixtures_present() -> None:
    assert set(DRAWDOWN_FIXTURES) >= {
        "plain_weave",
        "twill_2_2",
        "point_twill",
        "twill_2_2_liftplan",
        "twill_2_2_sinking",
    }


@pytest.mark.parametrize("name", DRAWDOWN_FIXTURES)
def test_fixture_drawdown(name: str) -> None:
    fx = load_fixture(name)
    dd = compute_drawdown(fx.draft)
    assert dd.dtype == np.bool_
    np.testing.assert_array_equal(dd, fx.expected, err_msg=fx.description)


def test_liftplan_twill_matches_treadled_twill() -> None:
    treadled = compute_drawdown(load_fixture("twill_2_2").draft)
    lifted = compute_drawdown(load_fixture("twill_2_2_liftplan").draft)
    np.testing.assert_array_equal(treadled, lifted)


def test_sinking_twill_is_inverted() -> None:
    rising = compute_drawdown(load_fixture("twill_2_2").draft)
    sinking = compute_drawdown(load_fixture("twill_2_2_sinking").draft)
    np.testing.assert_array_equal(sinking, ~rising)


def test_unthreaded_end_is_always_down() -> None:
    loom = LoomProfile.of_type(LoomType.TABLE, 4)
    draft = Draft.new(loom, num_ends=3, num_picks=2)
    draft.threading[0, 0] = True  # end 1 on shaft 1; ends 2 and 3 empty
    draft.liftplan[:] = True  # every shaft lifted on every pick
    dd = compute_drawdown(draft)
    np.testing.assert_array_equal(dd, [[True, False, False], [True, False, False]])


def test_unthreaded_end_is_down_on_sinking_shed() -> None:
    loom = LoomProfile("sink", LoomType.CUSTOM, 4, None, ControlMode.LIFTPLAN, ShedType.SINKING)
    draft = Draft.new(loom, num_ends=2, num_picks=1)
    draft.threading[0, 1] = True  # end 1 on shaft 2; end 2 empty
    dd = compute_drawdown(draft)  # nothing selected, so every shaft is up
    np.testing.assert_array_equal(dd, [[True, False]])


def test_multi_shaft_end_rises_with_either_shaft() -> None:
    loom = LoomProfile.of_type(LoomType.TABLE, 4)
    draft = Draft.new(loom, num_ends=1, num_picks=3)
    draft.threading[0, [0, 2]] = True  # end 1 on shafts 1 and 3
    draft.liftplan[0, 0] = True
    draft.liftplan[1, 2] = True
    draft.liftplan[2, 1] = True
    np.testing.assert_array_equal(compute_drawdown(draft)[:, 0], [True, True, False])


def test_two_treadles_on_one_pick_combine() -> None:
    loom = LoomProfile.of_type(LoomType.FLOOR_JACK, 4, 2, max_treadles_per_pick=2)
    draft = Draft.new(loom, num_ends=4, num_picks=1)
    draft.threading[np.arange(4), np.arange(4)] = True
    draft.tieup[0, 0] = True
    draft.tieup[1, 2] = True
    draft.treadling[0, :] = True
    np.testing.assert_array_equal(lifted_shafts(draft), [[True, False, True, False]])


def test_empty_draft_shapes() -> None:
    draft = Draft.new(LoomProfile.of_type(LoomType.FLOOR_JACK, 4, 6), 0, 0)
    assert compute_drawdown(draft).shape == (0, 0)
    assert lifted_shafts(draft).shape == (0, 4)


def test_color_drawdown() -> None:
    draft = load_fixture("plain_weave").draft
    draft.palette.append(draft.palette[0])
    draft.warp_colors[:] = [0, 2, 0, 2]
    draft.weft_colors[:] = [1, 1]
    colors = color_drawdown(draft, compute_drawdown(draft))
    np.testing.assert_array_equal(colors, [[0, 1, 0, 1], [1, 2, 1, 2]])


@given(treadle_drafts())
def test_liftplan_derived_from_treadling_gives_identical_drawdown(draft: Draft) -> None:
    lift = to_liftplan(draft)
    assert lift.control_mode is ControlMode.LIFTPLAN
    np.testing.assert_array_equal(compute_drawdown(lift), compute_drawdown(draft))


@given(treadle_drafts())
def test_drawdown_matches_naive_definition(draft: Draft) -> None:
    lifted = lifted_shafts(draft)
    expected = np.array(
        [
            [
                any(lifted[p, s] and draft.threading[e, s] for s in range(draft.num_shafts))
                for e in range(draft.num_ends)
            ]
            for p in range(draft.num_picks)
        ],
        dtype=np.bool_,
    ).reshape(draft.num_picks, draft.num_ends)
    np.testing.assert_array_equal(compute_drawdown(draft), expected)
