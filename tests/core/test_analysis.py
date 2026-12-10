"""Float lengths and repeat detection (stage 10)."""

from __future__ import annotations

import numpy as np
from hypothesis import given
from hypothesis import strategies as st

from tests.helpers import load_fixture, make_draft
from tests.strategies import bool_grids, drafts
from thrums.core.analysis import (
    drafted_picks,
    find_repeat,
    float_analysis,
    run_lengths,
    threaded_ends,
)
from thrums.core.drawdown import compute_drawdown
from thrums.core.loom import LoomProfile, LoomType
from thrums.core.model import BoolGrid, Draft
from thrums.core.validate import DEFAULT_CONFIG, ValidationConfig, validate

JACK4 = LoomProfile.of_type(LoomType.FLOOR_JACK, 4, 4, name="jack", max_treadles_per_pick=2)
STRAIGHT = [[1], [2], [3], [4]]
TWILL_3_1 = [[1, 2, 3], [2, 3, 4], [3, 4, 1], [4, 1, 2]]


def _brute_runs(row: list[bool], wrap: bool) -> list[int]:
    n = len(row)
    out = []
    for i in range(n):
        if wrap and all(v == row[0] for v in row):
            out.append(n)
            continue
        length = 1
        j = i - 1
        while (j >= 0 or wrap) and row[j % n] == row[i] and length < n:
            length += 1
            j -= 1
        k = i + 1
        while (k < n or wrap) and row[k % n] == row[i] and length < n:
            length += 1
            k += 1
        out.append(length)
    return out


def test_run_lengths_examples() -> None:
    row = np.array([[True, True, False, True]])
    lengths, starts = run_lengths(row)
    assert lengths.tolist() == [[2, 2, 1, 1]]
    assert starts.tolist() == [[0, 0, 2, 3]]
    lengths, starts = run_lengths(row, wrap=True)
    assert lengths.tolist() == [[3, 3, 1, 3]]  # the float wraps from the last to the first
    assert starts.tolist() == [[3, 3, 2, 3]]
    lengths, starts = run_lengths(np.array([[False, False, False]]), wrap=True)
    assert lengths.tolist() == [[3, 3, 3]]
    assert starts.tolist() == [[0, 0, 0]]


@given(bool_grids(4, 9), st.booleans())
def test_run_lengths_match_a_brute_force(grid: BoolGrid, wrap: bool) -> None:
    lengths, _ = run_lengths(grid, wrap)
    for r in range(grid.shape[0]):
        assert lengths[r].tolist() == _brute_runs([bool(v) for v in grid[r]], wrap)


@given(drafts(), st.booleans())
def test_float_analysis_matches_a_brute_force(draft: Draft, wrap: bool) -> None:
    fa = float_analysis(draft, wrap)
    ends = np.flatnonzero(threaded_ends(draft))
    picks = np.flatnonzero(drafted_picks(draft))
    woven = compute_drawdown(draft)[np.ix_(picks, ends)]
    for j, e in enumerate(ends):
        assert fa.warp[picks, e].tolist() == _brute_runs([bool(v) for v in woven[:, j]], wrap)
    for i, p in enumerate(picks):
        assert fa.weft[p, ends].tolist() == _brute_runs([bool(v) for v in woven[i]], wrap)
    blank = np.ones(fa.warp.shape, dtype=bool)
    blank[np.ix_(picks, ends)] = False
    assert not fa.warp[blank].any()
    assert not fa.weft[blank].any()
    if fa.longest_warp is not None:
        assert fa.longest_warp.length == fa.warp.max()
        assert fa.longest_weft is not None
        assert fa.longest_weft.length == fa.weft.max()


def test_twill_and_plain_weave_floats() -> None:
    twill = float_analysis(load_fixture("twill_2_2").draft)
    assert twill.longest_warp is not None
    assert twill.longest_weft is not None
    assert (twill.longest_warp.length, twill.longest_weft.length) == (2, 2)
    plain = float_analysis(load_fixture("plain_weave").draft)
    assert plain.longest_warp is not None
    assert plain.longest_warp.length == 1


def test_longest_float_says_where_and_which_side() -> None:
    d = make_draft(JACK4, STRAIGHT, tieup=TWILL_3_1, treadling=STRAIGHT)
    fa = float_analysis(d)
    w = fa.longest_warp
    assert w is not None
    # End 3 (shaft 3) is up on picks 1-3: the first longest float.
    assert (w.length, w.face, w.thread, w.start) == (3, True, 2, 0)
    weft = fa.longest_weft
    assert weft is not None
    assert (weft.length, weft.face) == (3, False)  # 3/1: the weft floats on the back
    wrapped = float_analysis(d, wrap=True)
    assert wrapped.longest_warp is not None
    assert wrapped.longest_warp.length == 3


