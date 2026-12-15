"""Transforms on ranges of ends or picks, and on the whole draft (SPEC 12, stage 10).

Pure functions: each returns a new draft and leaves its argument alone. Ranges are
0-based and half-open (``Span(4, 12)`` is ends 5-12 in the UI). Ends carry their
threading and warp color; picks carry their treadling (or liftplan row) and weft
color. The tie-up, palette, yarns and cloth settings are kept.

Transforms that remove or overwrite content have a ``plan_*`` function that lists
exactly what would go, for the confirm-before-removal step (SPEC 14.2, 14.4).
Design: DECISIONS 2026-12-10 (stage 10 design answers).
"""

from __future__ import annotations

import dataclasses
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from enum import Enum

import numpy as np

from thrums.core.convert import ChangePlan
from thrums.core.drawcloth import misfit, rederive, stop_drawing
from thrums.core.drawdown import woven_drawdown
from thrums.core.model import ControlMode, Draft, IndexArray, ShedType, resize
from thrums.core.validate import _cap, _phrase


class TransformError(ValueError):
    """The transform cannot be done; the message is for the user."""


class Axis(Enum):
    ENDS = "ENDS"
    PICKS = "PICKS"

    @property
    def word(self) -> str:
        return "end" if self is Axis.ENDS else "pick"


@dataclass(frozen=True)
class Span:
    """Threads ``start`` to ``stop - 1`` (0-based)."""

    start: int
    stop: int

    def __len__(self) -> int:
        return self.stop - self.start

    def indices(self) -> list[int]:
        return list(range(self.start, self.stop))

    def describe(self, axis: Axis) -> str:
        """ "ends 5-12" (1-based)."""
        return _phrase(axis.word, self.indices())


def count(draft: Draft, axis: Axis) -> int:
    return draft.num_ends if axis is Axis.ENDS else draft.num_picks


def _check(draft: Draft, axis: Axis, span: Span) -> None:
    n = count(draft, axis)
    if not 0 <= span.start < span.stop <= n:
        raise TransformError(
            f"Choose {axis.word}s between 1 and {n}, with the first no later than the last."
        )


def _rows(draft: Draft, axis: Axis) -> np.ndarray:
    """The grid whose rows are the threads of ``axis``."""
    if axis is Axis.ENDS:
        return draft.threading
    return draft.treadling if draft.control_mode is ControlMode.TREADLE else draft.liftplan


def _colors(draft: Draft, axis: Axis) -> IndexArray:
    return draft.warp_colors if axis is Axis.ENDS else draft.weft_colors


def has_content(draft: Draft, axis: Axis) -> np.ndarray:
    """Per thread: threaded (ends) or drafted (picks)."""
    rows = _rows(draft, axis)
    if rows.shape[1] == 0:
        return np.zeros(rows.shape[0], dtype=bool)
    return np.asarray(rows.any(axis=1), dtype=bool)


