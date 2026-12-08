"""Hypothesis strategies for drafts within loom limits."""

from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING, Any

import numpy as np
from hypothesis import strategies as st

from thrums.core.loom import LoomProfile, LoomType
from thrums.core.model import BoolGrid, ControlMode, Draft, ShedType

if TYPE_CHECKING:
    from thrums.app.commands import Command


def bool_grids(rows: int, cols: int) -> st.SearchStrategy[BoolGrid]:
    return st.lists(st.booleans(), min_size=rows * cols, max_size=rows * cols).map(
        lambda flat: np.array(flat, dtype=np.bool_).reshape(rows, cols)
    )


def treadle_looms(max_shafts: int = 16, max_treadles: int = 12) -> st.SearchStrategy[LoomProfile]:
    return st.builds(
        lambda shafts, treadles, shed: LoomProfile(
            name="test loom",
            loom_type=LoomType.CUSTOM,
            num_shafts=shafts,
            num_treadles=treadles,
            control_mode=ControlMode.TREADLE,
            shed_type=shed,
            max_treadles_per_pick=treadles,
        ),
        st.integers(2, max_shafts),
        st.integers(1, max_treadles),
        st.sampled_from(ShedType),
    )


@st.composite
def treadle_drafts(draw: st.DrawFn, max_ends: int = 24, max_picks: int = 24) -> Draft:
    """Random TREADLE-mode drafts. Threading may have empty or multi-shaft ends."""
    loom = draw(treadle_looms())
    ends = draw(st.integers(0, max_ends))
    picks = draw(st.integers(0, max_picks))
    draft = Draft.new(loom, ends, picks)
    draft.threading = draw(bool_grids(ends, loom.num_shafts))
    draft.tieup = draw(bool_grids(draft.num_treadles, loom.num_shafts))
    draft.treadling = draw(bool_grids(picks, draft.num_treadles))
    draft.check_shapes()
    return draft


# ---------------------------------------------------------------- commands (stage 3)


def commands_for(draft: Draft, draw: Callable[..., Any], stroke: int) -> Command:
    """One random command that makes sense for the current ``draft`` (it may still be
    refused, for example by treadles_per_pick or a smaller loom)."""
    from thrums.app import commands as c
    from thrums.core.model import Color, PaletteEntry, Quadrant

    treadle = draft.control_mode is ControlMode.TREADLE
    grids = [Quadrant.THREADING] + (
        [Quadrant.TIEUP, Quadrant.TREADLING] if treadle else [Quadrant.LIFTPLAN]
    )
    nonempty = [q for q in grids if min(getattr(draft, q.value.lower()).shape) > 0]
    kinds = ["meta", "resize", "loom", "palette"]
    if nonempty:
        kinds += ["cell", "paint", "paint"]
    if draft.num_ends:
        kinds += ["thread", "warp"]
    if draft.num_picks:
        kinds += ["weft"]
    kind = draw(st.sampled_from(kinds))

    def cell(q: Quadrant) -> tuple[int, int]:
        rows, cols = getattr(draft, q.value.lower()).shape
        return draw(st.integers(0, rows - 1)), draw(st.integers(0, cols - 1))

    if kind == "cell":
        q = draw(st.sampled_from(nonempty))
        r, col = cell(q)
        return c.SetCell(q, r, col, draw(st.booleans()))
    if kind == "paint":
        q = draw(st.sampled_from(nonempty))
        pts = draw(st.lists(st.builds(lambda: cell(q)), min_size=1, max_size=5))
        return c.PaintCells(
            q, pts, draw(st.booleans()), stroke=draw(st.sampled_from([stroke, None]))
        )
    if kind == "thread":
        shaft = draw(st.none() | st.integers(0, draft.num_shafts - 1))
        return c.SetThreadingShaft(draw(st.integers(0, draft.num_ends - 1)), shaft)
    if kind in ("warp", "weft"):
        n = draft.num_ends if kind == "warp" else draft.num_picks
        idx = draw(st.lists(st.integers(0, n - 1), min_size=1, max_size=4))
        color = draw(st.integers(0, len(draft.palette) - 1))
        return c.SetWarpColor(idx, color) if kind == "warp" else c.SetWeftColor(idx, color)
    if kind == "palette":
        rgb = draw(st.tuples(st.integers(0, 255), st.integers(0, 255), st.integers(0, 255)))
        return c.EditPalette.add(draft, PaletteEntry(Color(*rgb)))
    if kind == "resize":
        return c.ResizeDraft(
            num_ends=draw(st.integers(0, 12)),
            num_picks=draw(st.integers(0, 12)),
            num_shafts=draw(st.integers(2, 8)),
            num_treadles=draw(st.integers(1, 8)) if treadle else None,
        )
    if kind == "loom":
        return c.ChangeLoom(loom=draw(any_looms()))
    return c.EditMeta(
        title=draw(st.text(max_size=10)), notes=draw(st.none() | st.text(max_size=10))
    )


def any_looms() -> st.SearchStrategy[LoomProfile]:
    liftplan = st.builds(
        lambda shafts, shed: LoomProfile(
            "lift", LoomType.CUSTOM, shafts, None, ControlMode.LIFTPLAN, shed
        ),
        st.integers(2, 10),
        st.sampled_from(ShedType),
    )
    treadle = st.builds(
        lambda shafts, treadles, shed, feet: LoomProfile(
            "treadle",
            LoomType.CUSTOM,
            shafts,
            treadles,
            ControlMode.TREADLE,
            shed,
            max_treadles_per_pick=feet,
        ),
        st.integers(2, 10),
        st.integers(1, 12),
        st.sampled_from(ShedType),
        st.integers(1, 3),
    )
    return liftplan | treadle