def test_wrap_joins_floats_across_the_edge() -> None:
    # End 1 is up on picks 1 and 4 only: two floats of 1, or one float of 2 with wrap.
    d = make_draft(JACK4, [[1], [2]], tieup=[[1], [2], [2], [1]], treadling=STRAIGHT)
    assert float_analysis(d).warp[:, 0].tolist() == [1, 2, 2, 1]
    assert float_analysis(d, wrap=True).warp[:, 0].tolist() == [2, 2, 2, 2]


def test_blank_threads_neither_end_floats_nor_count() -> None:
    d = make_draft(JACK4, [[1], [], [1]], tieup=[[2], [1]], treadling=[[1], [2], [2], [1]])
    fa = float_analysis(d)
    assert fa.weft[0].tolist() == [2, 0, 2]  # the blank end 2 is skipped, not a break
    blank_pick = make_draft(JACK4, [[1], [2]], tieup=[[1], [2]], treadling=[[1], [], [1], [2]])
    assert float_analysis(blank_pick).warp[:, 0].tolist() == [2, 0, 2, 1]


def test_nothing_drafted() -> None:
    fa = float_analysis(Draft.new(JACK4, 4, 4))
    assert fa.longest_warp is None
    assert fa.longest_weft is None
    assert not fa.warp.any()
    r = find_repeat(Draft.new(JACK4, 4, 4))
    assert (r.ends, r.picks, r.repeats) == (0, 0, False)


def test_repeats() -> None:
    twill = load_fixture("twill_2_2").draft
    r = find_repeat(twill)
    assert (r.ends, r.picks, r.threading_ends, r.treadling_picks) == (4, 4, 4, 4)
    assert not r.repeats  # one repeat exactly: nothing repeats within it
    wide = make_draft(
        JACK4, STRAIGHT * 3, tieup=[[1, 2], [2, 3], [3, 4], [4, 1]], treadling=STRAIGHT * 2
    )
    r = find_repeat(wide)
    assert (r.ends, r.picks, r.woven_ends, r.woven_picks) == (4, 4, 12, 8)
    assert r.repeats
    point = make_draft(
        JACK4,
        [[1], [2], [3], [4], [3], [2]] * 2,
        tieup=[[1, 2], [2, 3], [3, 4], [4, 1]],
        treadling=STRAIGHT,
    )
    r = find_repeat(point)
    assert (r.ends, r.threading_ends) == (6, 6)


def test_long_float_rule() -> None:
    d = make_draft(JACK4, STRAIGHT, tieup=TWILL_3_1, treadling=STRAIGHT)
    assert "long_float" not in {v.rule for v in validate(d)}  # off by default
    assert DEFAULT_CONFIG.float_limit is None
    found = [
        v for v in validate(d, config=ValidationConfig(float_limit=2)) if v.rule == "long_float"
    ]
    # Without wraparound, ends 1-2 and picks 3-4 have floats of 2 at most.
    assert [v.message for v in found] == [
        "Warp floats on ends 3-4 are longer than your limit of 2 (up to 3 picks).",
        "Weft floats on picks 1-2 are longer than your limit of 2 (up to 3 ends).",
    ]
    assert found[0].location.cols == (2, 3)
    assert found[1].location.rows == (0, 1)
    wrapped = ValidationConfig(float_limit=2, float_wrap=True)
    found = [v for v in validate(d, config=wrapped) if v.rule == "long_float"]
    assert [v.location.cols or v.location.rows for v in found] == [(0, 1, 2, 3), (0, 1, 2, 3)]
    assert not [
        v for v in validate(d, config=ValidationConfig(float_limit=3)) if v.rule == "long_float"
    ]


def test_long_float_skips_threads_that_never_interlace() -> None:
    # Shaft 3 is on no treadle: end 3 never interlaces, which is its own warning.
    d = make_draft(JACK4, STRAIGHT, tieup=[[1, 2], [2, 4], [4, 1], [1, 2]], treadling=STRAIGHT)
    found = validate(d, config=ValidationConfig(float_limit=1))
    rules = {v.rule for v in found}
    assert "end_never_interlaces" in rules
    long_ends = [v.location.cols for v in found if v.rule == "long_float" and v.location.cols]
    assert all(2 not in cols for cols in long_ends)


def test_wrap_setting_reaches_the_rule() -> None:
    # End 1 is up, down, up, up: floats of 2 at most, but 3 when pick 1 follows pick 4.
    d = make_draft(JACK4, [[1], [2]], tieup=[[1], [2], [1], [1]], treadling=STRAIGHT)
    plain = ValidationConfig(float_limit=2)
    wrapped = ValidationConfig(float_limit=2, float_wrap=True)
    assert not [v for v in validate(d, config=plain) if v.rule == "long_float" and v.location.cols]
    assert [v for v in validate(d, config=wrapped) if v.rule == "long_float" and v.location.cols]
