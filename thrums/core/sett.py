"""Sett estimation (SPEC 7.2).

Priority: the yarn's own suggested setts (supplier data, with a source), then
WPI rules of thumb for plain weave and twill. Other structures get no WPI
estimate (DECISIONS 2026-12-09), and Thrums never estimates from grist alone.
Every estimate states its basis and reminds the weaver to sample.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from enum import Enum
from fractions import Fraction
from typing import TYPE_CHECKING

from thrums.core.units import CM_PER_INCH

if TYPE_CHECKING:
    from thrums.core.model import Draft
    from thrums.core.yarn import Yarn


class Structure(Enum):
    PLAIN = "PLAIN"
    TWILL = "TWILL"
    SATIN = "SATIN"
    LACE = "LACE"
    BASKET = "BASKET"
    OTHER = "OTHER"


STRUCTURE_LABELS = {
    Structure.PLAIN: "plain weave",
    Structure.TWILL: "twill",
    Structure.SATIN: "satin",
    Structure.LACE: "lace",
    Structure.BASKET: "basket weave",
    Structure.OTHER: "other",
}

# Ends per inch as a fraction of wraps per inch (SPEC 7.2).
WPI_FACTORS: dict[Structure, tuple[Fraction, str]] = {
    Structure.PLAIN: (Fraction(1, 2), "plain weave = WPI / 2"),
    Structure.TWILL: (Fraction(2, 3), "twill = WPI x 2/3"),
}

SAMPLE_NOTE = "A starting point only: weave a sample and adjust before warping the loom."


@dataclass(frozen=True)
class SettEstimate:
    epcm: float
    epi: float
    basis: str
    note: str = SAMPLE_NOTE
    range_epcm: tuple[float, float] | None = None  # open to dense, when the source gives it


def estimate_sett(yarn: Yarn, structure: Structure) -> SettEstimate | None:
    """The sett for ``yarn`` woven as ``structure``, or None if there is no sound basis."""
    if yarn.suggested_sett_epcm is not None:
        open_, balanced, dense = yarn.suggested_sett_epcm
        source = f" ({yarn.source})" if yarn.source else ""
        return SettEstimate(
            balanced,
            balanced * CM_PER_INCH,
            f"suggested sett for this yarn{source}",
            range_epcm=(open_, dense),
        )
    if yarn.wpi is not None and structure in WPI_FACTORS:
        factor, rule = WPI_FACTORS[structure]
        epi = yarn.wpi * float(factor)
        return SettEstimate(epi / CM_PER_INCH, epi, f"WPI rule of thumb ({rule})")
    return None


def why_no_estimate(yarn: Yarn | None, structure: Structure | None) -> str:
    """Plain-language reason ``estimate_sett`` returned None (or cannot be called)."""
    if yarn is None:
        return "Link the warp color to a yarn to see a sett estimate."
    if structure is None:
        return "Choose the structure (plain weave, twill, ...) to see a sett estimate."
    if yarn.wpi is None:
        return (
            f"{yarn.name} has no WPI or suggested sett. Measure its wraps per inch "
            "in the yarn editor to see an estimate."
        )
    return (
        f"Thrums estimates sett from WPI only for plain weave and twill; for "
        f"{STRUCTURE_LABELS[structure]} there is no sourced rule yet. Sample to find the sett."
    )


@dataclass(frozen=True)
class WarpYarn:
    """The yarn most of the warp ends use (via their palette colors)."""

    yarn: Yarn
    ends: int  # ends using it
    mixed: bool  # other yarns are in the warp too


def dominant_warp_yarn(draft: Draft) -> WarpYarn | None:
    """The warp yarn used by the most ends, or None if no warp color has a yarn."""
    uses: Counter[str] = Counter()
    for index, count in Counter(int(c) for c in draft.warp_colors).items():
        yarn_id = draft.palette[index].yarn_id
        if yarn_id is not None and yarn_id in draft.yarns:
            uses[yarn_id] += count
    if not uses:
        return None
    # Most ends first; ties broken by id so the answer is stable.
    yarn_id, ends = min(uses.items(), key=lambda kv: (-kv[1], kv[0]))
    return WarpYarn(draft.yarns[yarn_id], ends, len(uses) > 1)


def draft_estimate(draft: Draft) -> tuple[SettEstimate | None, WarpYarn | None]:
    """The sett estimate for the draft's dominant warp yarn and its structure."""
    warp = dominant_warp_yarn(draft)
    if warp is None or draft.structure is None:
        return None, warp
    return estimate_sett(warp.yarn, draft.structure), warp


def width_in_reed_cm(draft: Draft) -> float | None:
    return draft.num_ends / draft.sett_epcm if draft.sett_epcm else None
