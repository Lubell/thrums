"""Draw cloth mode: deriving the grids from a drawing (stage 11)."""

from __future__ import annotations

import dataclasses

import numpy as np
import pytest
from hypothesis import given
from hypothesis import strategies as st

from tests.helpers import load_fixture, make_draft
from tests.strategies import bool_grids
from thrums.core.convert import change_loom, plan_loom_change
from thrums.core.drawcloth import (
    Need,
    derive,
    grids_change_on_start,
    misfit,
    needs,
    start_drawing,
    stop_drawing,
)
from thrums.core.drawdown import compute_drawdown, woven_drawdown
from thrums.core.loom import LoomProfile, LoomType
from thrums.core.model import BoolGrid, ControlMode, Draft, ShedType, resize
from thrums.core.transforms import Axis, Span, TransformError, invert_tieup, reverse
from thrums.core.validate import validate

JACK4 = LoomProfile.of_type(LoomType.FLOOR_JACK, 4, 4, name="jack")
TABLE4 = LoomProfile.of_type(LoomType.TABLE, 4, name="table")


def drawing_draft(loom: LoomProfile, drawing: BoolGrid) -> Draft:
    picks, ends = drawing.shape
    d = Draft.new(loom, ends, picks)
    return derive(dataclasses.replace(d, drawing=drawing.copy()))[0]


def shafts(d: Draft) -> list[int]:
    return [int(np.argmax(r)) + 1 if r.any() else 0 for r in d.threading]


def treadles(d: Draft) -> list[int]:
    return [int(np.argmax(r)) + 1 if r.any() else 0 for r in d.treadling]


def grid(rows: list[str]) -> BoolGrid:
    return np.array([[ch == "X" for ch in row] for row in rows], dtype=bool)


@given(
    bool_grids(6, 6),
    st.sampled_from(ControlMode),
    st.sampled_from(ShedType),
)
def test_derived_grids_weave_the_drawing(
    drawing: BoolGrid, mode: ControlMode, shed: ShedType
) -> None:
    treadles = 6 if mode is ControlMode.TREADLE else None
    loom = LoomProfile("big", LoomType.CUSTOM, 6, treadles, mode, shed)
    d = drawing_draft(loom, drawing)
    assert misfit(d) is None  # 6 ends and 6 picks always fit 6 shafts and 6 treadles
    assert np.array_equal(woven_drawdown(d), drawing)
    assert np.array_equal(compute_drawdown(d), drawing)
    if mode is ControlMode.TREADLE:
        assert (d.treadling.sum(axis=1) <= 1).all()  # one treadle per pick


def test_shafts_and_treadles_in_order_of_first_appearance() -> None:
    twill = woven_drawdown(load_fixture("twill_2_2").draft)
    d = drawing_draft(JACK4, twill)
    assert shafts(d) == [1, 2, 3, 4]
    assert treadles(d) == [1, 2, 3, 4]
    point = woven_drawdown(load_fixture("point_twill").draft)
    assert shafts(drawing_draft(JACK4, point)) == [1, 2, 3, 4, 3, 2]


def test_blank_ends_and_picks_stay_blank() -> None:
    drawing = grid(["X.X.", "....", ".X.X"])
    d = drawing_draft(JACK4, drawing)
    assert shafts(d) == [1, 2, 1, 2]
    assert treadles(d) == [1, 0, 2]  # pick 2 raises nothing: no treadle
    lonely = grid(["X..", "X.."])
    assert shafts(drawing_draft(JACK4, lonely)) == [1, 0, 0]  # never up: unthreaded


