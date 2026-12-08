"""Performance budgets for core operations (SPEC 14.1)."""

from __future__ import annotations

import time

import pytest

from tests import budgets
from tests.helpers import big_draft
from thrums.core.drawdown import compute_drawdown
from thrums.core.loom import LoomProfile, LoomType
from thrums.core.model import ControlMode, ShedType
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


@pytest.mark.perf
@pytest.mark.parametrize("mode", list(ControlMode))
def test_drawdown_budget(mode: ControlMode) -> None:
    draft = big_draft(mode)
    elapsed = _best_time(lambda: compute_drawdown(draft))
    assert elapsed < budgets.DRAWDOWN_64S_2000X2000, (
        f"compute_drawdown took {elapsed * 1000:.1f} ms "
        f"(budget {budgets.DRAWDOWN_64S_2000X2000 * 1000:.0f} ms)"
    )


@pytest.mark.perf
@pytest.mark.parametrize("mode", list(ControlMode))
def test_validate_budget(mode: ControlMode) -> None:
    draft = big_draft(mode)
    elapsed = _best_time(lambda: validate(draft))
    assert elapsed < budgets.VALIDATE_64S_2000X2000, (
        f"validate took {elapsed * 1000:.1f} ms "
        f"(budget {budgets.VALIDATE_64S_2000X2000 * 1000:.0f} ms)"
    )


@pytest.mark.perf
def test_validate_budget_mechanical_dobby() -> None:
    draft = big_draft(ControlMode.LIFTPLAN)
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
