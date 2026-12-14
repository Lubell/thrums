"""Performance budgets (SPEC 14.1), in seconds. Adjust thresholds here only.

Every budget is checked against the best of ``RUNS`` timed runs after one untimed
warm-up run (DECISIONS 2026-12-14): the best run is the one least disturbed by other
work on the machine, so a busy computer does not fail the budget. ``scripts/check.sh``
runs the budgets as their own step, after the other tests. Set ``THRUMS_PERF_RUNS`` to
take more runs on a very busy machine.
"""

from __future__ import annotations

import os
import time
from collections.abc import Callable

DRAWDOWN_64S_2000X2000 = 0.050
VALIDATE_64S_2000X2000 = 0.100
CANVAS_REPAINT_SINGLE_CELL = 0.016
OPEN_2000X2000_TO_FIRST_PAINT = 1.0

RUNS = max(1, int(os.environ.get("THRUMS_PERF_RUNS", "7")))


def best_time[T](
    fn: Callable[[], T], *, runs: int = RUNS, after: Callable[[T], object] | None = None
) -> float:
    """The shortest of ``runs`` timed calls of ``fn``, after one untimed warm-up call.

    ``after`` gets each call's result and is not timed (for cleaning up between runs).
    """
    result = fn()
    if after is not None:
        after(result)
    best = float("inf")
    for _ in range(runs):
        start = time.perf_counter()
        result = fn()
        best = min(best, time.perf_counter() - start)
        if after is not None:
            after(result)
    return best