def test_needs_and_misfit_keep_the_last_drawing_that_fit() -> None:
    six = np.eye(6, dtype=bool)  # six different ends and six different picks
    assert needs(six, JACK4) == Need(shafts=6, treadles=6)
    assert needs(six, TABLE4) == Need(shafts=6, treadles=0)
    d = drawing_draft(JACK4, np.eye(4, 6, dtype=bool))  # 4 distinct ends, 2 blank
    assert misfit(d) is None
    before = d.copy()
    d.drawing = np.eye(4, 6, dtype=bool) | np.eye(4, 6, k=2, dtype=bool)
    new, need = derive(d)
    assert need == Need(shafts=6, treadles=4)
    assert np.array_equal(new.threading, before.threading)  # unchanged: does not fit
    found = [v for v in validate(new) if v.rule == "drawing_needs_more"]
    assert [v.message for v in found] == [
        "This drawing needs 6 shafts; the loom has 4. The threading, tie-up and treadling "
        "show the last drawing that fit."
    ]


def test_needs_more_treadles_and_both() -> None:
    loom = LoomProfile.of_type(LoomType.FLOOR_JACK, 4, 2, name="two")
    d = drawing_draft(loom, grid(["X...", ".X..", "..X."]))
    message = next(v.message for v in validate(d) if v.rule == "drawing_needs_more")
    assert message.startswith("This drawing needs 3 treadles; the loom has 2.")
    d.drawing = np.eye(6, 6, dtype=bool)
    d = derive(d)[0]
    message = next(v.message for v in validate(d) if v.rule == "drawing_needs_more")
    assert message.startswith(
        "This drawing needs 6 shafts and 6 treadles; the loom has 4 shafts and 2 treadles."
    )
    lift = drawing_draft(TABLE4, np.eye(5, dtype=bool))
    message = next(v.message for v in validate(lift) if v.rule == "drawing_needs_more")
    assert message.endswith("The threading and liftplan show the last drawing that fit.")


def test_start_and_stop_drawing() -> None:
    twill = load_fixture("twill_2_2").draft
    d = start_drawing(twill)
    assert np.array_equal(d.drawing, woven_drawdown(twill))  # type: ignore[arg-type]
    assert grids_change_on_start(twill) == []  # already in first-appearance order
    backwards = make_draft(
        JACK4, [[4], [3], [2], [1]], tieup=[[1, 2], [2, 3], [3, 4], [4, 1]], treadling=[[1]]
    )
    assert grids_change_on_start(backwards) == ["threading", "tie-up"]
    started = start_drawing(backwards)
    assert np.array_equal(woven_drawdown(started), woven_drawdown(backwards))  # same cloth
    stopped = stop_drawing(started)
    assert stopped.drawing is None
    assert np.array_equal(stopped.threading, started.threading)


def test_transforms_carry_the_drawing() -> None:
    d = start_drawing(load_fixture("point_twill").draft)
    assert d.drawing is not None
    flipped = reverse(d, Axis.ENDS, Span(0, 6))
    assert flipped.drawing is not None
    assert np.array_equal(flipped.drawing, d.drawing[:, ::-1])
    assert np.array_equal(woven_drawdown(flipped), flipped.drawing)
    inverted = invert_tieup(d)
    assert inverted.drawing is not None
    assert np.array_equal(inverted.drawing, ~d.drawing)
    d.drawing = np.eye(4, 6, dtype=bool) | np.eye(4, 6, k=2, dtype=bool)
    d = derive(d)[0]
    with pytest.raises(TransformError, match="Simplify the drawing or change the loom"):
        invert_tieup(d)


def test_loom_changes_and_resizing_follow_the_drawing() -> None:
    d = start_drawing(load_fixture("point_twill").draft)
    small = LoomProfile.of_type(LoomType.FLOOR_JACK, 2, 2, name="small")
    assert plan_loom_change(d, small).removals == ()
    moved, problems = change_loom(d, small)
    assert problems == []
    assert np.array_equal(moved.drawing, d.drawing)  # type: ignore[arg-type]
    assert misfit(moved) == Need(shafts=4, treadles=4)
    table = LoomProfile.of_type(LoomType.TABLE, 8, name="table 8")
    lift, _ = change_loom(d, table)
    assert np.array_equal(woven_drawdown(lift), d.drawing)  # type: ignore[arg-type]
    wider = resize(d, num_ends=8)
    assert wider.drawing is not None
    assert wider.drawing.shape == (4, 8)
    assert not wider.drawing[:, 6:].any()
