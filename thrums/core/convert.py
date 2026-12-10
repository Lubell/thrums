"""Conversion between control modes and looms (SPEC 6.4).

None of these functions drops data silently. When something does not fit the
target loom they return the draft unchanged (a copy) together with the HARD
violations that explain why; callers check the list before using the draft.
"""

from __future__ import annotations

import dataclasses
from dataclasses import dataclass

import numpy as np

from thrums.core.drawcloth import rederive
from thrums.core.drawdown import lifted_shafts, selected_shafts
from thrums.core.loom import DEFAULT_MODES, LoomProfile, LoomType
from thrums.core.model import BoolGrid, ControlMode, Draft, Quadrant, ShedType, resize
from thrums.core.validate import (
    Location,
    Severity,
    Violation,
    _cap,
    _phrase,
    _verb,
    hard_violations,
)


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
        extra = [p for p, t in enumerate(pick_treadle) if t is not None and t >= treadles]
        return draft.copy(), [
            Violation(
                "treadle_out_of_range",
                Severity.HARD,
                Location(Quadrant.TREADLING, rows=tuple(extra)),
                f"This draft needs {len(rows)} different treadle tie-ups, but the loom has "
                f"{treadles} treadles ({_phrase('pick', extra)} would need more). Use a loom "
                "with more treadles or a liftplan loom.",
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
    if draft.drawing is not None:
        return _change_loom_drawing(draft, new_loom), []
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


# ---------------------------------------------------------------- confirm-before-removal


@dataclass(frozen=True)
class ChangePlan:
    """What a loom change or resize would do, for the confirm step (SPEC 14.2).

    ``removals`` describe, exactly, content that will be removed if the user
    confirms. ``blockers`` are what cannot fit at all: the change cannot go ahead.
    """

    removals: tuple[str, ...] = ()
    blockers: tuple[Violation, ...] = ()

    @property
    def possible(self) -> bool:
        return not self.blockers


def _cols_beyond(grid: BoolGrid, limit: int) -> tuple[list[int], list[int]]:
    """(rows, cols) with marks in columns >= ``limit``."""
    extra = grid[:, limit:]
    rows = [int(i) for i in np.flatnonzero(extra.any(axis=1))]
    cols = [int(i) + limit for i in np.flatnonzero(extra.any(axis=0))]
    return rows, cols


def _treadle_kept(draft: Draft, loom: LoomProfile) -> bool:
    """Whether treadles carry over as they are (treadle loom to treadle loom, same shed)."""
    return (
        draft.control_mode is ControlMode.TREADLE
        and loom.control_mode is ControlMode.TREADLE
        and draft.loom.shed_type is loom.shed_type
    )


def _shaft_removals(draft: Draft, shafts: int) -> list[str]:
    out: list[str] = []
    ends, cols = _cols_beyond(draft.threading, shafts)
    if ends:
        they = "it" if len(ends) == 1 else "they"
        out.append(
            f"{_cap(_phrase('end', ends))} {_verb('is', 'are', len(ends))} threaded on "
            f"{_phrase('shaft', cols)}; {they} will be left unthreaded."
        )
    if draft.control_mode is ControlMode.LIFTPLAN:
        picks, cols = _cols_beyond(draft.liftplan, shafts)
        if picks:
            out.append(
                f"Liftplan marks on {_phrase('shaft', cols)} ({_phrase('pick', picks)}) "
                "will be removed."
            )
    else:
        treadles, cols = _cols_beyond(draft.tieup, shafts)
        if treadles:
            out.append(
                f"Tie-up marks on {_phrase('shaft', cols)} ({_phrase('treadle', treadles)}) "
                "will be removed."
            )
    return out


def _treadle_removals(draft: Draft, treadles: int) -> list[str]:
    out: list[str] = []
    picks, cols = _cols_beyond(draft.treadling, treadles)
    if picks:
        out.append(
            f"Treadling on {_phrase('treadle', cols)} ({_phrase('pick', picks)}) will be removed."
        )
    shafts, cols = _cols_beyond(draft.tieup.T, treadles)
    if shafts:
        out.append(f"The tie-up of {_phrase('treadle', cols)} will be removed.")
    return out


def _change_loom_drawing(draft: Draft, new_loom: LoomProfile) -> Draft:
    """Draw cloth mode: the drawing decides, so a loom change is never blocked. The grids
    are rebuilt for the new loom; if the drawing does not fit it, they carry over what
    the old grids can keep on the new loom (or start empty)."""
    drawing = draft.drawing
    assert drawing is not None
    grids_only = dataclasses.replace(draft.copy(), drawing=None)
    moved, problems = change_loom(trim_to_loom(grids_only, new_loom), new_loom)
    if problems:
        moved = Draft.new(new_loom, draft.num_ends, draft.num_picks)
        moved = dataclasses.replace(
            draft.copy(),
            loom=new_loom,
            threading=moved.threading,
            tieup=moved.tieup,
            treadling=moved.treadling,
            liftplan=moved.liftplan,
            drawing=None,
        )
    return rederive(dataclasses.replace(moved, drawing=drawing.copy()))


def trim_to_loom(draft: Draft, loom: LoomProfile) -> Draft:
    """A copy of ``draft`` (same shape and loom) without marks on shafts ``loom`` lacks,
    and, when treadles carry over, without marks on treadles it lacks."""
    out = draft.copy()
    s = loom.num_shafts
    out.threading[:, s:] = False
    out.liftplan[:, s:] = False
    out.tieup[:, s:] = False
    if _treadle_kept(draft, loom):
        t = loom.num_treadles or 0
        out.treadling[:, t:] = False
        out.tieup[t:, :] = False
    return out


def plan_loom_change(draft: Draft, new_loom: LoomProfile) -> ChangePlan:
    """What moving ``draft`` to ``new_loom`` removes, and what blocks it.

    Marks on shafts (and, between treadle looms with the same shed, treadles)
    that ``new_loom`` lacks are removals. Anything ``change_loom`` still
    refuses after those are removed is a blocker.
    """
    if draft.drawing is not None:
        return ChangePlan()  # the drawing is kept whole; the grids are rebuilt from it
    removals = _shaft_removals(draft, new_loom.num_shafts)
    if _treadle_kept(draft, new_loom):
        removals += _treadle_removals(draft, new_loom.num_treadles or 0)
    _, problems = change_loom(trim_to_loom(draft, new_loom), new_loom)
    return ChangePlan(tuple(removals), tuple(problems))


def change_loom_removing(draft: Draft, new_loom: LoomProfile) -> tuple[Draft, list[Violation]]:
    """Like ``change_loom``, but first removes what ``plan_loom_change`` lists.

    Only for use after the user has confirmed those removals.
    """
    return change_loom(trim_to_loom(draft, new_loom), new_loom)


def plan_resize(
    draft: Draft,
    *,
    num_ends: int | None = None,
    num_picks: int | None = None,
    num_shafts: int | None = None,
    num_treadles: int | None = None,
) -> ChangePlan:
    """What ``resize`` with these sizes would remove (it never blocks)."""
    out: list[str] = []
    if num_ends is not None and num_ends < draft.num_ends:
        ends = list(range(num_ends, draft.num_ends))
        threaded = [e for e in ends if draft.threading[e].any()]
        note = f", including the threading of {_phrase('end', threaded)}" if threaded else ""
        out.append(f"{_cap(_phrase('end', ends))} will be removed{note}.")
    if num_picks is not None and num_picks < draft.num_picks:
        picks = list(range(num_picks, draft.num_picks))
        grid = draft.treadling if draft.control_mode is ControlMode.TREADLE else draft.liftplan
        used = [p for p in picks if grid[p].any()]
        what = "treadling" if draft.control_mode is ControlMode.TREADLE else "liftplan"
        note = f", including the {what} of {_phrase('pick', used)}" if used else ""
        out.append(f"{_cap(_phrase('pick', picks))} will be removed{note}.")
    if num_shafts is not None and num_shafts < draft.num_shafts:
        kept = draft
        if num_ends is not None and num_ends < draft.num_ends:
            kept = resize(draft, num_ends=num_ends)
        if num_picks is not None and num_picks < kept.num_picks:
            kept = resize(kept, num_picks=num_picks)
        out += _shaft_removals(kept, num_shafts)
    if (
        num_treadles is not None
        and draft.control_mode is ControlMode.TREADLE
        and num_treadles < draft.num_treadles
    ):
        kept = draft
        if num_picks is not None and num_picks < draft.num_picks:
            kept = resize(draft, num_picks=num_picks)
        out += _treadle_removals(kept, num_treadles)
    return ChangePlan(tuple(out))
