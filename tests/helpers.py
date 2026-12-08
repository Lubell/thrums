"""Shared test helpers: reference fixtures and ASCII grids."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

from thrums.core.model import BoolGrid, Draft
from thrums.io.native import draft_from_dict

FIXTURES_DIR = Path(__file__).parent / "fixtures"
DRAWDOWN_FIXTURES = sorted(p.stem for p in FIXTURES_DIR.glob("*.json"))


@dataclass(frozen=True)
class DrawdownFixture:
    name: str
    description: str
    data: dict[str, Any]  # the draft as stored on disk
    expected: BoolGrid

    @property
    def draft(self) -> Draft:
        return draft_from_dict(self.data)


def parse_ascii(lines: list[str]) -> BoolGrid:
    """``X`` is True (warp on top), ``.`` is False."""
    if not lines:
        return np.zeros((0, 0), dtype=np.bool_)
    return np.array([[ch == "X" for ch in line] for line in lines], dtype=np.bool_)


def load_fixture(name: str) -> DrawdownFixture:
    raw = json.loads((FIXTURES_DIR / f"{name}.json").read_text(encoding="utf-8"))
    return DrawdownFixture(
        name=name,
        description=raw["description"],
        data=raw["draft"],
        expected=parse_ascii(raw["expected_drawdown"]),
    )
