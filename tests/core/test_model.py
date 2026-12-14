"""Draft model: construction, invariants, copying, equality, resizing."""

from __future__ import annotations

import numpy as np
import pytest
from hypothesis import given
from hypothesis import strategies as st

from tests.helpers import load_fixture
from tests.strategies import treadle_drafts
from thrums.core.loom import LoomProfile, LoomType
from thrums.core.model import Color, ControlMode, Draft, resize

JACK = LoomProfile.of_type(LoomType.FLOOR_JACK, 4, 6, name="jack")
TABLE = LoomProfile.of_type(LoomType.TABLE, 8, name="table")


def test_new_treadle_draft_shapes() -> None:
    d = Draft.new(JACK, num_ends=10, num_picks=7)
    assert d.threading.shape == (10, 4)
    assert d.tieup.shape == (6, 4)
    assert d.treadling.shape == (7, 6)
    assert d.liftplan.shape == (0, 4)
    assert not d.threading.any()
    assert not d.tieup.any()
    assert not d.treadling.any()
    assert d.warp_colors.tolist() == [0] * 10
    assert d.weft_colors.tolist() == [1] * 7
    assert len(d.palette) == 2


def test_new_liftplan_draft_shapes() -> None:
    d = Draft.new(TABLE, num_ends=5, num_picks=3)
    assert d.control_mode is ControlMode.LIFTPLAN
    assert d.liftplan.shape == (3, 8)
    assert d.tieup.shape == (0, 8)
    assert d.treadling.shape == (3, 0)
    assert d.num_treadles == 0


def test_new_rejects_negative_size() -> None:
    with pytest.raises(ValueError, match="cannot be negative"):
        Draft.new(JACK, -1, 4)


def test_check_shapes_catches_wrong_shape() -> None:
    d = Draft.new(JACK, 4, 4)
    d.threading = np.zeros((4, 5), dtype=np.bool_)
    with pytest.raises(ValueError, match="threading has shape"):
        d.check_shapes()


def test_check_shapes_catches_wrong_dtype() -> None:
    d = Draft.new(JACK, 4, 4)
    d.tieup = d.tieup.astype(int)
    with pytest.raises(ValueError, match="bool array"):
        d.check_shapes()


def test_check_shapes_catches_bad_palette_index() -> None:
    d = Draft.new(JACK, 4, 4)
    d.weft_colors[2] = 5
    with pytest.raises(ValueError, match="palette entry"):
        d.check_shapes()


def test_color_range() -> None:
    with pytest.raises(ValueError, match=r"outside 0\.\.255"):
        Color(0, 256, 0)


@given(treadle_drafts())
def test_copy_is_equal_and_independent(draft: Draft) -> None:
    clone = draft.copy()
    assert clone == draft
    assert clone is not draft
    for name in ("threading", "tieup", "treadling", "liftplan", "warp_colors", "weft_colors"):
        assert not np.shares_memory(getattr(clone, name), getattr(draft, name))
    assert clone.palette is not draft.palette
    assert clone.meta is not draft.meta


def test_equality_detects_cell_change() -> None:
    a = load_fixture("twill_2_2").draft
    b = a.copy()
    b.treadling[0, 0] = not b.treadling[0, 0]
    assert a != b


def test_equality_detects_meta_change() -> None:
    a = load_fixture("twill_2_2").draft
    b = a.copy()
    b.meta.title = "changed"
    assert a != b


def test_draft_is_unhashable() -> None:
    with pytest.raises(TypeError):
        hash(Draft.new(JACK, 1, 1))


# ---------------------------------------------------------------- resize


def test_resize_grow_preserves_and_pads() -> None:
    d = load_fixture("twill_2_2").draft
    big = resize(d, num_ends=6, num_picks=5)
    assert big.threading.shape == (6, 4)
    assert big.treadling.shape == (5, 4)
    np.testing.assert_array_equal(big.threading[:4], d.threading)
    np.testing.assert_array_equal(big.treadling[:4], d.treadling)
    assert not big.threading[4:].any()
    assert not big.treadling[4:].any()
    assert big.warp_colors.tolist() == [0] * 6
    assert big.weft_colors.tolist() == [1] * 5


def test_resize_new_ends_take_last_color() -> None:
    d = load_fixture("twill_2_2").draft
    d.palette.append(d.palette[0])
    d.warp_colors[-1] = 2
    assert resize(d, num_ends=6).warp_colors.tolist() == [0, 0, 0, 2, 2, 2]


def test_resize_from_no_threads_uses_a_color_the_palette_has() -> None:
    # Found by the random edit tests: growing from 0 picks with a one-color palette
    # used to fill the new picks with color 2, which does not exist.
    d = resize(load_fixture("twill_2_2").draft, num_picks=0)
    d.palette = d.palette[:1]
    d.warp_colors[:] = 0
    grown = resize(d, num_picks=3)
    assert grown.weft_colors.tolist() == [0, 0, 0]


def test_resize_shrink_drops_outside() -> None:
    d = load_fixture("point_twill").draft
    small = resize(d, num_ends=3, num_picks=2)
    np.testing.assert_array_equal(small.threading, d.threading[:3])
    np.testing.assert_array_equal(small.treadling, d.treadling[:2])
    assert len(small.warp_colors) == 3
    assert len(small.weft_colors) == 2


def test_resize_shafts_and_treadles_updates_loom() -> None:
    d = load_fixture("twill_2_2").draft
    r = resize(d, num_shafts=8, num_treadles=10)
    assert r.loom.num_shafts == 8
    assert r.loom.num_treadles == 10
    assert r.threading.shape == (4, 8)
    assert r.tieup.shape == (10, 8)
    assert r.treadling.shape == (4, 10)
    np.testing.assert_array_equal(r.tieup[:4, :4], d.tieup)


def test_resize_shrinking_shafts_drops_threading() -> None:
    d = load_fixture("twill_2_2").draft
    r = resize(d, num_shafts=2)
    assert r.threading[:, :2].tolist() == [
        [True, False],
        [False, True],
        [False, False],
        [False, False],
    ]


def test_resize_liftplan_draft() -> None:
    d = load_fixture("twill_2_2_liftplan").draft
    r = resize(d, num_picks=6, num_shafts=6)
    assert r.liftplan.shape == (6, 6)
    np.testing.assert_array_equal(r.liftplan[:4, :4], d.liftplan)


def test_resize_liftplan_draft_rejects_treadles() -> None:
    with pytest.raises(ValueError, match="no treadles"):
        resize(load_fixture("twill_2_2_liftplan").draft, num_treadles=4)


def test_resize_does_not_mutate_original() -> None:
    d = load_fixture("twill_2_2").draft
    before = d.copy()
    resize(d, num_ends=1, num_picks=1, num_shafts=2, num_treadles=1)
    assert d == before


@given(treadle_drafts(), st.integers(0, 30), st.integers(0, 30))
def test_resize_round_trip_when_growing(draft: Draft, extra_ends: int, extra_picks: int) -> None:
    grown = resize(
        draft, num_ends=draft.num_ends + extra_ends, num_picks=draft.num_picks + extra_picks
    )
    back = resize(grown, num_ends=draft.num_ends, num_picks=draft.num_picks)
    assert back == draft