def rearrange(draft: Draft, axis: Axis, order: Sequence[int]) -> Draft:
    """A draft whose threads on ``axis`` are ``draft``'s threads ``order`` (-1: a blank
    thread, colored like the thread before it, or after it at the start)."""
    rows, colors = _rows(draft, axis), _colors(draft, axis)
    idx = np.asarray(order, dtype=np.intp)
    blank = idx < 0
    new_rows = np.zeros((idx.size, rows.shape[1]), dtype=bool)
    new_rows[~blank] = rows[idx[~blank]]
    new_colors = np.zeros(idx.size, dtype=np.intp)
    new_colors[~blank] = colors[idx[~blank]]
    if blank.any():
        real = np.flatnonzero(~blank)
        for i in np.flatnonzero(blank):
            before = real[real < i]
            after = real[real > i]
            if before.size:
                new_colors[i] = new_colors[before[-1]]
            elif after.size:
                new_colors[i] = new_colors[after[0]]
            elif colors.size:
                new_colors[i] = colors[-1]
    drawing = None
    if draft.drawing is not None:
        # Draw cloth mode: the drawing's columns (ends) or rows (picks) move too; blank
        # threads are blank in the drawing.
        lines = draft.drawing.T if axis is Axis.ENDS else draft.drawing
        moved = np.zeros((idx.size, lines.shape[1]), dtype=bool)
        moved[~blank] = lines[idx[~blank]]
        drawing = moved.T.copy() if axis is Axis.ENDS else moved
    if axis is Axis.ENDS:
        return rederive(
            dataclasses.replace(
                draft,
                drawing=drawing,
                meta=dataclasses.replace(draft.meta),
                num_ends=int(idx.size),
                threading=new_rows,
                warp_colors=new_colors,
                palette=list(draft.palette),
                yarns=dict(draft.yarns),
                tieup=draft.tieup.copy(),
                treadling=draft.treadling.copy(),
                liftplan=draft.liftplan.copy(),
                weft_colors=draft.weft_colors.copy(),
            )
        )
    treadle = draft.control_mode is ControlMode.TREADLE
    return rederive(
        dataclasses.replace(
            draft,
            drawing=drawing,
            meta=dataclasses.replace(draft.meta),
            num_picks=int(idx.size),
            treadling=new_rows if treadle else np.zeros((idx.size, 0), dtype=bool),
            liftplan=draft.liftplan.copy() if treadle else new_rows,
            weft_colors=new_colors,
            palette=list(draft.palette),
            yarns=dict(draft.yarns),
            threading=draft.threading.copy(),
            tieup=draft.tieup.copy(),
            warp_colors=draft.warp_colors.copy(),
        )
    )


# ---------------------------------------------------------------- range transforms


def insert(draft: Draft, axis: Axis, at: int, how_many: int) -> Draft:
    """``how_many`` blank threads before thread ``at`` (``at`` = count appends)."""
    n = count(draft, axis)
    if not 0 <= at <= n:
        raise TransformError(f"Insert before {axis.word} 1 to {n}, or after the last.")
    if how_many < 1:
        raise TransformError(f"Insert at least one {axis.word}.")
    return rearrange(draft, axis, [*range(at), *([-1] * how_many), *range(at, n)])


def delete(draft: Draft, axis: Axis, span: Span) -> Draft:
    _check(draft, axis, span)
    n = count(draft, axis)
    return rearrange(draft, axis, [*range(span.start), *range(span.stop, n)])


def repeat(draft: Draft, axis: Axis, span: Span, times: int) -> Draft:
    """Insert ``times`` copies of the range right after it."""
    _check(draft, axis, span)
    if times < 1:
        raise TransformError("Repeat at least once.")
    n = count(draft, axis)
    return rearrange(
        draft, axis, [*range(span.stop), *(span.indices() * times), *range(span.stop, n)]
    )


