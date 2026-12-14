"""Stage 10 transforms as commands: every one applies, undoes and redoes exactly."""

from __future__ import annotations

import pytest

from tests.helpers import load_fixture, make_draft
from thrums.app.commands import (
    Command,
    DeleteThreads,
    FillThreads,
    FlipShed,
    InsertThreads,
    InvertTieup,
    PointThreads,
    RepeatThreads,
    ResizeDraft,
    ReverseThreads,
    TreadleAsDrawnIn,
)
from thrums.app.document import Document
from thrums.core.loom import LoomProfile, LoomType
from thrums.core.transforms import Axis, Span

COMMANDS: list[Command] = [
    InsertThreads(axis=Axis.ENDS, at=2, how_many=3),
    InsertThreads(axis=Axis.PICKS, at=0, how_many=1),
    DeleteThreads(axis=Axis.ENDS, span=Span(0, 2)),
    DeleteThreads(axis=Axis.PICKS, span=Span(1, 4)),
    RepeatThreads(axis=Axis.ENDS, span=Span(0, 4), times=2),
    FillThreads(axis=Axis.PICKS, span=Span(0, 1)),
    PointThreads(axis=Axis.ENDS, span=Span(0, 4)),
    ReverseThreads(axis=Axis.PICKS, span=Span(0, 4)),
    InvertTieup(),
    TreadleAsDrawnIn(),
    FlipShed(),
]


@pytest.mark.parametrize("cmd", COMMANDS, ids=lambda c: type(c).__name__)
def test_apply_undo_redo(cmd: Command) -> None:
    # The point twill: treadled straight, threaded 1 2 3 4 3 2, so every transform changes it.
    doc = Document(load_fixture("point_twill").draft)
    before = doc.draft.copy()
    assert doc.execute(cmd) == []
    after = doc.draft.copy()
    assert after != before
    assert doc.undo_label == cmd.label
    doc.undo()
    assert doc.draft == before
    doc.redo()
    assert doc.draft == after


def test_impossible_transforms_are_refused_and_change_nothing() -> None:
    doc = Document(load_fixture("twill_2_2").draft)
    before = doc.draft.copy()
    problems = doc.execute(PointThreads(axis=Axis.ENDS, span=Span(0, 2)))
    assert "at least 3 ends" in problems[0].message
    assert doc.execute(DeleteThreads(axis=Axis.ENDS, span=Span(3, 9)))
    assert doc.draft == before
    assert not doc.can_undo


def test_hard_violations_refuse_treadle_as_drawn_in() -> None:
    # An end on two shafts needs two treadles on one pick; this loom allows one.
    loom = LoomProfile.of_type(LoomType.FLOOR_JACK, 4, 4, name="one", max_treadles_per_pick=1)
    d = make_draft(loom, [[1, 2], [3]], tieup=[[1], [2], [3], [4]], treadling=[[1]])
    doc = Document(d)
    problems = doc.execute(TreadleAsDrawnIn())
    assert problems
    assert problems[0].rule == "treadles_per_pick"
    assert doc.draft == d


def test_resize_continuing_the_pattern_is_one_undo_step() -> None:
    """Persona fixes: Resize Draft can fill the new threads; Undo goes straight back."""
    doc = Document(load_fixture("twill_2_2").draft)
    before = doc.draft.copy()
    n_ends, n_picks = before.num_ends, before.num_picks
    assert (
        doc.execute(ResizeDraft(num_ends=n_ends * 2, num_picks=n_picks + 3, continue_pattern=True))
        == []
    )
    d = doc.draft
    assert (d.threading[n_ends:] == before.threading).all()
    assert (d.warp_colors[n_ends:] == before.warp_colors).all()
    assert d.treadling[n_picks:].any(axis=1).all()  # no empty picks
    assert doc.undo_label == "Resize draft"
    doc.undo()
    assert doc.draft == before
    assert not doc.can_undo
