"""Warp and weft color commands and removing palette colors (stage 8)."""

from __future__ import annotations

import numpy as np

from tests.helpers import load_fixture
from thrums.app.commands import (
    EditPalette,
    RemovePaletteColor,
    SetWarpColor,
    SetWeftColor,
    Touched,
)
from thrums.app.document import Document
from thrums.core.colors import SWATCHES
from thrums.core.drawdown import color_drawdown
from thrums.core.model import Draft, PaletteEntry


def _doc() -> Document:
    d = load_fixture("twill_2_2").draft
    d.palette = [*d.palette, PaletteEntry(SWATCHES[0]), PaletteEntry(SWATCHES[2])]
    return Document(d)


def test_sequence_sets_one_color_per_thread_and_undoes() -> None:
    doc = _doc()
    before = doc.draft.copy()
    assert doc.execute(SetWarpColor([0, 1, 2, 3], [2, 2, 3, 3])) == []
    assert doc.draft.warp_colors.tolist() == [2, 2, 3, 3]
    assert doc.undo()
    assert doc.draft == before


def test_a_drag_along_a_band_is_one_undo_step() -> None:
    doc = _doc()
    before = doc.draft.copy()
    for pick in range(4):
        assert doc.execute(SetWeftColor([pick], 2, stroke=7)) == []
    doc.end_merge()
    assert doc.draft.weft_colors.tolist() == [2, 2, 2, 2]
    assert doc.undo()
    assert doc.draft == before
    assert not doc.can_undo


def test_different_strokes_stay_separate() -> None:
    doc = _doc()
    doc.execute(SetWarpColor([0], 2, stroke=1))
    doc.execute(SetWarpColor([1], 2, stroke=2))
    assert doc.undo()
    assert doc.draft.warp_colors.tolist()[:2] == [2, 0]


def test_color_commands_report_touched_threads() -> None:
    d = load_fixture("twill_2_2").draft
    warp = SetWarpColor([1, 3], 1)
    warp.apply(d)
    assert warp.touched(d) == Touched(ends=frozenset({1, 3}))
    weft = SetWeftColor([0], 0)
    weft.apply(d)
    assert weft.touched(d) == Touched(picks=frozenset({0}))


def test_bad_colors_are_refused() -> None:
    doc = _doc()
    before = doc.draft.copy()
    assert doc.execute(SetWarpColor([0, 1], [1])) != []  # one color per thread
    assert doc.execute(SetWarpColor([9], 1)) != []
    assert doc.execute(SetWarpColor([0], 9)) != []
    assert doc.draft == before


def test_remove_unused_color_shifts_later_indices() -> None:
    doc = _doc()
    doc.execute(SetWarpColor([0], 3))  # end 1 uses the last color
    dd_colors = [e.color for e in doc.draft.palette]
    assert doc.execute(RemovePaletteColor(2)) == []  # color 3 is unused
    assert [e.color for e in doc.draft.palette] == dd_colors[:2] + dd_colors[3:]
    assert doc.draft.warp_colors[0] == 2  # still the same color, now at index 2
    assert doc.draft.palette[2].color == SWATCHES[2]


def test_removing_a_used_color_needs_a_replacement() -> None:
    doc = _doc()
    doc.execute(SetWarpColor([0, 1], 2))
    before = doc.draft.copy()
    problems = doc.execute(RemovePaletteColor(2))
    assert problems
    assert "choose a color to replace it" in problems[0].message
    assert doc.draft == before
    assert doc.execute(RemovePaletteColor(2, replacement=3)) == []
    # Ends 1-2 now show the old color 4, which moved down to index 2.
    assert doc.draft.warp_colors.tolist()[:2] == [2, 2]
    assert doc.draft.palette[2].color == SWATCHES[2]
    assert doc.undo()
    assert doc.draft == before


def test_the_last_color_cannot_be_removed() -> None:
    d = Draft.new(load_fixture("twill_2_2").draft.loom, 2, 2)
    d.palette = d.palette[:1]
    d.weft_colors[:] = 0
    doc = Document(d)
    assert doc.execute(RemovePaletteColor(0)) != []


def test_color_drawdown_follows_colors() -> None:
    doc = _doc()
    doc.execute(SetWarpColor([0, 1, 2, 3], 2))
    doc.execute(SetWeftColor([0, 1, 2, 3], 3))
    colors = color_drawdown(doc.draft, doc.drawdown())
    assert np.array_equal(colors == 2, doc.drawdown())
    assert set(np.unique(colors).tolist()) == {2, 3}


def test_edit_palette_rename_keeps_threads() -> None:
    doc = _doc()
    entry = PaletteEntry(SWATCHES[4])
    assert doc.execute(EditPalette.replace(doc.draft, 0, entry)) == []
    assert doc.draft.palette[0] == entry
    assert doc.draft.warp_colors.tolist() == [0, 0, 0, 0]
