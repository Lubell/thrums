"""Opening and saving large drafts (SPEC 14.1: open 2000 x 2000 to first paint in < 1 s).

Painting arrives in stage 5; until then the whole budget applies to loading alone,
and stage 5 adds its own end-to-end check.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from tests import budgets
from tests.helpers import big_draft
from thrums.core.model import ControlMode
from thrums.io.native import load, save


@pytest.mark.perf
@pytest.mark.parametrize("mode", list(ControlMode))
def test_load_2000x2000_within_open_budget(mode: ControlMode, tmp_path: Path) -> None:
    draft = big_draft(mode)
    path = tmp_path / "big.thrums"
    save(draft, path)
    assert load(path) == draft
    best = budgets.best_time(lambda: load(path))
    assert best < budgets.OPEN_2000X2000_TO_FIRST_PAINT, (
        f"loading took {best * 1000:.0f} ms "
        f"(budget for open to first paint {budgets.OPEN_2000X2000_TO_FIRST_PAINT * 1000:.0f} ms)"
    )
