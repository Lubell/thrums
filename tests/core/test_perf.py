"""Performance budgets for core operations (SPEC 14.1)."""

from __future__ import annotations

import time

import numpy as np
import pytest

from tests import budgets
from thrums.core.drawdown import compute_drawdown
from thrums.core.loom import LoomProfile, LoomType
from thrums.core.model import ControlMode, Draft, ShedType
from thrums.core.validate import validate


def _best_time(fn: object, repeats: int = 7) -> float:
    assert callable(fn)
    fn()  # warm up
    best = float("inf")
    for _ in range(repeats):
        start = time.perf_counter()
        fn()
        best = min(best, time.perf_counter() - start)
    return best


def _big_draft(mode: ControlMode) -> Draft:
    rng = np.random.default_rng(1)
    shafts, ends, picks = 64, 2000, 2000
    treadles = 64 if mode is ControlMode.TREADLE else None
    loom = LoomProfile(
        "perf", LoomType.CUSTOM, shafts, treadles, mode, ShedType.RISING, max_treadles_per_pick=64
    )
    draft = Draft.new(loom, ends, picks)
    draft.threading[np.arange(ends), rng.integers(0, shafts, ends)] = True
    if mode is ControlMode.TREADLE:
        draft.tieup[:] = rng.random((64, shafts)) < 0.5
        draft.treadling[np.arange(picks), rng.integers(0, 64, picks)] = True
    else:
        draft.liftplan[:] = rng.random((picks, shafts)) < 0.5
    return draft


@pytest.mark.perf
@pytest.mark.parametrize("mode", list(ControlMode))
def test_drawdown_budget(mode: ControlMode) -> None:
    draft = _big_draft(mode)
    elapsed = _best_time(lambda: compute_drawdown(draft))
    assert elapsed < budgets.DRAWDOWN_64S_2000X2000, (
        f"compute_drawdown took {elapsed * 1000:.1f} ms "
        f"(budget {budgets.DRAWDOWN_64S_2000X2000 * 1000:.0f} ms)"
    )


@pytest.mark.perf
@pytest.mark.parametrize("mode", list(ControlMode))
def test_validate_budget(mode: ControlMode) -> None:
    draft = _big_draft(mode)
    elapsed = _best_time(lambda: validate(draft))
    assert elapsed < budgets.VALIDATE_64S_2000X2000, (
        f"validate took {elapsed * 1000:.1f} ms "
        f"(budget {budgets.VALIDATE_64S_2000X2000 * 1000:.0f} ms)"
    )


@pytest.mark.perf
def test_validate_budget_mechanical_dobby() -> None:
    draft = _big_draft(ControlMode.LIFTPLAN)
    draft.loom = LoomProfile(
        "perf",
        LoomType.DOBBY_MECHANICAL,
        64,
        None,
        ControlMode.LIFTPLAN,
        ShedType.RISING,
        max_dobby_bars=40,
    )
    elapsed = _best_time(lambda: validate(draft))
    assert elapsed < budgets.VALIDATE_64S_2000X2000, f"validate took {elapsed * 1000:.1f} ms"
