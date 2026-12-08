"""Hypothesis strategies for drafts within loom limits."""

from __future__ import annotations

import numpy as np
from hypothesis import strategies as st

from thrums.core.loom import LoomProfile, LoomType
from thrums.core.model import BoolGrid, ControlMode, Draft, ShedType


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
