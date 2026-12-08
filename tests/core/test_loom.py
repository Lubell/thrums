"""LoomProfile basics (stage 1 scope; presets and validation are stage 2)."""

from __future__ import annotations

import pytest

from thrums.core.loom import DEFAULT_MODES, LoomProfile, LoomType
from thrums.core.model import ControlMode, ShedType


@pytest.mark.parametrize(
    ("loom_type", "mode"),
    [
        (LoomType.FLOOR_JACK, ControlMode.TREADLE),
        (LoomType.FLOOR_COUNTERBALANCE, ControlMode.TREADLE),
        (LoomType.FLOOR_COUNTERMARCH, ControlMode.TREADLE),
        (LoomType.TABLE, ControlMode.LIFTPLAN),
        (LoomType.DOBBY_MECHANICAL, ControlMode.LIFTPLAN),
        (LoomType.DOBBY_COMPUTER, ControlMode.LIFTPLAN),
    ],
)
def test_default_mapping(loom_type: LoomType, mode: ControlMode) -> None:
    assert DEFAULT_MODES[loom_type] == (mode, ShedType.RISING)
    treadles = 4 if mode is ControlMode.TREADLE else None
    loom = LoomProfile.of_type(loom_type, 4, treadles)
    assert loom.control_mode is mode
    assert loom.shed_type is ShedType.RISING


def test_custom_needs_explicit_modes() -> None:
    with pytest.raises(ValueError, match="CUSTOM"):
        LoomProfile.of_type(LoomType.CUSTOM, 4, 4)


@pytest.mark.parametrize("shafts", [1, 65])
def test_shaft_range(shafts: int) -> None:
    with pytest.raises(ValueError, match="2 to 64 shafts"):
        LoomProfile.of_type(LoomType.TABLE, shafts)


@pytest.mark.parametrize("shafts", [2, 64])
def test_shaft_range_limits_accepted(shafts: int) -> None:
    assert LoomProfile.of_type(LoomType.TABLE, shafts).num_shafts == shafts


def test_treadle_loom_needs_treadles() -> None:
    with pytest.raises(ValueError, match="at least 1 treadle"):
        LoomProfile.of_type(LoomType.FLOOR_JACK, 4)


def test_liftplan_loom_has_no_treadles() -> None:
    with pytest.raises(ValueError, match="no treadles"):
        LoomProfile.of_type(LoomType.TABLE, 4, 6)


@pytest.mark.parametrize("loom_type", [t for t in LoomType if t is not LoomType.CUSTOM])
def test_typed_loom_enforces_control_mode(loom_type: LoomType) -> None:
    default_mode, _ = DEFAULT_MODES[loom_type]
    other = ControlMode.LIFTPLAN if default_mode is ControlMode.TREADLE else ControlMode.TREADLE
    treadles = 4 if other is ControlMode.TREADLE else None
    with pytest.raises(ValueError, match="set the loom type to CUSTOM"):
        LoomProfile("x", loom_type, 4, treadles, other, ShedType.RISING)


@pytest.mark.parametrize("mode", list(ControlMode))
@pytest.mark.parametrize("shed", list(ShedType))
def test_custom_loom_allows_any_modes(mode: ControlMode, shed: ShedType) -> None:
    treadles = 4 if mode is ControlMode.TREADLE else None
    loom = LoomProfile("x", LoomType.CUSTOM, 4, treadles, mode, shed)
    assert loom.control_mode is mode
    assert loom.shed_type is shed


def test_shed_type_is_not_enforced() -> None:
    loom = LoomProfile(
        "cb", LoomType.FLOOR_COUNTERBALANCE, 4, 6, ControlMode.TREADLE, ShedType.SINKING
    )
    assert loom.shed_type is ShedType.SINKING
