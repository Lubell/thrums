"""Stage 18: block drafting, profile expanded into a full draft (``core/blocks.py``)."""

from __future__ import annotations

import numpy as np
import pytest

from thrums.core.analysis import float_analysis
from thrums.core.blocks import (
    BlockError,
    BlockStructure,
    expand,
    num_blocks,
    shafts_needed,
    treadles_needed,
)
from thrums.core.drawdown import compute_drawdown, lifted_shafts
from thrums.core.loom import LoomProfile, LoomType
from thrums.core.model import ControlMode, Draft, ShedType

SW = BlockStructure.SUMMER_AND_WINTER
TW = BlockStructure.TWILL_BLOCKS


def _profile(
    threading: list[int],
    tieup: list[list[int]],
    treadling: list[int],
    shafts: int = 4,
    shed: ShedType = ShedType.RISING,
) -> Draft:
    loom = LoomProfile("p", LoomType.CUSTOM, shafts, len(tieup), ControlMode.TREADLE, shed)
    d = Draft.new(loom, len(threading), len(treadling))
    d.meta.title = "Profile"
    d.threading[np.arange(len(threading)), threading] = True
    for t, blocks in enumerate(tieup):
        d.tieup[t, blocks] = True
    d.treadling[np.arange(len(treadling)), treadling] = True
    return d


def _shafts(row: np.ndarray) -> list[int]:
    return [int(s) + 1 for s in np.flatnonzero(row)]  # 1-based, as the source lists them


def _two_blocks() -> Draft:
    # Blocks A, B, A across; treadle 1 weaves A as pattern, treadle 2 B.
    return _profile([0, 1, 0], [[0], [1]], [0, 1])


def test_summer_and_winter_matches_the_source() -> None:
    full = expand(_two_blocks(), SW).draft
    assert full.loom.num_shafts == 4  # "On a 4-shaft loom, you can have 2 blocks."
    assert full.loom.num_treadles == 6
    threading = [int(np.flatnonzero(row)[0]) + 1 for row in full.threading]
    assert threading == [1, 3, 2, 3, 1, 4, 2, 4, 1, 3, 2, 3]  # A 1-3-2-3, B 1-4-2-4
    tieup = [_shafts(row) for row in full.tieup]
    # Tabby A 1-2, tabby B 3-4, pattern A1 1-3, A2 2-3, B1 1-4, B2 2-4.
    assert tieup == [[1, 2], [3, 4], [1, 3], [2, 3], [1, 4], [2, 4]]
    treadling = [int(np.flatnonzero(row)[0]) for row in full.treadling]
    # Block A: tabby A, pattern A1, tabby B, pattern A2; then block B.
    assert treadling == [0, 2, 1, 3, 0, 4, 1, 5]
    assert full.meta.title == "Profile in summer and winter"
    assert (full.num_ends, full.num_picks) == (12, 8)


def test_twill_blocks_are_1_3_and_3_1() -> None:
    full = expand(_two_blocks(), TW).draft
    assert full.loom.num_shafts == 8  # four shafts for every block
    dd = compute_drawdown(full)
    # Pick 1 to 4: block A as pattern (1/3: warp up 1 in 4), block B background (3/1).
    assert dd[0:4, 0:4].sum(axis=1).tolist() == [1, 1, 1, 1]
    assert dd[0:4, 4:8].sum(axis=1).tolist() == [3, 3, 3, 3]
    # Picks 5 to 8 turn them over.
    assert dd[4:8, 0:4].sum(axis=1).tolist() == [3, 3, 3, 3]
    assert dd[4:8, 4:8].sum(axis=1).tolist() == [1, 1, 1, 1]
    # Each is a twill: the raised end steps by one each pick.
    assert [int(np.flatnonzero(r)[0]) for r in dd[0:4, 0:4]] == [0, 1, 2, 3]
    assert float_analysis(full) is not None


def test_counts_and_limits() -> None:
    p = _two_blocks()
    assert num_blocks(p) == 2
    assert shafts_needed(SW, 2) == 4
    assert shafts_needed(TW, 2) == 8
    assert treadles_needed(SW, p) == 6
    assert treadles_needed(TW, p) == 8
    many = _profile(list(range(17)), [[0]], [0], shafts=17)
    with pytest.raises(BlockError, match="17 blocks of twill blocks need 68 shafts"):
        expand(many, TW)
    assert expand(many, SW).draft.loom.num_shafts == 19
    empty = Draft.new(p.loom, 4, 4)
    with pytest.raises(BlockError, match="Thread the profile first"):
        expand(empty, SW)


def test_liftplan_profiles_and_several_treadles_give_a_liftplan() -> None:
    loom = LoomProfile("p", LoomType.CUSTOM, 4, None, ControlMode.LIFTPLAN, ShedType.RISING)
    p = Draft.new(loom, 2, 2)
    p.threading[[0, 1], [0, 1]] = True
    p.liftplan[0, [0, 1]] = True  # both blocks as pattern
    full = expand(p, SW)
    assert full.draft.control_mode is ControlMode.LIFTPLAN
    assert "liftplan" in " ".join(full.notes)
    lift = lifted_shafts(full.draft)
    assert _shafts(lift[1]) == [1, 3, 4]  # X1 with both pattern shafts
    assert not lift[4:].any()  # the second profile pick is undrafted
    multi = _two_blocks()
    multi.loom = LoomProfile(
        "p", LoomType.CUSTOM, 4, 2, ControlMode.TREADLE, ShedType.RISING, max_treadles_per_pick=2
    )
    multi.treadling[0, 1] = True
    assert treadles_needed(SW, multi) is None
    assert expand(multi, SW).draft.control_mode is ControlMode.LIFTPLAN


def test_colors_and_unthreaded_ends_follow_the_profile() -> None:
    p = _two_blocks()
    p.palette.append(p.palette[0])
    p.warp_colors[1] = 2
    p.threading[2] = False
    full = expand(p, SW).draft
    assert full.warp_colors.tolist() == [0] * 4 + [2] * 4 + [0] * 4
    assert not full.threading[8:].any()
    assert full.weft_colors.tolist() == np.repeat(p.weft_colors, 4).tolist()


def test_sinking_profile_reads_filled_as_pattern() -> None:
    p = _profile([0, 1], [[0], [1]], [0, 1], shed=ShedType.SINKING)
    full = expand(p, SW)
    assert full.draft.loom.shed_type is ShedType.RISING
    assert any("whatever its shed type" in n for n in full.notes)
    assert [_shafts(r) for r in full.draft.tieup][2] == [1, 3]
