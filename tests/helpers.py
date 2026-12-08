"""Shared test helpers: reference fixtures and ASCII grids."""

from __future__ import annotations

import json
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

from thrums.core.loom import LoomProfile
from thrums.core.model import BoolGrid, ControlMode, Draft
from thrums.io.native import draft_from_dict, rows_from_sequence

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


def make_draft(
    loom: LoomProfile,
    threading: Sequence[Sequence[int]],
    *,
    tieup: Sequence[Sequence[int]] | None = None,
    treadling: Sequence[Sequence[int]] | None = None,
    liftplan: Sequence[Sequence[int]] | None = None,
) -> Draft:
    """Build a draft from 1-based index lists, like the file format."""
    picks = len(treadling if treadling is not None else (liftplan or []))
    draft = Draft.new(loom, len(threading), picks)
    draft.threading = rows_from_sequence(threading, loom.num_shafts)
    if loom.control_mode is ControlMode.TREADLE:
        rows = list(tieup or [])
        rows += [[]] * (draft.num_treadles - len(rows))
        draft.tieup = rows_from_sequence(rows, loom.num_shafts)
        draft.treadling = rows_from_sequence(treadling or [], draft.num_treadles)
    else:
        draft.liftplan = rows_from_sequence(liftplan or [], loom.num_shafts)
    draft.check_shapes()
    return draft
