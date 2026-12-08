"""Document: execute, HARD rejection, undo/redo, merging, dirty state, caching, callbacks."""

from __future__ import annotations

import dataclasses

import numpy as np
from hypothesis import given
from hypothesis import strategies as st

from tests.helpers import load_fixture
from tests.strategies import commands_for, treadle_drafts
from thrums.app.commands import (
    EditMeta,
    PaintCells,
    Region,
    ResizeDraft,
    SetCell,
    SetThreadingShaft,
)
from thrums.app.document import Document
from thrums.core.drawdown import compute_drawdown
from thrums.core.model import Draft, Quadrant
from thrums.core.validate import Severity, has_hard, validate


def doc(name: str = "twill_2_2") -> Document:
    return Document(load_fixture(name).draft)


def test_execute_and_undo_redo() -> None:
    d = doc()
    before = d.draft.copy()
    assert d.execute(SetCell(Quadrant.THREADING, 0, 3, True)) == []
    after = d.draft.copy()
    assert d.can_undo
    assert not d.can_redo
    assert d.undo_label == "Toggle cell"
    assert d.undo()
    assert d.draft == before
    assert d.redo_label == "Toggle cell"
    assert d.redo()
    assert d.draft == after
    assert not d.redo()


def test_undo_with_nothing_to_undo() -> None:
    d = doc()
    assert not d.undo()
    assert d.undo_label is None
    assert d.redo_label is None


def test_hard_violation_is_rejected_and_state_unchanged() -> None:
    d = doc()  # the fixture loom allows 1 treadle per pick
    before = d.draft.copy()
    problems = d.execute(SetCell(Quadrant.TREADLING, 0, 1, True))
    assert problems
    assert all(v.severity is Severity.HARD for v in problems)
    assert problems[0].rule == "treadles_per_pick"
    assert "Pick 1 presses more than 1 treadle" in problems[0].message
    assert d.draft == before
    assert not d.can_undo
    assert not d.dirty
    assert d.last_rejection == problems


def test_rejected_command_error_becomes_violation() -> None:
    d = doc()
    problems = d.execute(SetThreadingShaft(0, 9))
    assert [v.rule for v in problems] == ["command_rejected"]
    assert "shaft 10 does not exist" in problems[0].message
    assert not d.can_undo


def test_rejection_does_not_notify() -> None:
    d = doc()
    seen: list[frozenset[Region]] = []
    d.on_changed(seen.append)
    d.execute(SetCell(Quadrant.TREADLING, 0, 1, True))
    assert seen == []


def test_new_command_clears_redo() -> None:
    d = doc()
    d.execute(SetCell(Quadrant.THREADING, 0, 3, True))
    d.undo()
    d.execute(SetCell(Quadrant.THREADING, 1, 3, True))
    assert not d.can_redo


def test_drag_merges_into_one_undo_step() -> None:
    d = doc()
    before = d.draft.copy()
    for end in range(4):
        assert d.execute(PaintCells(Quadrant.THREADING, [(end, 3)], True, stroke=1)) == []
    d.end_merge()
    assert d.undo_label == "Paint cells"
    assert d.draft.threading[:, 3].all()
    assert d.undo()
    assert d.draft == before
    assert not d.can_undo


def test_end_merge_separates_strokes_with_same_id() -> None:
    d = doc()
    d.execute(PaintCells(Quadrant.THREADING, [(0, 3)], True, stroke=1))
    d.end_merge()
    d.execute(PaintCells(Quadrant.THREADING, [(1, 3)], True, stroke=1))
    d.undo()
    assert d.can_undo  # the first stroke is still there


def test_rejected_paint_mid_drag_keeps_earlier_cells() -> None:
    d = doc()
    d.execute(PaintCells(Quadrant.TREADLING, [(0, 0)], True, stroke=3))
    assert d.execute(PaintCells(Quadrant.TREADLING, [(1, 0)], True, stroke=3))  # 2 treadles
    assert d.execute(PaintCells(Quadrant.THREADING, [(0, 3)], True, stroke=3)) == []
    d.end_merge()
    assert d.draft.treadling[1].tolist() == [False, True, False, False]


def test_dirty_tracking() -> None:
    d = doc()
    assert not d.dirty
    d.execute(SetCell(Quadrant.THREADING, 0, 3, True))
    assert d.dirty
    d.mark_saved()
    assert not d.dirty
    d.undo()
    assert d.dirty
    d.redo()
    assert not d.dirty


