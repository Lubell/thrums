"""Unit conversions against the exact international definitions."""

from __future__ import annotations

import pytest
from hypothesis import given
from hypothesis import strategies as st

from thrums.core import units


def test_inch() -> None:
    assert units.inches_to_cm(1) == 2.54
    assert units.cm_to_inches(25.4) == pytest.approx(10)


def test_yard() -> None:
    assert units.yards_to_m(1) == 0.9144
    assert units.m_to_yards(0.9144 * 3) == pytest.approx(3)


def test_sett() -> None:
    # 20 epi is 7.874... ends per cm; 8 epcm is 20.32 epi.
    assert units.per_inch_to_per_cm(20) == pytest.approx(7.874015748)
    assert units.per_cm_to_per_inch(8) == pytest.approx(20.32)


def test_grist() -> None:
    # 8/2 cotton: 3360 yd/lb (SPEC 7.1) is 6773.4 m/kg.
    assert units.yd_per_lb_to_m_per_kg(3360) == pytest.approx(3360 * 0.9144 / 0.45359237)
    assert units.yd_per_lb_to_m_per_kg(3360) == pytest.approx(6773.45, abs=0.01)
    # Nm 20/2 = 10 000 m/kg is 10000 * 0.45359237 / 0.9144 = 4960.546... yd/lb.
    assert units.m_per_kg_to_yd_per_lb(10_000) == pytest.approx(4960.546, abs=0.001)


def test_weight() -> None:
    assert units.pounds_to_kg(1) == 0.45359237
    assert units.kg_to_pounds(0.45359237) == pytest.approx(1)


def test_default_is_metric() -> None:
    assert units.DEFAULT_UNIT_SYSTEM is units.UnitSystem.METRIC


finite = st.floats(min_value=1e-6, max_value=1e9, allow_nan=False)


@given(finite)
def test_round_trips(x: float) -> None:
    assert units.cm_to_inches(units.inches_to_cm(x)) == pytest.approx(x)
    assert units.m_to_yards(units.yards_to_m(x)) == pytest.approx(x)
    assert units.per_cm_to_per_inch(units.per_inch_to_per_cm(x)) == pytest.approx(x)
    assert units.m_per_kg_to_yd_per_lb(units.yd_per_lb_to_m_per_kg(x)) == pytest.approx(x)
    assert units.kg_to_pounds(units.pounds_to_kg(x)) == pytest.approx(x)