def _fill_order(draft: Draft, axis: Axis, span: Span) -> list[int]:
    n = count(draft, axis)
    seg = span.indices()
    rest = n - span.stop
    tiled = (seg * (rest // len(seg) + 1))[:rest]
    return [*range(span.stop), *tiled]


def fill(draft: Draft, axis: Axis, span: Span) -> Draft:
    """Copy the range over the threads after it, to the edge (size unchanged)."""
    _check(draft, axis, span)
    if span.stop == count(draft, axis):
        raise TransformError(f"Nothing to fill: {span.describe(axis)} reach the last {axis.word}.")
    return rearrange(draft, axis, _fill_order(draft, axis, span))


def _keys(draft: Draft, axis: Axis, stop: int) -> np.ndarray:
    """One row per thread before ``stop``: its grid row and its color, so two threads
    match only if both are the same."""
    rows = _rows(draft, axis)[:stop].astype(np.intp)
    colors = _colors(draft, axis)[:stop].reshape(-1, 1)
    return np.concatenate([rows, colors], axis=1)


def _period(keys: np.ndarray) -> int:
    """Length of the shortest cycle the rows of ``keys`` repeat (all of them if none).
    A trailing partial repeat counts: ABCAB has period 3."""
    n = keys.shape[0]
    if n == 0:
        return 0
    _, ids = np.unique(keys, axis=0, return_inverse=True)
    seq = [int(i) for i in ids.ravel()]
    fail = [0] * n
    k = 0
    for i in range(1, n):
        while k and seq[i] != seq[k]:
            k = fail[k - 1]
        if seq[i] == seq[k]:
            k += 1
        fail[i] = k
    return int(n - fail[-1])


def continue_pattern(draft: Draft, axis: Axis, old_count: int) -> Draft:
    """Threads from ``old_count`` on continue the pattern of the threads before them:
    the shortest repeat of the first ``old_count`` threads (threading or treadling and
    color), or all of them if they do not repeat. Used when Resize Draft adds threads
    (DECISIONS 2026-12-14, persona fixes)."""
    n = count(draft, axis)
    if old_count <= 0 or n <= old_count:
        return draft
    p = _period(_keys(draft, axis, old_count))
    return rearrange(draft, axis, [*range(old_count), *(i % p for i in range(old_count, n))])


def fill_suggestion(draft: Draft, axis: Axis) -> Span | None:
    """The range Fill to Edge starts with: the shortest repeat of the threads before the
    first blank one (unthreaded end, undrafted pick). None if the first thread is blank."""
    content = has_content(draft, axis)
    blank = np.flatnonzero(~content)
    leading = int(blank[0]) if blank.size else count(draft, axis)
    if leading == 0:
        return None
    return Span(0, _period(_keys(draft, axis, leading)))


def fill_changes_nothing(draft: Draft, axis: Axis, span: Span) -> bool:
    """The threads after ``span`` already repeat it to the edge."""
    _check(draft, axis, span)
    n = count(draft, axis)
    if span.stop == n:
        return True
    order = np.asarray(_fill_order(draft, axis, span))
    keys = _keys(draft, axis, n)
    return bool((keys[span.stop :] == keys[order[span.stop :]]).all())


def point(draft: Draft, axis: Axis, span: Span) -> Draft:
    """Add the range reversed after it, without repeating the turning threads:
    1 2 3 4 becomes 1 2 3 4 3 2."""
    _check(draft, axis, span)
    if len(span) < 3:
        raise TransformError(f"A point needs at least 3 {axis.word}s to turn on.")
    n = count(draft, axis)
    seg = span.indices()
    return rearrange(draft, axis, [*range(span.stop), *seg[-2:0:-1], *range(span.stop, n)])


def reverse(draft: Draft, axis: Axis, span: Span) -> Draft:
    """Flip the range in place: 1 2 3 4 becomes 4 3 2 1."""
    _check(draft, axis, span)
    n = count(draft, axis)
    return rearrange(
        draft, axis, [*range(span.start), *reversed(span.indices()), *range(span.stop, n)]
    )


# ---------------------------------------------------------------- whole-draft transforms


def _on_the_grids(draft: Draft, change: Callable[[Draft], Draft]) -> Draft:
    """Apply a whole-draft transform to the grids. In draw cloth mode the drawing then
    becomes what the changed grids weave, which needs the drawing to fit the loom."""
    if draft.drawing is None:
        return change(draft)
    need = misfit(draft)
    if need is not None:
        raise TransformError(
            "The drawing needs more shafts or treadles than the loom has, so its threading, "
            "tie-up and treadling are out of date. Simplify the drawing or change the loom "
            "first."
        )
    changed = change(stop_drawing(draft))
    return rederive(dataclasses.replace(changed, drawing=woven_drawdown(changed)))


def invert_tieup(draft: Draft) -> Draft:
    return _on_the_grids(draft, _invert_tieup)


def _invert_tieup(draft: Draft) -> Draft:
    """Swap tied and untied in the tie-up: the cloth's face and back trade places. In
    liftplan mode the drafted liftplan rows are inverted (blank picks stay blank)."""
    new = draft.copy()
    if draft.control_mode is ControlMode.TREADLE:
        new.tieup = ~draft.tieup
    else:
        drafted = has_content(draft, Axis.PICKS)
        lift = draft.liftplan.copy()
        lift[drafted] = ~lift[drafted]
        new.liftplan = lift
    return new


def flip_shed(draft: Draft) -> Draft:
    return _on_the_grids(draft, _flip_shed)


def _flip_shed(draft: Draft) -> Draft:
    """Switch the loom between a rising and a sinking shed, keeping the tie-up and
    treadling (or liftplan) as they are, so the cloth's face and back trade places.
    For a draft read with the wrong shed (a WIF file that doesn't say)."""
    new = draft.copy()
    other = ShedType.SINKING if draft.loom.shed_type is ShedType.RISING else ShedType.RISING
    new.loom = dataclasses.replace(draft.loom, shed_type=other)
    return new


def treadle_as_drawn_in(draft: Draft) -> Draft:
    return _on_the_grids(draft, _treadle_as_drawn_in)


def _treadle_as_drawn_in(draft: Draft) -> Draft:
    """Treadle in the threading order ("tromp as writ"): pick i presses the treadles
    numbered like the shafts of end i, with the current tie-up. The draft gets one pick
    per end; weft colors are kept (new picks take the last pick's color)."""
    if draft.control_mode is not ControlMode.TREADLE:
        raise TransformError(
            "Treadle as Drawn In needs a tie-up and treadling; this draft uses a liftplan."
        )
    used = np.flatnonzero(draft.threading.any(axis=0))
    needed = int(used.max()) + 1 if used.size else 0
    if needed > draft.num_treadles:
        raise TransformError(
            f"The threading uses shaft {needed}, so it needs {needed} treadles; this loom "
            f"has {draft.num_treadles}."
        )
    new = resize(draft, num_picks=draft.num_ends)
    treadling = np.zeros((draft.num_ends, draft.num_treadles), dtype=bool)
    treadling[:, :needed] = draft.threading[:, :needed]
    new.treadling = treadling
    return new


# ---------------------------------------------------------------- confirm-before-removal


def plan_delete(draft: Draft, axis: Axis, span: Span) -> ChangePlan:
    _check(draft, axis, span)
    used = [i for i in span.indices() if has_content(draft, axis)[i]]
    what = "threading" if axis is Axis.ENDS else _pick_grid_name(draft)
    note = f", including the {what} of {_phrase(axis.word, used)}" if used else ""
    return ChangePlan((f"{_cap(span.describe(axis))} will be removed{note}.",))


def plan_fill(draft: Draft, axis: Axis, span: Span) -> ChangePlan:
    """Lists the threads after the range whose content or color fill would change."""
    _check(draft, axis, span)
    if span.stop == count(draft, axis):
        return ChangePlan()
    order = np.asarray(_fill_order(draft, axis, span))
    rows, colors = _rows(draft, axis), _colors(draft, axis)
    target = np.arange(span.stop, count(draft, axis))
    source = order[span.stop :]
    differs = (rows[target] != rows[source]).any(axis=1) | (colors[target] != colors[source])
    had = has_content(draft, axis)[target] | (colors[target] != colors[source])
    changed = [int(i) for i in target[differs & had]]
    if not changed:
        return ChangePlan()
    return ChangePlan(
        (
            f"{_cap(_phrase(axis.word, changed))} will be replaced by repeats of "
            f"{span.describe(axis)}.",
        )
    )


def plan_treadle_as_drawn_in(draft: Draft) -> ChangePlan:
    out: list[str] = []
    drafted = [int(p) for p in np.flatnonzero(has_content(draft, Axis.PICKS))]
    kept = [p for p in drafted if p < draft.num_ends]
    if kept:
        out.append(f"The treadling of {_phrase('pick', kept)} will be replaced.")
    if draft.num_picks > draft.num_ends:
        gone = list(range(draft.num_ends, draft.num_picks))
        used = [p for p in drafted if p >= draft.num_ends]
        note = f", including the treadling of {_phrase('pick', used)}" if used else ""
        out.append(f"{_cap(_phrase('pick', gone))} will be removed{note}.")
    return ChangePlan(tuple(out))


def _pick_grid_name(draft: Draft) -> str:
    return "treadling" if draft.control_mode is ControlMode.TREADLE else "liftplan"
