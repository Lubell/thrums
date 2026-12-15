"""Drafting conventions: how a draft is laid out on the page (DECISIONS 2026-12-08).

A convention changes display only, never the stored draft. It is a bundle of
independent choices; ``AMERICAN`` and ``EUROPEAN`` are presets, and any other
combination is "Custom".

Fixed in every convention: the tie-up and treadling (or liftplan) sit to the
right of the drawdown, shaft 1 is the threading row next to the drawdown, and
treadle 1 is the tie-up column next to the drawdown.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

import numpy as np

from thrums.core.model import BoolGrid, ShedType


class ConventionName(Enum):
    AMERICAN = "american"
    EUROPEAN = "european"
    CUSTOM = "custom"


@dataclass(frozen=True)
class Convention:
    threading_above: bool = True
    """Threading (and tie-up) above the drawdown; False puts them below."""
    end1_right: bool = True
    """End 1 is the rightmost threading column; False puts it at the left."""
    picks_top_down: bool = True
    """Pick 1 is the top row of the treadling; False puts it at the bottom."""
    filled_means: ShedType = ShedType.RISING
    """What a filled tie-up or liftplan cell says the shaft does."""

    @property
    def name(self) -> ConventionName:
        for name, preset in PRESETS.items():
            if self == preset:
                return name
        return ConventionName.CUSTOM

    def layout(self, shafts: int, ends: int, picks: int) -> Layout:
        """Which shaft, end and pick each displayed row or column shows (0-based).

        Shaft 1 is always next to the drawdown: the bottom threading row when the
        threading is above, the top row when it is below. The desktop canvas, the text
        view and the web app (through thrums/bridge.py) all lay drafts out with this.
        """
        shaft_order = list(range(shafts))
        if self.threading_above:
            shaft_order.reverse()  # shaft 1 at the bottom, next to the drawdown
        end_order = list(range(ends))
        if self.end1_right:
            end_order.reverse()
        pick_order = list(range(picks))
        if not self.picks_top_down:
            pick_order.reverse()
        return Layout(shaft_order, end_order, pick_order)

    def displayed_selection(self, stored: BoolGrid, shed: ShedType) -> BoolGrid:
        """Tie-up or liftplan cells as shown in this notation.

        The draft stores the shafts each treadle (or pick) selects; the loom's
        shed type says whether selected shafts rise or sink. When the notation
        speaks of the other motion, the complement is shown.
        """
        return stored if shed is self.filled_means else np.logical_not(stored)


@dataclass(frozen=True)
class Layout:
    """Display order: entry i is the shaft, end or pick shown in row or column i.

    Treadle 1 and shaft 1 of the tie-up and liftplan columns are always next to the
    drawdown (the leftmost column), so treadles and liftplan shafts keep their order.
    """

    shaft_order: list[int]
    """Threading and tie-up rows, top to bottom."""
    end_order: list[int]
    """Threading and drawdown columns, left to right."""
    pick_order: list[int]
    """Drawdown and treadling (or liftplan) rows, top to bottom."""


AMERICAN = Convention(
    threading_above=True, end1_right=True, picks_top_down=True, filled_means=ShedType.RISING
)
EUROPEAN = Convention(
    threading_above=False, end1_right=True, picks_top_down=False, filled_means=ShedType.SINKING
)
PRESETS: dict[ConventionName, Convention] = {
    ConventionName.AMERICAN: AMERICAN,
    ConventionName.EUROPEAN: EUROPEAN,
}
DEFAULT = AMERICAN
