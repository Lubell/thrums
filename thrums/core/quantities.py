"""Warp and weft quantities (stage 15): lengths, weights and how much to buy.

From the draft (its ends, picks, colors, linked yarns, sett and picks per cm)
and its ``QuantityPlan`` (finished length, pieces, allowances). Formulas:

- On-loom length per piece = (finished length + fringe or hems) / (1 - warp
  take-up and shrinkage), since that percentage is of the on-loom length.
- Warp length = on-loom length x pieces + loom waste.
- Each pick uses the width in reed x (1 + weft take-up).
- Picks woven = picks per cm x on-loom length x pieces, shared among the weft
  colors as in the draft's weft sequence.
- Weight = length / meters per kg of the yarn's count.

The draft is the whole warp: its ends are all the warp ends.
"""

from __future__ import annotations

import math
from collections import Counter
from dataclasses import dataclass

from thrums.core.model import Draft, PaletteEntry, PutUp, PutUpUnit, QuantityPlan
from thrums.core.sett import width_in_reed_cm
from thrums.core.units import CM_PER_INCH, KG_PER_POUND, M_PER_YARD
from thrums.core.yarn import Yarn

GRAMS_PER_OUNCE = KG_PER_POUND * 1000 / 16


@dataclass(frozen=True)
class YarnLine:
    """One yarn (or one color with no yarn linked) and how much of it is needed."""

    key: str  # the yarn id, or "color N" for a color with no yarn
    label: str
    yarn: Yarn | None
    warp_ends: int
    warp_m: float
    weft_picks: float  # picks woven in this yarn, over all pieces
    weft_m: float
    put_up: PutUp | None

    @property
    def total_m(self) -> float:
        return self.warp_m + self.weft_m

    @property
    def grams(self) -> float | None:
        per_kg = self.yarn.meters_per_kg() if self.yarn else None
        return self.total_m / per_kg * 1000 if per_kg else None

    @property
    def to_buy(self) -> int | None:
        """Cones or skeins to buy, rounded up; None without a put-up (or a weight for one in g)."""
        if self.put_up is None or self.total_m == 0:
            return None
        if self.put_up.unit is PutUpUnit.METERS:
            need = self.total_m
        else:
            grams = self.grams
            if grams is None:
                return None
            need = grams
        return math.ceil(round(need / self.put_up.amount, 9))


@dataclass(frozen=True)
class Comparison:
    """Actual figures from one finished piece, as percentages."""

    takeup_pct: float | None  # on the loom to off the loom, of the on-loom length
    shrinkage_pct: float | None  # off the loom to finished, of the off-loom length
    combined_pct: float | None  # on the loom to finished, of the on-loom length


@dataclass(frozen=True)
class Quantities:
    missing: tuple[str, ...]  # what to enter before there are figures, in words
    on_loom_per_piece_cm: float | None
    warp_length_cm: float | None
    width_in_reed_cm: float | None
    weft_per_pick_cm: float | None
    picks_woven: float | None
    lines: tuple[YarnLine, ...]
    comparison: Comparison


def _pct(before: float | None, after: float | None) -> float | None:
    if before is None or after is None or before <= 0:
        return None
    return (before - after) / before * 100


def compare(plan: QuantityPlan) -> Comparison:
    on, off, fin = plan.measured_on_loom_cm, plan.measured_off_loom_cm, plan.measured_finished_cm
    return Comparison(_pct(on, off), _pct(off, fin), _pct(on, fin))


def color_label(entry: PaletteEntry, index: int) -> str:
    c = entry.color
    name = c.name or f"#{c.r:02X}{c.g:02X}{c.b:02X}"
    return f"Color {index + 1} ({name})"


def compute_quantities(draft: Draft) -> Quantities:
    plan = draft.plan
    missing: list[str] = []
    on_loom = warp_cm = None
    if plan.finished_length_cm is None:
        missing.append("Enter the finished length of a piece.")
    else:
        woven = plan.finished_length_cm + plan.extra_per_piece_cm
        on_loom = woven / (1 - plan.warp_allowance_pct / 100)
        warp_cm = on_loom * plan.pieces + plan.loom_waste_cm
    width = width_in_reed_cm(draft)
    per_pick = picks_woven = None
    if draft.num_picks > 0:
        if width is None:
            missing.append("Set the sett in the Cloth section to work out the weft.")
        if draft.ppcm is None:
            missing.append("Set the picks per cm in the Cloth section to work out the weft.")
        if width is not None:
            per_pick = width * (1 + plan.weft_takeup_pct / 100)
        if on_loom is not None and draft.ppcm is not None:
            picks_woven = draft.ppcm * on_loom * plan.pieces

    keys: dict[int, str] = {}
    for i, entry in enumerate(draft.palette):
        yarn_id = entry.yarn_id if entry.yarn_id in draft.yarns else None
        keys[i] = yarn_id if yarn_id is not None else f"color {i + 1}"
    warp_counts = Counter(keys[int(c)] for c in draft.warp_colors)
    weft_counts = Counter(keys[int(c)] for c in draft.weft_colors)
    order: list[str] = []
    for c in [*draft.warp_colors, *draft.weft_colors]:
        key = keys[int(c)]
        if key not in order:
            order.append(key)

    lines = []
    for key in order:
        yarn = draft.yarns.get(key)
        if yarn is not None:
            label = yarn.name
        else:
            index = int(key.split()[1]) - 1
            label = color_label(draft.palette[index], index)
        ends = warp_counts.get(key, 0)
        warp_m = ends * warp_cm / 100 if warp_cm is not None else 0.0
        share = weft_counts.get(key, 0) / draft.num_picks if draft.num_picks else 0.0
        picks = picks_woven * share if picks_woven is not None else 0.0
        weft_m = picks * per_pick / 100 if per_pick is not None else 0.0
        lines.append(
            YarnLine(
                key=key,
                label=label,
                yarn=yarn,
                warp_ends=ends,
                warp_m=warp_m,
                weft_picks=picks,
                weft_m=weft_m,
                put_up=plan.put_ups.get(key) if yarn is not None else None,
            )
        )
    return Quantities(
        missing=tuple(missing),
        on_loom_per_piece_cm=on_loom,
        warp_length_cm=warp_cm,
        width_in_reed_cm=width,
        weft_per_pick_cm=per_pick,
        picks_woven=picks_woven,
        lines=tuple(lines),
        comparison=compare(plan),
    )


