"""Each command: apply then revert restores the draft exactly; bad input is refused cleanly."""

from __future__ import annotations

import dataclasses
from collections.abc import Callable

import pytest

from tests.helpers import load_fixture, make_draft
from thrums.app.commands import (
    ChangeLoom,
    Command,
    CommandRejectedError,
    EditMeta,
    EditPalette,
    PaintCells,
    Region,
    ResizeDraft,
    SetCell,
    SetThreadingShaft,
    SetWarpColor,
    SetWeftColor,
)
from thrums.core.loom import LoomProfile, LoomType
from thrums.core.model import Color, Draft, PaletteEntry, Quadrant

TWILL = "twill_2_2"
LIFT = "twill_2_2_liftplan"
RED = PaletteEntry(Color(180, 40, 40, "Red"))

CASES: list[tuple[str, str, Callable[[Draft], Command]]] = [
    ("set threading cell", TWILL, lambda d: SetCell(Quadrant.THREADING, 0, 3, True)),
    ("clear tie-up cell", TWILL, lambda d: SetCell(Quadrant.TIEUP, 0, 0, False)),
    ("clear treadling cell", TWILL, lambda d: SetCell(Quadrant.TREADLING, 2, 2, False)),
    ("set liftplan cell", LIFT, lambda d: SetCell(Quadrant.LIFTPLAN, 1, 3, True)),
    ("paint", TWILL, lambda d: PaintCells(Quadrant.THREADING, [(0, 1), (1, 1), (0, 1)], True)),
    ("paint liftplan", LIFT, lambda d: PaintCells(Quadrant.LIFTPLAN, [(0, 0), (3, 3)], False)),
    ("thread", TWILL, lambda d: SetThreadingShaft(2, 0)),
    ("unthread", TWILL, lambda d: SetThreadingShaft(2, None)),
    ("warp color", TWILL, lambda d: SetWarpColor([0, 2], 1)),
    ("weft color", TWILL, lambda d: SetWeftColor([3], 0)),
    ("add color", TWILL, lambda d: EditPalette.add(d, RED)),
    ("change color", TWILL, lambda d: EditPalette.replace(d, 0, RED)),
    ("grow", TWILL, lambda d: ResizeDraft(num_ends=8, num_picks=6, num_shafts=6, num_treadles=6)),
    ("shrink", TWILL, lambda d: ResizeDraft(num_ends=2, num_picks=1)),
    (
        "grow, continuing the pattern",
        TWILL,
        lambda d: ResizeDraft(num_ends=11, num_picks=9, continue_pattern=True),
    ),
    ("change loom", TWILL, lambda d: ChangeLoom(loom=LoomProfile.of_type(LoomType.TABLE, 8))),
    ("meta", TWILL, lambda d: EditMeta(title="New", notes="n")),
]


@pytest.mark.parametrize(("name", "fixture", "make"), CASES, ids=[c[0] for c in CASES])
def test_apply_then_revert_restores_exactly(
    name: str, fixture: str, make: Callable[[Draft], Command]
) -> None:
    draft = load_fixture(fixture).draft
    before = draft.copy()
    cmd = make(draft)
    cmd.apply(draft)
    assert draft != before, f"{name} changed nothing"
    draft.check_shapes()
    after = draft.copy()
    cmd.revert(draft)
    assert draft == before
    cmd.apply(draft)  # redo
    assert draft == after


def test_set_cell_values() -> None:
    d = load_fixture(TWILL).draft
    SetCell(Quadrant.THREADING, 0, 3, True).apply(d)
    assert d.threading[0].tolist() == [True, False, False, True]


def test_set_threading_shaft_replaces_row() -> None:
    d = make_draft(LoomProfile.of_type(LoomType.TABLE, 4), [[1, 3]], liftplan=[[1]])
    SetThreadingShaft(0, 1).apply(d)
    assert d.threading[0].tolist() == [False, True, False, False]


