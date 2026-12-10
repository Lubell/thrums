"""Drawdown computation (SPEC section 5)."""

from __future__ import annotations

import numpy as np
from numpy.typing import NDArray

from thrums.core.model import BoolGrid, ControlMode, Draft, IndexArray, ShedType


def _bool_matmul(a: BoolGrid, b: BoolGrid) -> BoolGrid:
    """Boolean matrix product: ``out[i, j] = any(a[i, k] and b[k, j])``.

    Uses float32 so NumPy dispatches to BLAS. Each sum counts at most 64
    shafts or a few hundred treadles, far below float32's exact-integer range.
    """
    product: NDArray[np.float32] = a.astype(np.float32) @ b.astype(np.float32)
    return product > 0


def selected_shafts(draft: Draft) -> BoolGrid:
    """Shafts selected on each pick, before shed type is applied: (num_picks, num_shafts).

    In TREADLE mode this is the liftplan derived from treadling and tie-up.
    """
    if draft.control_mode is ControlMode.LIFTPLAN:
        return draft.liftplan.copy()
    return _bool_matmul(draft.treadling, draft.tieup)


def lifted_shafts(draft: Draft) -> BoolGrid:
    """Shafts raised on each pick: (num_picks, num_shafts).

    On a SINKING shed the selected shafts go down, so the raised ones are the rest.
    """
    lifted = selected_shafts(draft)
    if draft.loom.shed_type is ShedType.SINKING:
        lifted = ~lifted
    return lifted


def woven_drawdown(draft: Draft) -> BoolGrid:
    """What the threading, tie-up and treadling (or liftplan) weave: (num_picks, num_ends),
    True where the warp is on top (SPEC 5).

    Ends threaded on no shaft are never lifted, so the weft covers them.
    """
    return _bool_matmul(lifted_shafts(draft), draft.threading.T)


def compute_drawdown(draft: Draft) -> BoolGrid:
    """The cloth: the drawing in draw cloth mode (stage 11), otherwise what the grids weave."""
    if draft.drawing is not None:
        return draft.drawing.copy()
    return woven_drawdown(draft)


def drawdown_columns(draft: Draft, ends: IndexArray) -> BoolGrid:
    """Columns ``ends`` of the drawdown: (num_picks, len(ends)).

    Equal to ``compute_drawdown(draft)[:, ends]``, but only those ends are computed,
    so a view can refresh after a threading edit without redoing the whole cloth.
    """
    if draft.drawing is not None:
        return draft.drawing[:, ends].copy()
    return _bool_matmul(lifted_shafts(draft), draft.threading[ends].T)


def drawdown_rows(draft: Draft, picks: IndexArray) -> BoolGrid:
    """Rows ``picks`` of the drawdown: (len(picks), num_ends)."""
    if draft.drawing is not None:
        return draft.drawing[picks].copy()
    if draft.control_mode is ControlMode.LIFTPLAN:
        selected = draft.liftplan[picks]
    else:
        selected = _bool_matmul(draft.treadling[picks], draft.tieup)
    if draft.loom.shed_type is ShedType.SINKING:
        selected = ~selected
    return _bool_matmul(selected, draft.threading.T)


def color_drawdown(draft: Draft, dd: BoolGrid) -> IndexArray:
    """Palette index of the visible thread in each cell: (num_picks, num_ends)."""
    result: IndexArray = np.where(dd, draft.warp_colors[None, :], draft.weft_colors[:, None])
    return result