# ---------------------------------------------------------------- words


def meters_text(m: float, imperial: bool, decimals: int = 1) -> str:
    yd = m / M_PER_YARD
    d = decimals
    return f"{yd:.{d}f} yd ({m:.{d}f} m)" if imperial else f"{m:.{d}f} m ({yd:.{d}f} yd)"


def cm_text(cm: float, imperial: bool) -> str:
    inches = cm / CM_PER_INCH
    return f"{inches:.1f} in ({cm:.1f} cm)" if imperial else f"{cm:.1f} cm ({inches:.1f} in)"


def grams_text(g: float, imperial: bool) -> str:
    oz = g / GRAMS_PER_OUNCE
    return f"{oz:.1f} oz ({g:.0f} g)" if imperial else f"{g:.0f} g ({oz:.1f} oz)"


def put_up_text(put_up: PutUp, imperial: bool) -> str:
    if put_up.unit is PutUpUnit.GRAMS:
        return grams_text(put_up.amount, imperial)
    return meters_text(put_up.amount, imperial)


def line_text(line: YarnLine, imperial: bool) -> list[str]:
    """A yarn's figures: what it is used for, length, weight and how many to buy."""
    parts = []
    if line.warp_ends:
        parts.append(f"warp {line.warp_ends} ends, {meters_text(line.warp_m, imperial)}")
    if line.weft_m:
        parts.append(f"weft {meters_text(line.weft_m, imperial)}")
    out = [f"{line.label}: " + "; ".join(parts) if parts else f"{line.label}: not used"]
    if line.warp_m and line.weft_m:
        out.append(f"  In all: {meters_text(line.total_m, imperial)}")
    grams = line.grams
    if grams is not None:
        out.append(f"  Weight: {grams_text(grams, imperial)}")
    elif line.total_m:
        out.append(
            "  No weight: link a yarn with a count to this color."
            if line.yarn is None
            else "  No weight: the yarn has no count."
        )
    if line.put_up is not None:
        buy = line.to_buy
        if buy is not None:
            each = put_up_text(line.put_up, imperial)
            out.append(f"  To buy: {buy} of {each} each")
        elif line.total_m:
            out.append("  To buy: the put-up is a weight, but the yarn has no count.")
    return out


def quantities_text(draft: Draft, imperial: bool = False) -> str:
    """The quantities as plain text (CLI)."""
    plan = draft.plan
    q = compute_quantities(draft)
    out = [draft.meta.title or "Untitled draft", ""]
    out.append("PLAN")
    if plan.finished_length_cm is None:
        out.append("Finished length: not set")
    else:
        out.append(f"Finished length: {cm_text(plan.finished_length_cm, imperial)} per piece")
    out.append(f"Pieces: {plan.pieces}")
    out.append(f"Fringe or hems: {cm_text(plan.extra_per_piece_cm, imperial)} per piece")
    out.append(f"Loom waste: {cm_text(plan.loom_waste_cm, imperial)}")
    out.append(f"Warp take-up and shrinkage: {plan.warp_allowance_pct:g}%")
    out.append(f"Weft take-up: {plan.weft_takeup_pct:g}%")
    out += ["", "WARP AND WEFT"]
    out += q.missing
    if q.on_loom_per_piece_cm is not None:
        out.append(
            f"Woven length on the loom: {cm_text(q.on_loom_per_piece_cm, imperial)} per piece"
        )
    if q.warp_length_cm is not None:
        out.append(f"Warp length: {meters_text(q.warp_length_cm / 100, imperial, 2)}")
    out.append(f"Warp ends: {draft.num_ends}")
    if q.width_in_reed_cm is not None:
        out.append(f"Width in reed: {cm_text(q.width_in_reed_cm, imperial)}")
    if q.picks_woven is not None:
        out.append(f"Picks woven: {q.picks_woven:.0f}")
    if q.lines and (q.warp_length_cm is not None):
        out += ["", "YARNS"]
        for line in q.lines:
            out += line_text(line, imperial)
    cmp = q.comparison
    if any(v is not None for v in (cmp.takeup_pct, cmp.shrinkage_pct, cmp.combined_pct)):
        out += ["", "MEASURED"]
        if cmp.takeup_pct is not None:
            out.append(f"Take-up: {cmp.takeup_pct:.1f}%")
        if cmp.shrinkage_pct is not None:
            out.append(f"Shrinkage: {cmp.shrinkage_pct:.1f}%")
        if cmp.combined_pct is not None:
            out.append(
                f"Take-up and shrinkage: {cmp.combined_pct:.1f}% "
                f"(planned {plan.warp_allowance_pct:g}%)"
            )
    return "\n".join(out) + "\n"
