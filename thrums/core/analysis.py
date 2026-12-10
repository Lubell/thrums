"""Float lengths and repeat detection (SPEC 12, stage 10).

Qt-free and vectorized. Both work on the woven part of the draft: threaded ends and
drafted picks (DECISIONS 2026-12-10). A blank end or pick is not drafted yet, so it
neither ends a float nor breaks a repeat.

Floats: in the drawdown, True means the warp is on top. A warp float is a run of
picks over which one end stays on the same side (on the face when up, on the back
when down); a weft float is a run of ends over which one pick stays on the same side
(on the face when the warp is down). Lengths count the threads crossed: a warp float
of 3 passes over 3 picks. With ``wrap``, the draft is treated as one repeat of a
larger cloth, so floats continue from the last thread to the first.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

from thrums.core.drawdown import compute_drawdown
from thrums.core.model import BoolGrid, ControlMode, Draft

IntGrid = NDArray[np.intp]


def drafted_picks(draft: Draft) -> NDArray[np.bool_]:
    """Per pick: does it select anything (a treadle, or a liftplan row)? Blank picks are
    not drafted yet, which is not a mistake."""
    grid = draft.treadling if draft.control_mode is ControlMode.TREADLE else draft.liftplan
    if grid.shape[1] == 0:
        return np.zeros(draft.num_picks, dtype=bool)
    return np.asarray(grid.any(axis=1), dtype=bool)


def threaded_ends(draft: Draft) -> NDArray[np.bool_]:
    """Per end: is it on a shaft? Unthreaded ends are not drafted yet."""
    if draft.threading.shape[1] == 0:
        return np.zeros(draft.num_ends, dtype=bool)
    return np.asarray(draft.threading.any(axis=1), dtype=bool)


def repeat_length(rows: BoolGrid) -> int:
    """Length of the shortest cycle that ``rows`` repeats (len(rows) if none).

    A trailing partial repeat counts as repeating: ABCAB has period 3.
    """
    n = rows.shape[0]
    if n == 0:
        return 0
    _, ids = np.unique(rows, axis=0, return_inverse=True)
    seq: list[int] = [int(i) for i in ids.ravel()]
    # KMP failure function: period = n - longest proper border.
    fail = [0] * n
    k = 0
    for i in range(1, n):
        while k and seq[i] != seq[k]:
            k = fail[k - 1]
        if seq[i] == seq[k]:
            k += 1
        fail[i] = k
    return int(n - fail[-1])


def run_lengths(grid: BoolGrid, wrap: bool = False) -> tuple[IntGrid, IntGrid]:
    """For each cell, the length of the run of equal values along its row that contains
    it, and the column where that run starts. With ``wrap`` runs continue from the end of
    the row to its start; a row with one value throughout has length ``n`` and starts
    at 0."""
    rows, n = grid.shape
    if rows == 0 or n == 0:
        empty = np.zeros(grid.shape, dtype=np.intp)
        return empty, empty.copy()
    work = np.concatenate([grid, grid, grid], axis=1) if wrap else grid
    width = work.shape[1]
    change = np.ones(work.shape, dtype=bool)
    change[:, 1:] = work[:, 1:] != work[:, :-1]
    flat = change.ravel()
    ids = np.cumsum(flat) - 1  # one id per run, unique across rows
    counts = np.bincount(ids)
    first = np.flatnonzero(flat)  # flat position where each run starts
    lengths = counts[ids].reshape(work.shape)
    starts = (first[ids] % width).reshape(work.shape)
    if wrap:
        lengths = np.minimum(lengths[:, n : 2 * n], n)
        starts = starts[:, n : 2 * n] % n
        constant = (grid == grid[:, :1]).all(axis=1)
        starts[constant] = 0
    return lengths.astype(np.intp), starts.astype(np.intp)


@dataclass(frozen=True)
class Float:
    """One float: ``length`` threads crossed by ``thread`` (an end for a warp float, a pick
    for a weft float), starting at pick or end ``start``. Indices are 0-based, in the
    whole draft."""

    length: int
    thread: int
    start: int
    face: bool  # True: on the face (top of the cloth as drawn); False: on the back


@dataclass(frozen=True)
class FloatAnalysis:
    """Float lengths through every cell (0 for blank ends and picks), and the longest."""

    warp: IntGrid  # (num_picks, num_ends): length of the warp float through each cell
    weft: IntGrid  # (num_picks, num_ends): length of the weft float through each cell
    longest_warp: Float | None
    longest_weft: Float | None
    wrap: bool

    def warp_ends_over(self, limit: int) -> list[int]:
        """Ends with a warp float longer than ``limit`` that do interlace somewhere."""
        return _over(self.warp, limit, axis=0)

    def weft_picks_over(self, limit: int) -> list[int]:
        return _over(self.weft, limit, axis=1)


def _over(lengths: IntGrid, limit: int, axis: int) -> list[int]:
    if lengths.size == 0:
        return []
    longest = lengths.max(axis=axis)
    woven = (lengths > 0).sum(axis=axis)
    # A thread with one float its whole length never interlaces: that is another rule.
    interlaces = longest < woven
    return [int(i) for i in np.flatnonzero((longest > limit) & interlaces)]


def _longest(
    lengths: IntGrid, starts: IntGrid, face: BoolGrid, threads: IntGrid, cross: IntGrid
) -> Float | None:
    """The longest run in ``lengths`` (rows are threads, columns are crossings), the first
    one on the face if any of the longest is."""
    if lengths.size == 0:
        return None
    # Among the longest, prefer a float on the face: it is the one a weaver sees.
    score = lengths.astype(np.int64) * 2 + face.astype(np.int64)
    r, c = np.unravel_index(int(np.argmax(score)), lengths.shape)
    return Float(
        length=int(lengths[r, c]),
        thread=int(threads[r]),
        start=int(cross[starts[r, c]]),
        face=bool(face[r, c]),
    )


def float_analysis(draft: Draft, wrap: bool = False) -> FloatAnalysis:
    ends = np.flatnonzero(threaded_ends(draft))
    picks = np.flatnonzero(drafted_picks(draft))
    full_warp = np.zeros((draft.num_picks, draft.num_ends), dtype=np.intp)
    full_weft = full_warp.copy()
    if ends.size == 0 or picks.size == 0:
        return FloatAnalysis(full_warp, full_weft, None, None, wrap)
    woven = compute_drawdown(draft)[np.ix_(picks, ends)]  # True: warp on top
    # Warp floats run down each end: transpose so runs go along rows.
    warp_len, warp_start = run_lengths(woven.T, wrap)
    weft_len, weft_start = run_lengths(woven, wrap)
    full_warp[np.ix_(picks, ends)] = warp_len.T
    full_weft[np.ix_(picks, ends)] = weft_len
    return FloatAnalysis(
        warp=full_warp,
        weft=full_weft,
        longest_warp=_longest(warp_len, warp_start, woven.T, ends, picks),
        longest_weft=_longest(weft_len, weft_start, ~woven, picks, ends),
        wrap=wrap,
    )


@dataclass(frozen=True)
class Repeat:
    """Shortest repeats of the woven part, in threads (equal to the count when the
    pattern does not repeat). ``ends``/``picks`` are the cloth's (drawdown) repeat."""

    ends: int
    picks: int
    threading_ends: int
    treadling_picks: int
    woven_ends: int
    woven_picks: int

    @property
    def repeats(self) -> bool:
        return 0 < self.ends < self.woven_ends or 0 < self.picks < self.woven_picks


def find_repeat(draft: Draft) -> Repeat:
    ends = np.flatnonzero(threaded_ends(draft))
    picks = np.flatnonzero(drafted_picks(draft))
    selection = draft.treadling if draft.control_mode is ControlMode.TREADLE else draft.liftplan
    if ends.size == 0 or picks.size == 0:
        cloth_ends = cloth_picks = 0
    else:
        woven = compute_drawdown(draft)[np.ix_(picks, ends)]
        cloth_ends = repeat_length(woven.T)
        cloth_picks = repeat_length(woven)
    return Repeat(
        ends=cloth_ends,
        picks=cloth_picks,
        threading_ends=repeat_length(draft.threading[ends]),
        treadling_picks=repeat_length(selection[picks]),
        woven_ends=int(ends.size),
        woven_picks=int(picks.size),
    )
