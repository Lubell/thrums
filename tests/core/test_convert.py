"""to_liftplan (stage 1 part of convert.py)."""

from __future__ import annotations

import numpy as np

from tests.helpers import load_fixture
from thrums.core.convert import to_liftplan
from thrums.core.loom import LoomType
from thrums.core.model import ControlMode


def test_to_liftplan_of_twill_equals_liftplan_fixture_grids() -> None:
    lift = to_liftplan(load_fixture("twill_2_2").draft)
    expected = load_fixture("twill_2_2_liftplan").draft
    assert lift.control_mode is ControlMode.LIFTPLAN
    assert lift.loom.num_treadles is None
    np.testing.assert_array_equal(lift.liftplan, expected.liftplan)
    assert lift.tieup.shape == (0, 4)
    assert lift.treadling.shape == (4, 0)


def test_to_liftplan_keeps_sinking_shed_and_selection() -> None:
    src = load_fixture("twill_2_2_sinking").draft
    lift = to_liftplan(src)
    assert lift.loom.shed_type is src.loom.shed_type
    # The liftplan records selected shafts; the shed type still inverts them.
    np.testing.assert_array_equal(lift.liftplan, load_fixture("twill_2_2").draft.tieup)


def test_to_liftplan_on_liftplan_is_copy() -> None:
    src = load_fixture("twill_2_2_liftplan").draft
    out = to_liftplan(src)
    assert out == src
    assert out is not src


def test_to_liftplan_does_not_mutate() -> None:
    src = load_fixture("twill_2_2").draft
    before = src.copy()
    to_liftplan(src)
    assert src == before


def test_to_liftplan_makes_typed_treadle_loom_custom() -> None:
    src = load_fixture("twill_2_2").draft
    assert src.loom.loom_type is LoomType.FLOOR_JACK
    lift = to_liftplan(src)
    assert lift.loom.loom_type is LoomType.CUSTOM
    assert lift.loom.num_shafts == src.loom.num_shafts
    assert lift.loom.name == src.loom.name