def test_paint_merges_same_stroke_only() -> None:
    a = PaintCells(Quadrant.THREADING, [(0, 0)], True, stroke=1)
    d = load_fixture(TWILL).draft
    a.apply(d)
    same = PaintCells(Quadrant.THREADING, [(1, 0)], True, stroke=1)
    same.apply(d)
    assert a.merge(same)
    assert list(a.cells) == [(0, 0), (1, 0)]
    other_stroke = PaintCells(Quadrant.THREADING, [(2, 0)], True, stroke=2)
    other_value = PaintCells(Quadrant.THREADING, [(2, 0)], False, stroke=1)
    other_grid = PaintCells(Quadrant.TREADLING, [(2, 0)], True, stroke=1)
    no_stroke = PaintCells(Quadrant.THREADING, [(2, 0)], True)
    for cmd in (other_stroke, other_value, other_grid):
        assert not a.merge(cmd)
    assert not no_stroke.merge(dataclasses.replace(no_stroke))
    assert not SetCell(Quadrant.THREADING, 0, 0, True).merge(a)


def test_merged_paint_reverts_to_before_stroke() -> None:
    d = load_fixture(TWILL).draft
    before = d.copy()
    a = PaintCells(Quadrant.THREADING, [(0, 1)], True, stroke=7)
    a.apply(d)
    b = PaintCells(Quadrant.THREADING, [(0, 1), (1, 3)], True, stroke=7)
    b.apply(d)  # (0, 1) is already True here; the merge must keep its original False
    assert a.merge(b)
    a.revert(d)
    assert d == before


@pytest.mark.parametrize(
    ("fixture", "cmd", "message"),
    [
        (TWILL, SetCell(Quadrant.THREADING, 9, 0, True), "outside the grid"),
        (TWILL, SetCell(Quadrant.LIFTPLAN, 0, 0, True), "uses treadling"),
        (LIFT, SetCell(Quadrant.TIEUP, 0, 0, True), "uses a liftplan"),
        (TWILL, SetCell(Quadrant.DRAWDOWN, 0, 0, True), "can't be changed by clicking it"),
        (TWILL, PaintCells(Quadrant.THREADING, [(0, 0), (0, 9)], True), "outside the grid"),
        (TWILL, SetThreadingShaft(9, 0), "end 10 does not exist"),
        (TWILL, SetThreadingShaft(0, 4), "shaft 5 does not exist"),
        (TWILL, SetWarpColor([0, 4], 0), "does not exist"),
        (TWILL, SetWeftColor([0], 5), "palette color 5"),
        (TWILL, EditPalette([]), "at least one color"),
        (TWILL, EditPalette([RED]), "still used"),
        (TWILL, ResizeDraft(num_ends=-1), "cannot be negative"),
        (LIFT, ResizeDraft(num_treadles=3), "no treadles"),
        (TWILL, ResizeDraft(num_shafts=70), "2 to 64 shafts"),
        (TWILL, ChangeLoom(loom=LoomProfile.of_type(LoomType.FLOOR_JACK, 2, 4)), "shafts"),
        (TWILL, ChangeLoom(), "no loom"),
    ],
)
def test_rejected_commands_leave_draft_unchanged(fixture: str, cmd: Command, message: str) -> None:
    d = load_fixture(fixture).draft
    before = d.copy()
    with pytest.raises(CommandRejectedError, match=message):
        cmd.apply(d)
    assert d == before


def test_change_loom_rejection_carries_violations() -> None:
    d = load_fixture(TWILL).draft
    with pytest.raises(CommandRejectedError) as exc:
        ChangeLoom(loom=LoomProfile.of_type(LoomType.FLOOR_JACK, 2, 4)).apply(d)
    assert exc.value.violations
    assert exc.value.violations[0].rule == "shaft_out_of_range"


def test_regions() -> None:
    assert SetCell(Quadrant.TIEUP, 0, 0, True).regions == {Region.TIEUP, Region.DRAWDOWN}
    assert SetWeftColor([0], 0).regions == {Region.WEFT_COLORS, Region.DRAWDOWN}
    assert EditMeta(title="x").regions == {Region.META}
    assert Region.STRUCTURE in ResizeDraft(num_ends=1).regions


def test_edit_meta_keeps_unset_fields() -> None:
    d = load_fixture(TWILL).draft
    d.meta.author = "A"
    EditMeta(title="T").apply(d)
    assert d.meta.title == "T"
    assert d.meta.author == "A"


def test_labels() -> None:
    d = load_fixture(TWILL).draft
    assert EditPalette.add(d, RED).label == "Add color"
    assert SetThreadingShaft(0, 0).label == "Set threading"
    assert ResizeDraft().label == "Resize draft"
