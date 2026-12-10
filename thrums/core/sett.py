"""Sett estimation (SPEC 7.2).

Priority: the yarn's own suggested setts (supplier data, with a source), then
the yarn's measured WPI, then its count (grist) by Ashenhurst's rule (stage 16).

Ashenhurst, "A Treatise on Textile Calculations and the Structure of Fabrics"
(1884): the square root of the yards per pound is the number of threads that,
laid side by side, cover one inch, less ten percent for compression (cotton,
linen, worsted and spun silk). Ends per inch for a weave = that diameter x the
ends in its repeat / (ends + intersections). Plain weave (2 ends, 2
intersections) gives 1/2, a 2/2 twill (4 ends, 2) gives 2/3: the same factors
as the WPI rules of thumb. Other structures use the ends and intersections of
the draft's own repeat. Every estimate states its basis and reminds the weaver
to sample.
"""

from __future__ import annotations

import math
from collections import Counter
from dataclasses import dataclass
from enum import Enum
from fractions import Fraction
from typing import TYPE_CHECKING

import numpy as np

from thrums.core.units import CM_PER_INCH, KG_PER_POUND, M_PER_YARD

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
CLOSEST_NOTE = (
    "This is the closest sett for the yarn, with the threads side by side: a firm cloth. "
    "Set more openly for a softer cloth, and weave a sample before warping the loom."
)

ASHENHURST = "Ashenhurst, A Treatise on Textile Calculations (1884)"
ASHENHURST_COMPRESSION = 0.10  # "subject to a compression of ten per cent"
COVERED_FIBERS = "cotton, linen and worsted"


@dataclass(frozen=True)
class Weave:
    """Ends in a repeat and intersections per pick across them (Ashenhurst's rule)."""

    ends: int
    intersections: float

    @property
    def factor(self) -> float:
        return self.ends / (self.ends + self.intersections)

    def text(self) -> str:
        return (
            f"{self.ends} ends and {self.intersections:g} intersections per repeat, "
            f"{self.ends}/({self.ends} + {self.intersections:g})"
        )


@dataclass(frozen=True)
class SettEstimate:
    epcm: float
    epi: float
    basis: str
    note: str = SAMPLE_NOTE
    range_epcm: tuple[float, float] | None = None  # open to dense, when the source gives it
    closest: bool = False  # the densest sensible sett (Ashenhurst), not a typical one


def yards_per_pound(yarn: Yarn) -> float | None:
    per_kg = yarn.meters_per_kg()
    return per_kg * KG_PER_POUND / M_PER_YARD if per_kg else None


def ashenhurst_covers(yarn: Yarn) -> bool:
    """Ashenhurst's diameter rule is for cotton, linen and worsted (and spun silk, which
    Thrums cannot tell from reeled silk, so silk is left out)."""
    from thrums.core.yarn import CountSystem, Fiber

    if yarn.fiber in (Fiber.COTTON, Fiber.LINEN):
        return True
    return (
        yarn.fiber is Fiber.WOOL
        and yarn.count is not None
        and (yarn.count.system is CountSystem.WORSTED)
    )


def threads_per_inch(yarn: Yarn) -> float | None:
    """Ashenhurst's diameter: threads side by side per inch, from the count; None when the
    rule does not cover the yarn or it has no count."""
    ypl = yards_per_pound(yarn)
    if ypl is None or not ashenhurst_covers(yarn):
        return None
    return math.sqrt(ypl) * (1 - ASHENHURST_COMPRESSION)


def draft_weave(draft: Draft) -> Weave | None:
    """Ends and mean intersections per pick in the cloth's repeat (woven part only).

    An intersection is a change from over to under, counted around the repeat.
    Without a repeat the whole woven width counts as one. None with no cloth.
    """
    from thrums.core.analysis import drafted_picks, find_repeat, threaded_ends
    from thrums.core.drawdown import compute_drawdown

    ends = np.flatnonzero(threaded_ends(draft))
    picks = np.flatnonzero(drafted_picks(draft))
    if ends.size == 0 or picks.size == 0:
        return None
    rep = find_repeat(draft)
    cloth = compute_drawdown(draft)[np.ix_(picks, ends)][: rep.picks, : rep.ends]
    changes = (cloth != np.roll(cloth, 1, axis=1)).sum(axis=1)
    return Weave(int(cloth.shape[1]), float(changes.mean()))


