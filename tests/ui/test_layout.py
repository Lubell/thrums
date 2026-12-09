"""Layout geometry and drafting conventions (no Qt needed)."""

from __future__ import annotations

import itertools

import numpy as np
import pytest
from hypothesis import given
from hypothesis import strategies as st

from tests.helpers import load_fixture
from tests.strategies import drafts
from thrums.convention import AMERICAN, EUROPEAN, PRESETS, Convention, ConventionName
from thrums.core.model import Draft, ShedType
from thrums.ui.layout import Area, Block, compute_layout

ALL_CONVENTIONS = [
    Convention(above, right, top, filled)
    for above, right, top, filled in itertools.product(
        (True, False), (True, False), (True, False), ShedType
    )
]


def test_preset_names() -> None:
    assert AMERICAN.name is ConventionName.AMERICAN
    assert EUROPEAN.name is ConventionName.EUROPEAN
    assert Convention(threading_above=False).name is ConventionName.CUSTOM
    assert set(PRESETS) == {ConventionName.AMERICAN, ConventionName.EUROPEAN}


def test_european_preset_matches_decisions() -> None:
    """DECISIONS 2026-12-08: threading below, end 1 right, bottom-up, filled = sinks."""
    assert (
        Convention(
            threading_above=False,
            end1_right=True,
            picks_top_down=False,
            filled_means=ShedType.SINKING,
        )
        == EUROPEAN
    )
    assert Convention(True, True, True, ShedType.RISING) == AMERICAN


@pytest.mark.parametrize("shed", list(ShedType))
@pytest.mark.parametrize("notation", list(ShedType))
def test_displayed_selection(shed: ShedType, notation: ShedType) -> None:
    stored = np.array([[True, False], [False, False]])
    shown = Convention(filled_means=notation).displayed_selection(stored, shed)
    expected = stored if shed is notation else ~stored
    assert np.array_equal(shown, expected)


def test_american_twill_layout() -> None:
    lay = compute_layout(load_fixture("twill_2_2").draft, AMERICAN)
    thread, draw, tieup, tread = (
        lay[Area.THREADING],
        lay[Area.DRAWDOWN],
        lay[Area.TIEUP],
        lay[Area.TREADLING],
    )
    assert thread.y < draw.y  # threading above
    assert tieup.x > draw.x + draw.cols - 1  # tie-up to the right
    assert tieup.y == thread.y
    assert tread.y == draw.y
    # End 1 is the rightmost threading column; shaft 1 is the bottom row.
    assert thread.to_display(0, 0) == (3, 3)
    # Pick 1 is the top row; treadle 1 is the column next to the drawdown.
    assert tread.to_display(0, 0) == (0, 0)


def test_european_twill_layout() -> None:
    lay = compute_layout(load_fixture("twill_2_2").draft, EUROPEAN)
    thread, draw = lay[Area.THREADING], lay[Area.DRAWDOWN]
    assert thread.y > draw.y  # threading below
    assert lay[Area.TIEUP].y == thread.y  # tie-up bottom right
    # End 1 at the right; shaft 1 is the top row, next to the drawdown.
    assert thread.to_display(0, 0) == (0, 3)
    # Pick 1 is the bottom row.
    assert lay[Area.TREADLING].to_display(0, 0) == (3, 0)
    assert draw.to_display(0, 0) == (3, 3)


def test_liftplan_takes_the_treadling_place() -> None:
    lay = compute_layout(load_fixture("twill_2_2_liftplan").draft)
    assert Area.TIEUP not in lay
    assert lay[Area.LIFTPLAN].y == lay[Area.DRAWDOWN].y
    assert lay[Area.RIGHT_NUMBERS].cols == 4


def test_optional_bands() -> None:
    draft = load_fixture("twill_2_2").draft
    bare = compute_layout(draft, numbers=False, colors=False)
    assert set(bare.blocks) == {Area.THREADING, Area.TIEUP, Area.TREADLING, Area.DRAWDOWN}
    full = compute_layout(draft)
    assert full.width > bare.width
    assert full.height > bare.height


def _overlaps(a: Block, b: Block) -> bool:
    return a.x < b.x + b.cols and b.x < a.x + a.cols and a.y < b.y + b.rows and b.y < a.y + a.rows


@given(drafts(max_ends=10, max_picks=10), st.sampled_from(ALL_CONVENTIONS))
def test_blocks_fit_and_never_overlap(draft: Draft, convention: Convention) -> None:
    lay = compute_layout(draft, convention)
    blocks = [b for b in lay.blocks.values() if b.cols and b.rows]
    for a, b in itertools.combinations(blocks, 2):
        assert not _overlaps(a, b), (a.area, b.area)
    for b in blocks:
        assert b.x >= 0
        assert b.y >= 0
        assert b.x + b.cols <= lay.width
        assert b.y + b.rows <= lay.height


@given(drafts(max_ends=8, max_picks=8), st.sampled_from(ALL_CONVENTIONS))
def test_every_cell_maps_there_and_back(draft: Draft, convention: Convention) -> None:
    lay = compute_layout(draft, convention)
    for block in lay.blocks.values():
        data_rows, data_cols = (
            (block.cols, block.rows) if block.transposed else (block.rows, block.cols)
        )
        seen = set()
        for r in range(data_rows):
            for c in range(data_cols):
                dr, dc = block.to_display(r, c)
                assert 0 <= dr < block.rows
                assert 0 <= dc < block.cols
                assert block.to_data(dr, dc) == (r, c)
                assert lay.hit(block.x + dc + 0.5, block.y + dr + 0.5) == (block.area, r, c)
                seen.add((dr, dc))
        assert len(seen) == block.rows * block.cols


@given(drafts(max_ends=8, max_picks=8), st.sampled_from(ALL_CONVENTIONS))
def test_shaft_1_and_pick_1_sit_next_to_their_neighbors(
    draft: Draft, convention: Convention
) -> None:
    lay = compute_layout(draft, convention)
    thread, draw = lay[Area.THREADING], lay[Area.DRAWDOWN]
    if draft.num_shafts and draft.num_ends:
        row_of_shaft_1 = thread.to_display(0, 0)[0]
        near_drawdown = thread.rows - 1 if convention.threading_above else 0
        assert row_of_shaft_1 == near_drawdown
        end1_col = thread.to_display(0, 0)[1]
        assert end1_col == (thread.cols - 1 if convention.end1_right else 0)
    if draft.num_picks and draft.num_ends:
        assert draw.to_display(0, 0)[0] == (0 if convention.picks_top_down else draw.rows - 1)


def test_hit_outside_everything() -> None:
    lay = compute_layout(load_fixture("twill_2_2").draft)
    assert lay.hit(0.1, 0.1) is None
    assert lay.hit(lay.width + 5, 0) is None
