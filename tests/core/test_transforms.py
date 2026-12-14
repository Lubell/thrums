"""Transforms on ranges of ends or picks, and on the whole draft (stage 10)."""

from __future__ import annotations

import numpy as np
import pytest
from hypothesis import given
from hypothesis import strategies as st

from tests.helpers import load_fixture, make_draft
from tests.strategies import drafts
from thrums.core.drawdown import compute_drawdown
from thrums.core.loom import LoomProfile, LoomType
from thrums.core.model import Draft, resize
from thrums.core.transforms import (
    Axis,
    Span,
    TransformError,
    continue_pattern,
    delete,
    fill,
    fill_changes_nothing,
    fill_suggestion,
    insert,
    invert_tieup,
    plan_delete,
    plan_fill,
    plan_treadle_as_drawn_in,
    point,
    repeat,
    reverse,
    treadle_as_drawn_in,
)

JACK4 = LoomProfile.of_type(LoomType.FLOOR_JACK, 4, 4, name="jack", max_treadles_per_pick=2)
TABLE4 = LoomProfile.of_type(LoomType.TABLE, 4, name="table")
STRAIGHT = [[1], [2], [3], [4]]
TWILL = [[1, 2], [2, 3], [3, 4], [4, 1]]


def shafts(d: Draft) -> list[int]:
    """1-based shaft of each end (0 for unthreaded)."""
    return [int(np.argmax(r)) + 1 if r.any() else 0 for r in d.threading]


def treadles(d: Draft) -> list[int]:
    return [int(np.argmax(r)) + 1 if r.any() else 0 for r in d.treadling]


def straight(ends: int = 4, picks: int = 4) -> Draft:
    d = make_draft(
        JACK4,
        [STRAIGHT[i % 4] for i in range(ends)],
        tieup=TWILL,
        treadling=[STRAIGHT[i % 4] for i in range(picks)],
    )
    d.warp_colors = np.arange(ends, dtype=np.intp) % 2
    return d


def test_insert_blank_ends_take_the_color_before_them() -> None:
    d = straight()
    d.warp_colors = np.array([0, 1, 1, 0], dtype=np.intp)
    new = insert(d, Axis.ENDS, 2, 2)
    assert shafts(new) == [1, 2, 0, 0, 3, 4]
    assert new.warp_colors.tolist() == [0, 1, 1, 1, 1, 0]
    assert insert(d, Axis.ENDS, 0, 1).warp_colors.tolist()[:2] == [0, 0]  # at the start: the next
    assert shafts(insert(d, Axis.ENDS, 4, 1)) == [1, 2, 3, 4, 0]  # after the last
    assert shafts(d) == [1, 2, 3, 4]  # the original is untouched
    with pytest.raises(TransformError):
        insert(d, Axis.ENDS, 5, 1)
    with pytest.raises(TransformError):
        insert(d, Axis.ENDS, 0, 0)


def test_delete() -> None:
    d = straight()
    new = delete(d, Axis.ENDS, Span(1, 3))
    assert shafts(new) == [1, 4]
    assert new.num_ends == 2
    assert new.warp_colors.tolist() == [0, 1]
    picks = delete(d, Axis.PICKS, Span(0, 1))
    assert treadles(picks) == [2, 3, 4]
    assert picks.weft_colors.shape == (3,)
    with pytest.raises(TransformError):
        delete(d, Axis.ENDS, Span(2, 2))
    with pytest.raises(TransformError):
        delete(d, Axis.ENDS, Span(3, 5))


def test_repeat_inserts_copies_after_the_range() -> None:
    d = straight()
    assert shafts(repeat(d, Axis.ENDS, Span(1, 3), 2)) == [1, 2, 3, 2, 3, 2, 3, 4]
    assert treadles(repeat(d, Axis.PICKS, Span(0, 4), 1)) == [1, 2, 3, 4] * 2
    with pytest.raises(TransformError):
        repeat(d, Axis.ENDS, Span(0, 1), 0)


def test_fill_copies_over_the_rest() -> None:
    d = straight(ends=7)
    new = fill(d, Axis.ENDS, Span(0, 2))
    assert shafts(new) == [1, 2, 1, 2, 1, 2, 1]
    assert new.num_ends == 7
    with pytest.raises(TransformError, match="Nothing to fill"):
        fill(d, Axis.ENDS, Span(5, 7))


