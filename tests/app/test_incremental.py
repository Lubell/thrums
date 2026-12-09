"""Incremental drawdown updates (stage 6: repaint budget after a single-cell edit)."""

from __future__ import annotations

import numpy as np
from hypothesis import given
from hypothesis import strategies as st

from tests.helpers import load_fixture
from tests.strategies import commands_for, drafts
from thrums.app.commands import Command, PaintCells, SetCell, SetThreadingShaft, Touched
from thrums.app.document import Document
from thrums.core.drawdown import compute_drawdown, drawdown_columns, drawdown_rows
from thrums.core.model import Draft, Quadrant


@given(drafts(), st.data())
def test_partial_drawdown_matches_the_full_one(draft: Draft, data: st.DataObject) -> None:
    full = compute_drawdown(draft)
    ends = np.array(
        data.draw(st.lists(st.integers(0, max(draft.num_ends - 1, 0)), max_size=5))
        if draft.num_ends
        else [],
        dtype=np.intp,
    )
    picks = np.array(
        data.draw(st.lists(st.integers(0, max(draft.num_picks - 1, 0)), max_size=5))
        if draft.num_picks
        else [],
        dtype=np.intp,
    )
    np.testing.assert_array_equal(drawdown_columns(draft, ends), full[:, ends])
    np.testing.assert_array_equal(drawdown_rows(draft, picks), full[picks, :])


@given(drafts(max_ends=10, max_picks=10), st.data())
def test_cached_drawdown_stays_exact_through_any_edits(draft: Draft, data: st.DataObject) -> None:
    """The patched cache always equals a full recomputation, through edits, undo and redo."""
    d = Document(draft)
    d.drawdown()  # warm the cache so edits patch it
    for i in range(data.draw(st.integers(1, 12))):
        d.execute(data.draw(_command(d.draft, i)))
        np.testing.assert_array_equal(d.drawdown(), compute_drawdown(d.draft))
        if data.draw(st.booleans()):
            d.undo()
            np.testing.assert_array_equal(d.drawdown(), compute_drawdown(d.draft))
            d.redo()
            np.testing.assert_array_equal(d.drawdown(), compute_drawdown(d.draft))


def _command(draft: Draft, stroke: int) -> st.SearchStrategy[Command]:
    @st.composite
    def build(draw: st.DrawFn) -> Command:
        return commands_for(draft, draw, stroke)

    return build()


def test_touched_reports_ends_and_picks() -> None:
    d = Document(load_fixture("twill_2_2").draft)
    d.execute(SetThreadingShaft(2, 1))
    assert d.last_touched == Touched(ends=frozenset({2}))
    treadle = int(np.flatnonzero(d.draft.treadling[1])[0])
    assert d.execute(SetCell(Quadrant.TREADLING, 1, treadle, False)) == []
    assert d.last_touched == Touched(picks=frozenset({1}))
    d.undo()
    # Tie-up cell for treadle 1: every pick that uses treadle 1.
    used = {int(p) for p in np.flatnonzero(d.draft.treadling[:, 0])}
    assert d.execute(SetCell(Quadrant.TIEUP, 0, 3, not d.draft.tieup[0, 3])) == []
    assert d.last_touched == Touched(picks=frozenset(used))
    d.undo()
    assert d.last_touched == Touched(picks=frozenset(used))


def test_untouched_regions_report_none() -> None:
    from thrums.app.commands import EditMeta

    d = Document(load_fixture("twill_2_2").draft)
    d.execute(EditMeta(title="x"))
    assert d.last_touched is None


def test_threading_drag_is_one_undo_step() -> None:
    d = Document(load_fixture("twill_2_2").draft)
    before = d.draft.threading.copy()
    for end in range(4):
        assert d.execute(SetThreadingShaft(end, 0, stroke=7)) == []
    np.testing.assert_array_equal(d.draft.threading[:, 0], True)
    d.undo()
    np.testing.assert_array_equal(d.draft.threading, before)
    assert not d.can_undo
    d.redo()
    np.testing.assert_array_equal(d.draft.threading[:, 0], True)


def test_threading_drag_revisiting_an_end_restores_its_original() -> None:
    d = Document(load_fixture("twill_2_2").draft)
    before = d.draft.threading.copy()
    d.execute(SetThreadingShaft(1, 3, stroke=1))
    d.execute(SetThreadingShaft(1, None, stroke=1))
    d.execute(SetThreadingShaft(2, 0, stroke=1))
    d.undo()
    np.testing.assert_array_equal(d.draft.threading, before)


def test_paint_touched_after_merge() -> None:
    d = Document(load_fixture("twill_2_2").draft)
    d.execute(PaintCells(Quadrant.THREADING, [(0, 0)], True, stroke=3))
    d.execute(PaintCells(Quadrant.THREADING, [(3, 0)], True, stroke=3))
    assert d.last_touched == Touched(ends=frozenset({3}))  # the latest piece of the stroke
    d.undo()
    assert d.last_touched == Touched(ends=frozenset({0, 3}))
