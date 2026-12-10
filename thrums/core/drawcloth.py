"""Draw cloth mode: derive the threading, tie-up and treadling from a drawn drawdown.

DECISIONS 2026-12-09 and 2026-12-10 (stage 11). In draw mode ``draft.drawing`` (picks x
ends, True where the warp is on top) is the source of truth, and the grids follow it:

- Each distinct end pattern gets a shaft, numbered in order of first appearance, so the
  result stays stable while drawing. An end that is never up stays unthreaded (an
  unthreaded end is always under the weft).
- Each distinct pick pattern gets a treadle, numbered in order of first appearance, with
  one treadle per pick; a pick that selects nothing stays blank. In liftplan mode each
  pick selects its shafts directly.
- On a sinking shed the selected shafts are the ones that go down, so the selection is
  the complement of what the drawing raises.

When the drawing needs more shafts or treadles than the loom has, the grids keep the
last drawing that fit, and validation warns how many are needed.
"""

from __future__ import annotations

import dataclasses
from dataclasses import dataclass

import numpy as np

from thrums.core.drawdown import woven_drawdown
from thrums.core.loom import LoomProfile
from thrums.core.model import BoolGrid, ControlMode, Draft, IndexArray, ShedType


@dataclass(frozen=True)
class Need:
    """What a drawing needs: shafts, and treadles (0 in liftplan mode)."""

    shafts: int
    treadles: int

    def fits(self, loom: LoomProfile) -> bool:
        if self.shafts > loom.num_shafts:
            return False
        return loom.control_mode is ControlMode.LIFTPLAN or self.treadles <= (
            loom.num_treadles or 0
        )


def _first_appearance(rows: BoolGrid, skip_blank: bool = True) -> tuple[IndexArray, IndexArray]:
    """Number the distinct rows in order of first appearance.

    Returns (``number`` per row, -1 for blank rows when ``skip_blank``; ``first`` row index
    of each number)."""
    n = rows.shape[0]
    if n == 0:
        return np.zeros(0, dtype=np.intp), np.zeros(0, dtype=np.intp)
    packed = np.packbits(rows, axis=1) if rows.shape[1] else np.zeros((n, 1), dtype=np.uint8)
    _, first, inverse = np.unique(packed, axis=0, return_index=True, return_inverse=True)
    inverse = inverse.ravel()
    blank = ~rows.any(axis=1) if skip_blank else np.zeros(n, dtype=bool)
    keep = np.array([not blank[first[k]] for k in range(first.size)], dtype=bool)
    order = np.argsort(first[keep], kind="stable")
    numbers = np.full(first.size, -1, dtype=np.intp)
    numbers[np.flatnonzero(keep)[order]] = np.arange(order.size)
    firsts = first[keep][order]
    return numbers[inverse].astype(np.intp), firsts.astype(np.intp)


def _shed_selection(lifted: BoolGrid, loom: LoomProfile) -> BoolGrid:
    return ~lifted if loom.shed_type is ShedType.SINKING else lifted


def needs(drawing: BoolGrid, loom: LoomProfile) -> Need:
    _, rep = _first_appearance(drawing.T)
    selection = _shed_selection(drawing[:, rep], loom)
    treadles = 0
    if loom.control_mode is ControlMode.TREADLE:
        _, firsts = _first_appearance(selection)
        treadles = int(firsts.size)
    return Need(shafts=int(rep.size), treadles=treadles)


def derive(draft: Draft) -> tuple[Draft, Need]:
    """``draft`` with its grids derived from its drawing (unchanged if it does not fit the
    loom), and what the drawing needs. A draft not in draw mode is returned as is."""
    if draft.drawing is None:
        return draft, Need(0, 0)
    drawing, loom = draft.drawing, draft.loom
    shaft_of, rep = _first_appearance(drawing.T)
    selection = _shed_selection(drawing[:, rep], loom)  # (picks, shafts needed)
    if loom.control_mode is ControlMode.TREADLE:
        treadle_of, pattern = _first_appearance(selection)
        need = Need(int(rep.size), int(pattern.size))
    else:
        treadle_of, pattern = np.zeros(0, dtype=np.intp), np.zeros(0, dtype=np.intp)
        need = Need(int(rep.size), 0)
    if not need.fits(loom):
        return draft, need

    shafts, k = loom.num_shafts, int(rep.size)
    threading = np.zeros((draft.num_ends, shafts), dtype=bool)
    ends = np.flatnonzero(shaft_of >= 0)
    threading[ends, shaft_of[ends]] = True
    new = dataclasses.replace(draft, threading=threading)
    if loom.control_mode is ControlMode.TREADLE:
        treadles = loom.num_treadles or 0
        tieup = np.zeros((treadles, shafts), dtype=bool)
        tieup[: pattern.size, :k] = selection[pattern]
        treadling = np.zeros((draft.num_picks, treadles), dtype=bool)
        picks = np.flatnonzero(treadle_of >= 0)
        treadling[picks, treadle_of[picks]] = True
        new = dataclasses.replace(new, tieup=tieup, treadling=treadling)
    else:
        liftplan = np.zeros((draft.num_picks, shafts), dtype=bool)
        liftplan[:, :k] = selection
        new = dataclasses.replace(new, liftplan=liftplan)
    return new, need


def rederive(draft: Draft) -> Draft:
    return derive(draft)[0]


def misfit(draft: Draft) -> Need | None:
    """What the drawing needs, if more than the loom has; None if it fits (or no drawing)."""
    if draft.drawing is None:
        return None
    need = needs(draft.drawing, draft.loom)
    return None if need.fits(draft.loom) else need


def start_drawing(draft: Draft) -> Draft:
    """Draw mode for an open draft: its drawdown becomes the drawing, and the grids are
    rebuilt from it in first-appearance order."""
    new = dataclasses.replace(draft.copy(), drawing=woven_drawdown(draft))
    return rederive(new)


def stop_drawing(draft: Draft) -> Draft:
    """Back to the thread editor: the grids stay, and the drawdown follows them again."""
    return dataclasses.replace(draft.copy(), drawing=None)


def grids_change_on_start(draft: Draft) -> list[str]:
    """Which grids starting draw mode would renumber (for the confirm step)."""
    new = start_drawing(draft)
    names = [("threading", "threading")]
    if draft.control_mode is ControlMode.TREADLE:
        names += [("tieup", "tie-up"), ("treadling", "treadling")]
    else:
        names += [("liftplan", "liftplan")]
    return [
        label
        for attr, label in names
        if not np.array_equal(getattr(new, attr), getattr(draft, attr))
    ]
