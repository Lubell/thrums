"""Conversion between control modes and looms (SPEC 6.4).

None of these functions drops data silently. When something does not fit the
target loom they return the draft unchanged (a copy) together with the HARD
violations that explain why; callers check the list before using the draft.
"""

from __future__ import annotations

import dataclasses

import numpy as np

from thrums.core.drawdown import lifted_shafts, selected_shafts
from thrums.core.loom import DEFAULT_MODES, LoomProfile, LoomType
from thrums.core.model import BoolGrid, ControlMode, Draft, Quadrant, ShedType, resize
from thrums.core.validate import Location, Severity, Violation, hard_violations


def to_liftplan(draft: Draft) -> Draft:
    """Return a LIFTPLAN-mode copy of ``draft`` with an identical drawdown. Always lossless.

    The copy's loom keeps everything except the control mode and treadle count.
    A typed treadle loom (jack, counterbalance, countermarch) cannot use a
    liftplan, so its type becomes CUSTOM.
    """
    if draft.control_mode is ControlMode.LIFTPLAN:
        return draft.copy()
    loom_type = draft.loom.loom_type
    if DEFAULT_MODES.get(loom_type, (ControlMode.LIFTPLAN,))[0] is not ControlMode.LIFTPLAN:
        loom_type = LoomType.CUSTOM
    loom = dataclasses.replace(
        draft.loom, loom_type=loom_type, control_mode=ControlMode.LIFTPLAN, num_treadles=None
    )
    return _with_selection(draft, loom, selected_shafts(draft))


def _fit_shafts(grid: BoolGrid, shafts: int, fill: bool = False) -> BoolGrid:
    out = np.full((grid.shape[0], shafts), fill, dtype=np.bool_)
    n = min(shafts, grid.shape[1])
    out[:, :n] = grid[:, :n]
    return out


def _target_selection(draft: Draft, loom: LoomProfile) -> BoolGrid:
    """Selected shafts per pick on ``loom`` that give the same raised shafts as ``draft``.

    Shafts the source does not have are down; shafts beyond the target are dropped
    (callers check first that nothing is threaded on them).
    """
    lifted = _fit_shafts(lifted_shafts(draft), loom.num_shafts)
    return lifted if loom.shed_type is ShedType.RISING else ~lifted


def _with_selection(draft: Draft, loom: LoomProfile, selection: BoolGrid) -> Draft:
    """A LIFTPLAN draft on ``loom`` with ``selection`` as its liftplan."""
    out = draft.copy()
    out.loom = loom
    out.threading = _fit_shafts(draft.threading, loom.num_shafts)
    out.liftplan = selection
    out.tieup = np.zeros((0, loom.num_shafts), dtype=np.bool_)
    out.treadling = np.zeros((draft.num_picks, 0), dtype=np.bool_)
    out.check_shapes()
    return out


def _shaft_problems(draft: Draft, loom: LoomProfile) -> list[Violation]:
    """Marks (threading, tie-up or liftplan) on shafts that ``loom`` does not have."""
    return [v for v in hard_violations(draft, loom) if v.rule == "shaft_out_of_range"]


def to_treadling(draft: Draft, loom: LoomProfile) -> tuple[Draft, list[Violation]]:
    """Convert to TREADLE mode on ``loom``, with an identical drawdown.

    Builds a tie-up with one treadle per distinct non-empty lift row, in order
    of first use; picks that lift nothing press no treadle. If that needs more
    treadles than ``loom`` has, or the draft marks shafts the loom lacks,
    returns the draft unchanged with HARD violations.
    """
    if loom.control_mode is not ControlMode.TREADLE:
        raise ValueError("to_treadling needs a treadle loom")
    problems = _shaft_problems(draft, loom)
    if problems:
        return draft.copy(), problems

    selection = _target_selection(draft, loom)
    rows: list[tuple[bool, ...]] = []
    index: dict[tuple[bool, ...], int] = {}
    pick_treadle: list[int | None] = []
    for row in selection:
        key = tuple(bool(v) for v in row)
        if not any(key):
            pick_treadle.append(None)
            continue
        if key not in index:
            index[key] = len(rows)
            rows.append(key)
        pick_treadle.append(index[key])

    treadles = loom.num_treadles or 0
    if len(rows) > treadles:
        return draft.copy(), [
            Violation(
                "treadle_out_of_range",
                Severity.HARD,
                Location(Quadrant.TREADLING),
                f"This draft needs {len(rows)} different treadle tie-ups, but the loom has "
                f"{treadles} treadles. Use a loom with more treadles or a liftplan loom.",
            )
        ]

    out = draft.copy()
    out.loom = loom
    out.threading = _fit_shafts(draft.threading, loom.num_shafts)
    out.tieup = np.zeros((treadles, loom.num_shafts), dtype=np.bool_)
    if rows:
        out.tieup[: len(rows)] = np.array(rows, dtype=np.bool_)
    out.treadling = np.zeros((draft.num_picks, treadles), dtype=np.bool_)
    for p, t in enumerate(pick_treadle):
        if t is not None:
            out.treadling[p, t] = True
    out.liftplan = np.zeros((0, loom.num_shafts), dtype=np.bool_)
    out.check_shapes()
    return out, []


def change_loom(draft: Draft, new_loom: LoomProfile) -> tuple[Draft, list[Violation]]:
    """Move ``draft`` to ``new_loom``, converting control mode and shed type as needed.

    The drawdown is preserved. If anything does not fit (marks on shafts or
    treadles the new loom lacks, too many treadles per pick, too many distinct
    lifts for its treadles), returns the draft unchanged with HARD violations.
    Removing content first is the caller's job, after the user confirms (SPEC 14.2).
    """
    src_treadle = draft.control_mode is ControlMode.TREADLE
    dst_treadle = new_loom.control_mode is ControlMode.TREADLE

    if src_treadle and dst_treadle and draft.loom.shed_type is new_loom.shed_type:
        problems = hard_violations(draft, new_loom)
        if problems:
            return draft.copy(), problems
        out = resize(draft, num_shafts=new_loom.num_shafts, num_treadles=new_loom.num_treadles)
        out.loom = new_loom
        out.check_shapes()
        return out, []

    if dst_treadle:
        return to_treadling(draft, new_loom)

    problems = _shaft_problems(draft, new_loom)
    if problems:
        return draft.copy(), problems
    return _with_selection(draft, new_loom, _target_selection(draft, new_loom)), []
