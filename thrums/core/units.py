"""Metric and imperial conversion helpers (SPEC section 4).

Thrums stores metric internally. These use the exact international definitions:
1 inch = 2.54 cm, 1 yard = 0.9144 m, 1 pound = 0.45359237 kg.
"""

from __future__ import annotations

from enum import Enum

CM_PER_INCH = 2.54
M_PER_YARD = 0.9144
KG_PER_POUND = 0.45359237


class UnitSystem(Enum):
    METRIC = "METRIC"
    IMPERIAL = "IMPERIAL"


DEFAULT_UNIT_SYSTEM = UnitSystem.METRIC


# Lengths
def cm_to_inches(cm: float) -> float:
    return cm / CM_PER_INCH


def inches_to_cm(inches: float) -> float:
    return inches * CM_PER_INCH


def m_to_yards(m: float) -> float:
    return m / M_PER_YARD


def yards_to_m(yards: float) -> float:
    return yards * M_PER_YARD


# Densities (sett, picks): per cm <-> per inch
def per_cm_to_per_inch(per_cm: float) -> float:
    """Ends per cm to ends per inch (also picks)."""
    return per_cm * CM_PER_INCH


def per_inch_to_per_cm(per_inch: float) -> float:
    """Ends per inch to ends per cm (also picks)."""
    return per_inch / CM_PER_INCH


# Grist (length per weight)
def m_per_kg_to_yd_per_lb(m_per_kg: float) -> float:
    return m_per_kg * KG_PER_POUND / M_PER_YARD


def yd_per_lb_to_m_per_kg(yd_per_lb: float) -> float:
    return yd_per_lb * M_PER_YARD / KG_PER_POUND


# Weights
def kg_to_pounds(kg: float) -> float:
    return kg / KG_PER_POUND


def pounds_to_kg(pounds: float) -> float:
    return pounds * KG_PER_POUND
