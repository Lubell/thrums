"""Flip Shed (DECISIONS 2026-12-14): rising to sinking or back, keeping the tie-up and
treadling or liftplan, so the cloth turns over."""

from __future__ import annotations

import numpy as np
import pytest

from tests.helpers import DRAWDOWN_FIXTURES, load_fixture
from thrums.core.drawcloth import start_drawing
from thrums.core.drawdown import compute_drawdown
from thrums.core.model import ShedType
from thrums.core.transforms import flip_shed


@pytest.mark.parametrize("name", DRAWDOWN_FIXTURES)
def test_flipping_turns_the_cloth_over_and_keeps_the_grids(name: str) -> None:
    draft = load_fixture(name).draft
    flipped = flip_shed(draft)
    assert flipped.loom.shed_type is not draft.loom.shed_type
    for grid in ("threading", "tieup", "treadling", "liftplan"):
        assert np.array_equal(getattr(flipped, grid), getattr(draft, grid))
    # Every threaded end changes sides on every pick; unthreaded ends stay under.
    threaded = draft.threading.any(axis=1)
    before, after = compute_drawdown(draft), compute_drawdown(flipped)
    assert np.array_equal(after[:, threaded], ~before[:, threaded])
    assert not after[:, ~threaded].any()
    assert flip_shed(flipped) == draft  # twice is the start again
    assert draft.loom.shed_type is load_fixture(name).draft.loom.shed_type  # input kept


def test_in_draw_cloth_mode_the_drawing_turns_over_too() -> None:
    drawn = start_drawing(load_fixture("twill_2_2").draft)
    flipped = flip_shed(drawn)
    assert flipped.loom.shed_type is ShedType.SINKING
    assert flipped.drawing is not None
    assert drawn.drawing is not None
    assert np.array_equal(flipped.drawing, ~drawn.drawing)