FIXED_WEAVES = {Structure.PLAIN: Weave(2, 2), Structure.TWILL: Weave(4, 2)}


def _weave_for(structure: Structure, draft: Draft | None) -> Weave | None:
    if structure in FIXED_WEAVES:
        return FIXED_WEAVES[structure]
    return draft_weave(draft) if draft is not None else None


def estimate_sett(
    yarn: Yarn, structure: Structure, draft: Draft | None = None
) -> SettEstimate | None:
    """The sett for ``yarn`` woven as ``structure``, or None if there is no sound basis.

    Structures other than plain weave and twill need ``draft``, whose repeat gives the
    ends and intersections.
    """
    if yarn.suggested_sett_epcm is not None:
        open_, balanced, dense = yarn.suggested_sett_epcm
        source = f" ({yarn.source})" if yarn.source else ""
        return SettEstimate(
            balanced,
            balanced * CM_PER_INCH,
            f"suggested sett for this yarn{source}",
            range_epcm=(open_, dense),
        )
    weave = _weave_for(structure, draft)
    if weave is None:
        return None
    if yarn.wpi is not None:
        if structure in WPI_FACTORS:
            factor, rule = WPI_FACTORS[structure]
            epi = yarn.wpi * float(factor)
            return SettEstimate(epi / CM_PER_INCH, epi, f"WPI rule of thumb ({rule})")
        epi = yarn.wpi * weave.factor
        return SettEstimate(
            epi / CM_PER_INCH,
            epi,
            f"WPI x ends / (ends + intersections), {ASHENHURST}: the draft has {weave.text()}",
        )
    tpi = threads_per_inch(yarn)
    if tpi is None:
        return None
    ypl = yards_per_pound(yarn)
    assert ypl is not None
    epi = tpi * weave.factor
    shown = STRUCTURE_LABELS[structure] if structure in FIXED_WEAVES else "the draft"
    return SettEstimate(
        epi / CM_PER_INCH,
        epi,
        f"{ASHENHURST}: the square root of {ypl:.0f} yards per pound, less 10%, is "
        f"{tpi:.1f} threads per inch side by side; {shown} has {weave.text()}",
        note=CLOSEST_NOTE,
        closest=True,
    )


def why_no_estimate(
    yarn: Yarn | None, structure: Structure | None, draft: Draft | None = None
) -> str:
    """Plain-language reason ``estimate_sett`` returned None (or cannot be called)."""
    if yarn is None:
        return "Link the warp color to a yarn to see a sett estimate."
    if structure is None:
        return "Choose the structure (plain weave, twill, ...) to see a sett estimate."
    if _weave_for(structure, draft) is None:
        if draft is None:
            return (
                f"Without a draft, Thrums estimates sett only for plain weave and twill; for "
                f"{STRUCTURE_LABELS[structure]} it needs the draft's repeat. Sample to find "
                "the sett."
            )
        return "Thread and treadle the draft to see a sett estimate from its repeat."
    if yarn.count is None:
        return (
            f"{yarn.name} has no WPI, count or suggested sett. Measure its wraps per inch "
            "or give its count in the yarn editor to see an estimate."
        )
    return (
        f"{yarn.name} has no WPI or suggested sett, and Ashenhurst's rule from the count "
        f"covers {COVERED_FIBERS} yarns only. Measure its wraps per inch in the yarn "
        "editor to see an estimate."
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
    return estimate_sett(warp.yarn, draft.structure, draft), warp


def width_in_reed_cm(draft: Draft) -> float | None:
    return draft.num_ends / draft.sett_epcm if draft.sett_epcm else None