def test_dirty_after_merge_into_saved_command() -> None:
    d = doc()
    d.execute(PaintCells(Quadrant.THREADING, [(0, 3)], True, stroke=1))
    d.mark_saved()  # also ends the merge window
    d.execute(PaintCells(Quadrant.THREADING, [(1, 3)], True, stroke=1))
    assert d.dirty
    assert d.undo()
    assert not d.dirty


def test_dirty_when_saved_state_is_discarded() -> None:
    d = doc()
    d.execute(SetCell(Quadrant.THREADING, 0, 3, True))
    d.mark_saved()
    d.undo()
    d.execute(SetCell(Quadrant.THREADING, 1, 3, True))
    assert d.dirty
    d.undo()
    assert d.dirty  # the saved version is gone from history


def test_mark_saved_sets_path(tmp_path: object) -> None:
    from pathlib import Path

    d = doc()
    d.mark_saved(Path("x.thrums"))
    assert d.path == Path("x.thrums")


def test_undo_limit() -> None:
    d = Document(load_fixture("twill_2_2").draft, undo_limit=3)
    for i in range(5):
        d.execute(EditMeta(title=str(i)))
    undone = 0
    while d.undo():
        undone += 1
    assert undone == 3
    assert d.draft.meta.title == "1"
    assert d.dirty  # the saved (opening) state fell off the history


def test_drawdown_cache_invalidation() -> None:
    d = doc()
    first = d.drawdown()
    assert d.drawdown() is first
    assert not first.flags.writeable
    d.execute(EditMeta(title="x"))
    assert d.drawdown() is first  # meta does not touch the drawdown
    d.execute(SetCell(Quadrant.THREADING, 0, 3, True))
    assert d.drawdown() is not first
    np.testing.assert_array_equal(d.drawdown(), compute_drawdown(d.draft))
    d.undo()
    np.testing.assert_array_equal(d.drawdown(), first)


def test_violations_are_cached_and_refreshed() -> None:
    d = doc()
    assert d.violations() == []
    d.execute(SetThreadingShaft(3, None))
    assert {v.rule for v in d.violations()} == {"end_never_interlaces", "unused_shaft"}
    d.undo()
    assert d.violations() == []


def test_listeners_get_regions_and_can_unsubscribe() -> None:
    d = doc()
    seen: list[frozenset[Region]] = []
    unsubscribe = d.on_changed(seen.append)
    d.execute(SetCell(Quadrant.TIEUP, 0, 3, True))
    d.undo()
    d.execute(ResizeDraft(num_ends=6))
    assert seen[0] == {Region.TIEUP, Region.DRAWDOWN}
    assert seen[1] == {Region.TIEUP, Region.DRAWDOWN}
    assert Region.STRUCTURE in seen[2]
    unsubscribe()
    d.execute(EditMeta(title="quiet"))
    assert len(seen) == 3


def test_replace_draft_clears_history() -> None:
    d = doc()
    d.execute(EditMeta(title="x"))
    d.replace_draft(load_fixture("plain_weave").draft)
    assert not d.can_undo
    assert not d.dirty
    assert d.draft.num_ends == 4


# ---------------------------------------------------------------- property tests (SPEC 14.1)


@given(treadle_drafts(max_ends=8, max_picks=8), st.data())
def test_random_command_sequences_undo_and_redo_exactly(draft: Draft, data: st.DataObject) -> None:
    d = Document(draft.copy())
    original = draft.copy()
    accepted = 0
    for step in range(data.draw(st.integers(1, 15))):
        cmd = commands_for(d.draft, data.draw, stroke=step // 3)
        before = d.draft.copy()
        if d.execute(cmd):
            assert d.draft == before  # refused: unchanged
        else:
            accepted += 1
        if data.draw(st.booleans()):
            d.end_merge()
        assert not has_hard(validate(d.draft)), "a command left a HARD violation"
        d.draft.check_shapes()
    final = d.draft.copy()
    while d.undo():
        pass
    assert d.draft == original
    assert not d.dirty
    while d.redo():
        pass
    assert d.draft == final
    assert d.dirty == d.can_undo  # dirty exactly when some command is recorded
    assert d.can_undo or accepted == 0


def test_document_never_holds_hard_violation_after_resize_to_one_treadle() -> None:
    # Two-treadle picks plus shrinking treadles: the resize keeps what fits, and
    # any HARD result is refused.
    loom = dataclasses.replace(load_fixture("twill_2_2").draft.loom, max_treadles_per_pick=2)
    draft = load_fixture("twill_2_2").draft
    draft.loom = loom
    d = Document(draft)
    assert d.execute(SetCell(Quadrant.TREADLING, 0, 1, True)) == []
    d.execute(ResizeDraft(num_treadles=1))
    assert not has_hard(validate(d.draft))