def test_point_and_reverse() -> None:
    d = straight()
    assert shafts(point(d, Axis.ENDS, Span(0, 4))) == [1, 2, 3, 4, 3, 2]
    assert shafts(point(d, Axis.ENDS, Span(0, 3))) == [1, 2, 3, 2, 4]
    assert treadles(point(d, Axis.PICKS, Span(0, 4))) == [1, 2, 3, 4, 3, 2]
    with pytest.raises(TransformError, match="at least 3"):
        point(d, Axis.ENDS, Span(0, 2))
    assert shafts(reverse(d, Axis.ENDS, Span(0, 4))) == [4, 3, 2, 1]
    assert shafts(reverse(d, Axis.ENDS, Span(1, 3))) == [1, 3, 2, 4]


def test_point_makes_a_point_twill() -> None:
    d = point(straight(), Axis.ENDS, Span(0, 4))
    expected = load_fixture("point_twill").draft
    assert shafts(d) == shafts(expected)


def test_picks_in_liftplan_mode() -> None:
    d = make_draft(TABLE4, STRAIGHT, liftplan=TWILL)
    new = reverse(d, Axis.PICKS, Span(0, 4))
    assert new.liftplan.tolist() == d.liftplan[::-1].tolist()
    assert new.treadling.shape == (4, 0)
    assert insert(d, Axis.PICKS, 4, 2).liftplan.shape == (6, 4)


def test_invert_tieup_swaps_face_and_back() -> None:
    d = straight()
    inverted = invert_tieup(d)
    assert (compute_drawdown(inverted) == ~compute_drawdown(d)).all()
    assert invert_tieup(inverted) == d
    lift = make_draft(TABLE4, STRAIGHT, liftplan=[[1, 2], [], [3, 4]])
    inv = invert_tieup(lift)
    assert inv.liftplan[1].tolist() == [False] * 4  # a blank pick stays blank
    assert inv.liftplan[0].tolist() == [False, False, True, True]


def test_treadle_as_drawn_in() -> None:
    d = make_draft(JACK4, [[1], [2], [3], [4], [3], [2]], tieup=TWILL, treadling=[[1]])
    new = treadle_as_drawn_in(d)
    assert new.num_picks == 6
    assert treadles(new) == [1, 2, 3, 4, 3, 2]
    # Pick p presses the treadle numbered like end p's shaft, so the drawdown cell
    # (pick p, end e) is the tie-up cell (treadle of p, shaft of e).
    dd = compute_drawdown(new)
    s = [x - 1 for x in shafts(d)]
    assert all(dd[p, e] == d.tieup[s[p], s[e]] for p in range(6) for e in range(6))
    assert new.weft_colors.shape == (6,)
    with pytest.raises(TransformError, match="liftplan"):
        treadle_as_drawn_in(make_draft(TABLE4, STRAIGHT, liftplan=TWILL))
    few = LoomProfile.of_type(LoomType.FLOOR_JACK, 4, 2, name="two")
    with pytest.raises(TransformError, match="needs 4 treadles; this loom has 2"):
        treadle_as_drawn_in(make_draft(few, STRAIGHT, tieup=[[1], [2]], treadling=[[1]]))


def test_removal_plans() -> None:
    d = straight(ends=6)
    d.threading[4:] = False
    assert plan_delete(d, Axis.ENDS, Span(3, 6)).removals == (
        "Ends 4-6 will be removed, including the threading of end 4.",
    )
    assert plan_delete(d, Axis.PICKS, Span(0, 1)).removals == (
        "Pick 1 will be removed, including the treadling of pick 1.",
    )
    # Ends 5-6 are blank and already the colors fill would give them: nothing to confirm.
    blank_tail = straight(ends=6)
    blank_tail.threading[2:] = False
    blank_tail.warp_colors[:] = 0
    assert plan_fill(blank_tail, Axis.ENDS, Span(0, 2)).removals == ()
    # Ends 3-4 lose their threading; blank ends 5-6 lose nothing, so they are not listed.
    assert plan_fill(d, Axis.ENDS, Span(0, 2)).removals == (
        "Ends 3-4 will be replaced by repeats of ends 1-2.",
    )
    grown = straight(ends=4, picks=6)
    assert plan_treadle_as_drawn_in(grown).removals == (
        "The treadling of picks 1-4 will be replaced.",
        "Picks 5-6 will be removed, including the treadling of picks 5-6.",
    )
    blank = Draft.new(JACK4, 4, 4)
    assert plan_treadle_as_drawn_in(blank).removals == ()


@given(drafts(), st.data())
def test_range_transforms_keep_everything_else(draft: Draft, data: st.DataObject) -> None:
    axis = data.draw(st.sampled_from(Axis))
    n = draft.num_ends if axis is Axis.ENDS else draft.num_picks
    if n == 0:
        return
    start = data.draw(st.integers(0, n - 1))
    stop = data.draw(st.integers(start + 1, n))
    span = Span(start, stop)
    # Reverse twice, and insert then delete, give the draft back.
    assert reverse(reverse(draft, axis, span), axis, span) == draft
    assert delete(insert(draft, axis, start, 3), axis, Span(start, start + 3)) == draft
    copies = repeat(draft, axis, span, 2)
    assert delete(copies, axis, Span(stop, stop + 2 * len(span))) == draft
    other = Axis.PICKS if axis is Axis.ENDS else Axis.ENDS
    moved = reverse(draft, axis, span)
    if other is Axis.ENDS:
        assert np.array_equal(moved.threading, draft.threading)
    else:
        assert np.array_equal(moved.weft_colors, draft.weft_colors)
    assert moved.palette == draft.palette
    assert moved.yarns == draft.yarns
    assert moved.sett_epcm == draft.sett_epcm


# ---------------------------------------------------------------- persona fixes (2026-12-14)


def test_continue_pattern_repeats_the_shortest_repeat_into_new_threads() -> None:
    d = resize(straight(ends=6, picks=4), num_ends=12, num_picks=9)
    assert shafts(d) == [1, 2, 3, 4, 1, 2] + [0] * 6
    ends = continue_pattern(d, Axis.ENDS, 6)
    assert shafts(ends) == [1, 2, 3, 4, 1, 2, 3, 4, 1, 2, 3, 4]
    assert list(ends.warp_colors) == [0, 1] * 6
    picks = continue_pattern(ends, Axis.PICKS, 4)
    assert treadles(picks) == [1, 2, 3, 4, 1, 2, 3, 4, 1]
    assert shafts(picks) == shafts(ends)  # the other axis is untouched


def test_continue_pattern_repeats_everything_when_there_is_no_shorter_repeat() -> None:
    d = make_draft(JACK4, [[1], [3], [2], [2], []], tieup=TWILL, treadling=[[1]])
    d = continue_pattern(resize(d, num_ends=11), Axis.ENDS, 5)
    assert shafts(d) == [1, 3, 2, 2, 0, 1, 3, 2, 2, 0, 1]


def test_continue_pattern_counts_color_as_part_of_the_pattern() -> None:
    d = straight(ends=8)
    d.warp_colors = np.array([0, 0, 0, 0, 1, 1, 1, 1], dtype=np.intp)
    d = continue_pattern(resize(d, num_ends=12), Axis.ENDS, 8)
    assert shafts(d)[8:] == [1, 2, 3, 4]
    assert list(d.warp_colors[8:]) == [0, 0, 0, 0]  # the 8-end color repeat continues


def test_continue_pattern_without_new_threads_changes_nothing() -> None:
    d = straight()
    assert continue_pattern(d, Axis.ENDS, 4) is d
    assert continue_pattern(d, Axis.ENDS, 0) is d


def test_fill_suggestion_is_the_repeat_before_the_first_blank_thread() -> None:
    d = resize(straight(ends=6), num_ends=16)
    assert fill_suggestion(d, Axis.ENDS) == Span(0, 4)
    filled = fill(d, Axis.ENDS, Span(0, 4))
    assert shafts(filled) == [1, 2, 3, 4] * 4


def test_fill_suggestion_without_a_shorter_repeat_is_all_the_drafted_threads() -> None:
    d = make_draft(JACK4, [[1], [3], [2], [], [], []], tieup=TWILL, treadling=[[1]])
    assert fill_suggestion(d, Axis.ENDS) == Span(0, 3)


def test_fill_suggestion_is_none_when_the_first_thread_is_blank() -> None:
    d = make_draft(JACK4, [[], [1], [2]], tieup=TWILL, treadling=[[1]])
    assert fill_suggestion(d, Axis.ENDS) is None


def test_fill_changes_nothing_when_the_threads_already_repeat() -> None:
    d = straight(ends=8)
    assert fill_changes_nothing(d, Axis.ENDS, Span(0, 4))
    assert fill_changes_nothing(d, Axis.ENDS, Span(0, 8))
    assert not fill_changes_nothing(d, Axis.ENDS, Span(0, 3))
    assert not fill_changes_nothing(resize(d, num_ends=10), Axis.ENDS, Span(0, 4))
