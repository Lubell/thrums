"""Draft constraint rules (SPEC 6.3).

``validate(draft, loom)`` checks a draft against a loom (by default its own).
HARD violations make an edit impossible on that loom; SOFT ones are warnings.
Each rule reports at most one violation per kind, listing every affected
index in its ``Location`` and a short, 1-based summary in its message.

``sett_far_from_estimate`` compares the draft's sett with the estimate for its
dominant warp yarn and structure (``core/sett.py``).
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from enum import Enum
from typing import Any

import numpy as np
from numpy.typing import NDArray

from thrums.core.analysis import drafted_picks, float_analysis, threaded_ends
from thrums.core.analysis import repeat_length as repeat_length  # moved; still exported
from thrums.core.drawcloth import Need, misfit
from thrums.core.drawdown import compute_drawdown, lifted_shafts, selected_shafts
from thrums.core.loom import LoomProfile, LoomType
from thrums.core.model import BoolGrid, ControlMode, Draft, Quadrant
from thrums.core.sett import STRUCTURE_LABELS, draft_estimate
from thrums.core.units import CM_PER_INCH


class Severity(Enum):
    HARD = "HARD"
    SOFT = "SOFT"


@dataclass(frozen=True)
class Location:
    """Where a violation is. ``rows`` and ``cols`` are 0-based indices into the
    quadrant's grid: threading (ends, shafts), tie-up (treadles, shafts),
    treadling (picks, treadles), liftplan (picks, shafts), drawdown (picks, ends).
    ``quadrant`` is None for whole-draft issues."""

    quadrant: Quadrant | None = None
    rows: tuple[int, ...] = ()
    cols: tuple[int, ...] = ()


@dataclass(frozen=True)
class Violation:
    rule: str
    severity: Severity
    location: Location
    message: str


@dataclass(frozen=True)
class ValidationConfig:
    # unbalanced_shed: flag picks whose raised-shaft count is further than this
    # fraction of the shaft count from half the shafts (4 shafts: 0 or 4 raised).
    unbalanced_shed_tolerance: float = 0.25
    # sett_far_from_estimate: warn when the sett differs from the estimate by more
    # than this fraction of the estimate (DECISIONS 2026-12-09).
    sett_margin: float = 0.20
    # long_float: the user's longest-float limit in threads, or None for no check
    # (DECISIONS 2026-12-10: off until set; Thrums suggests no limit). ``float_wrap``
    # treats the draft as one repeat of a larger cloth.
    float_limit: int | None = None
    float_wrap: bool = False


DEFAULT_CONFIG = ValidationConfig()

# SOFT rules that are informational only (the UI may group or hide them).
INFORMATIONAL_RULES = frozenset(
    {"unused_shaft", "unused_treadle", "loom_type_custom", "not_drafted"}
)

MAX_LISTED = 8

Indices = Iterable[int] | NDArray[np.integer[Any]]


# ---------------------------------------------------------------- formatting


def format_indices(indices: Indices) -> str:
    """0-based indices as a 1-based list with ranges: [0, 1, 2, 5] -> "1-3, 6"."""
    values = sorted(set(int(i) for i in indices))
    groups: list[str] = []
    start = prev = None
    for v in [*values, None]:
        if v is not None and prev is not None and v == prev + 1:
            prev = v
            continue
        if start is not None and prev is not None:
            groups.append(str(start + 1) if start == prev else f"{start + 1}-{prev + 1}")
        start = prev = v
    if len(groups) > MAX_LISTED:
        rest = len(groups) - MAX_LISTED
        return ", ".join(groups[:MAX_LISTED]) + f", and {rest} more"
    return ", ".join(groups)


def _noun(word: str, count: int) -> str:
    return word if count == 1 else word + "s"


def _verb(singular: str, plural: str, count: int) -> str:
    return singular if count == 1 else plural


def _phrase(word: str, indices: Indices) -> str:
    """ "end 3" or "ends 3-5, 9"."""
    values = [int(i) for i in indices]
    return f"{_noun(word, len(set(values)))} {format_indices(values)}"


def _cap(text: str) -> str:
    return text[:1].upper() + text[1:]


def _tuple(values: NDArray[np.integer[Any]]) -> tuple[int, ...]:
    return tuple(int(v) for v in values)


# ---------------------------------------------------------------- HARD rules


def _out_of_range(
    grid: BoolGrid,
    limit: int,
    quadrant: Quadrant,
    row_word: str,
    col_word: str,
    rule: str,
    *,
    transposed: bool = False,
) -> list[Violation]:
    """Marks in columns >= limit (e.g. shafts the loom does not have).

    ``transposed``: ``grid`` is the quadrant's grid transposed; the location is
    reported in the quadrant's own (row, col) order.
    """
    if grid.shape[1] <= limit:
        return []
    extra = grid[:, limit:]
    rows = np.flatnonzero(extra.any(axis=1))
    if rows.size == 0:
        return []
    cols = np.flatnonzero(extra.any(axis=0)) + limit
    quadrant_name = quadrant.value.replace("TIEUP", "TIE-UP").lower().capitalize()
    message = (
        f"{quadrant_name} uses {_phrase(col_word, cols)} ({_phrase(row_word, rows)}), "
        f"but the loom has {limit} {_noun(col_word, limit)}."
    )
    r, c = (_tuple(cols), _tuple(rows)) if transposed else (_tuple(rows), _tuple(cols))
    return [Violation(rule, Severity.HARD, Location(quadrant, r, c), message)]


def hard_violations(draft: Draft, loom: LoomProfile | None = None) -> list[Violation]:
    """Only the HARD rules: what makes ``draft`` impossible on ``loom``."""
    loom = loom or draft.loom
    out: list[Violation] = []
    shafts = loom.num_shafts
    out += _out_of_range(
        draft.threading, shafts, Quadrant.THREADING, "end", "shaft", "shaft_out_of_range"
    )
    if draft.control_mode is ControlMode.LIFTPLAN:
        out += _out_of_range(
            draft.liftplan, shafts, Quadrant.LIFTPLAN, "pick", "shaft", "shaft_out_of_range"
        )
    else:
        out += _out_of_range(
            draft.tieup, shafts, Quadrant.TIEUP, "treadle", "shaft", "shaft_out_of_range"
        )
        if loom.control_mode is ControlMode.TREADLE:
            treadles = loom.num_treadles or 0
            out += _out_of_range(
                draft.treadling,
                treadles,
                Quadrant.TREADLING,
                "pick",
                "treadle",
                "treadle_out_of_range",
            )
            out += _out_of_range(
                draft.tieup.T,
                treadles,
                Quadrant.TIEUP,
                "shaft",
                "treadle",
                "treadle_out_of_range",
                transposed=True,
            )
            pressed = draft.treadling.sum(axis=1)
            limit = loom.max_treadles_per_pick
            picks = np.flatnonzero(pressed > limit)
            if picks.size:
                out.append(
                    Violation(
                        "treadles_per_pick",
                        Severity.HARD,
                        Location(Quadrant.TREADLING, rows=_tuple(picks)),
                        f"{_cap(_phrase('pick', picks))} {_verb('presses', 'press', picks.size)}"
                        f" more than {limit} {_noun('treadle', limit)} at once; this loom allows "
                        f"{limit}.",
                    )
                )
    return out


# ---------------------------------------------------------------- SOFT rules


def _side_quadrant(draft: Draft) -> Quadrant:
    return Quadrant.TREADLING if draft.control_mode is ControlMode.TREADLE else Quadrant.LIFTPLAN


def soft_violations(
    draft: Draft, loom: LoomProfile | None = None, config: ValidationConfig = DEFAULT_CONFIG
) -> list[Violation]:
    loom = loom or draft.loom
    out: list[Violation] = []
    side = _side_quadrant(draft)
    lifted = lifted_shafts(draft)
    shafts = draft.num_shafts

    if loom.loom_type is LoomType.FLOOR_COUNTERBALANCE and shafts:
        raised = lifted.sum(axis=1)
        off = np.abs(raised - shafts / 2)
        partial = (raised > 0) & (raised < shafts)
        picks = np.flatnonzero(partial & (off > config.unbalanced_shed_tolerance * shafts))
        if picks.size:
            out.append(
                Violation(
                    "unbalanced_shed",
                    Severity.SOFT,
                    Location(side, rows=_tuple(picks)),
                    f"{_cap(_phrase('pick', picks))} {_verb('raises', 'raise', picks.size)} "
                    f"an uneven share of the {shafts} shafts; a counterbalance loom gives a poor "
                    "shed far from half up, half down.",
                )
            )

    if loom.loom_type is LoomType.DOBBY_MECHANICAL and loom.max_dobby_bars is not None:
        bars = repeat_length(selected_shafts(draft))
        if bars > loom.max_dobby_bars:
            how = (
                f"repeats every {bars} picks"
                if bars < draft.num_picks
                else f"does not repeat within its {bars} picks"
            )
            out.append(
                Violation(
                    "dobby_bars_exceeded",
                    Severity.SOFT,
                    Location(side),
                    f"The lift sequence {how}, so the chain needs {bars} bars; this loom has "
                    f"{loom.max_dobby_bars}.",
                )
            )

    if draft.sett_epcm and loom.weaving_width_cm is not None:
        width = draft.num_ends / draft.sett_epcm
        if width > loom.weaving_width_cm:
            out.append(
                Violation(
                    "width_exceeded",
                    Severity.SOFT,
                    Location(),
                    f"The warp is {width:.1f} cm wide in the reed ({draft.num_ends} ends at "
                    f"{draft.sett_epcm:g} ends per cm), but the loom weaves up to "
                    f"{loom.weaving_width_cm:g} cm.",
                )
            )

    out += _sett_far_from_estimate(draft, config)

    if loom.heddles_per_shaft is not None:
        counts = draft.threading.sum(axis=0)
        n = min(len(counts), len(loom.heddles_per_shaft))
        available = np.array(loom.heddles_per_shaft[:n])
        over = np.flatnonzero(counts[:n] > available)
        if over.size:
            detail = "; ".join(
                f"shaft {s + 1}: {counts[s]} ends, {available[s]} heddles"
                for s in over[:MAX_LISTED]
            )
            out.append(
                Violation(
                    "heddles_exceeded",
                    Severity.SOFT,
                    Location(Quadrant.THREADING, cols=_tuple(over)),
                    f"{_cap(_phrase('shaft', over))} {'needs' if over.size == 1 else 'need'} more "
                    f"heddles than {'it has' if over.size == 1 else 'they have'} ({detail}).",
                )
            )

    drafted = drafted_picks(draft) if draft.num_picks else np.zeros(0, dtype=bool)
    threaded = threaded_ends(draft) if draft.num_ends else np.zeros(0, dtype=bool)
    # Interlacing is judged on drafted picks only, and needs two of them: with one pick,
    # every end is trivially up (or down) on "every" pick.
    if draft.num_ends and int(drafted.sum()) >= 2:
        dd = compute_drawdown(draft)[drafted]
        ends = np.flatnonzero((dd.all(axis=0) | ~dd.any(axis=0)) & threaded)
        if ends.size:
            out.append(
                Violation(
                    "end_never_interlaces",
                    Severity.SOFT,
                    Location(Quadrant.DRAWDOWN, cols=_tuple(ends)),
                    f"{_cap(_phrase('end', ends))} never "
                    f"{_verb('interlaces', 'interlace', ends.size)}: the weft passes on the same "
                    f"side of {'it' if ends.size == 1 else 'them'} on every pick.",
                )
            )

    if shafts:
        raised = lifted.sum(axis=1)
        for picks, what in (
            (np.flatnonzero((raised == 0) & drafted), "no shafts"),
            (np.flatnonzero((raised == shafts) & drafted), "every shaft"),
        ):
            if picks.size:
                out.append(
                    Violation(
                        "pick_no_interlace",
                        Severity.SOFT,
                        Location(side, rows=_tuple(picks)),
                        f"{_cap(_phrase('pick', picks))} {_verb('raises', 'raise', picks.size)} "
                        f"{what}, so the weft does not interlace.",
                    )
                )

    if config.float_limit is not None:
        out += _long_floats(draft, config.float_limit, config.float_wrap)

    need = misfit(draft)
    if need is not None:
        out.append(_drawing_needs_more(draft, need))

    blank_ends = np.flatnonzero(~threaded)
    blank_picks = np.flatnonzero(~drafted)
    if blank_ends.size or blank_picks.size:
        parts = [
            _phrase(w, idx) for w, idx in (("end", blank_ends), ("pick", blank_picks)) if idx.size
        ]
        out.append(
            Violation(
                "not_drafted",
                Severity.SOFT,
                Location(),
                f"Not drafted yet: {' and '.join(parts)}.",
            )
        )

    if draft.num_ends:
        unused = np.flatnonzero(~draft.threading.any(axis=0))
        if unused.size:
            out.append(
                Violation(
                    "unused_shaft",
                    Severity.SOFT,
                    Location(Quadrant.THREADING, cols=_tuple(unused)),
                    f"{_cap(_phrase('shaft', unused))} {'has' if unused.size == 1 else 'have'} no "
                    "ends threaded.",
                )
            )

    if draft.control_mode is ControlMode.TREADLE and draft.num_picks:
        unused = np.flatnonzero(~draft.treadling.any(axis=0))
        if unused.size:
            out.append(
                Violation(
                    "unused_treadle",
                    Severity.SOFT,
                    Location(Quadrant.TREADLING, cols=_tuple(unused)),
                    f"{_cap(_phrase('treadle', unused))} {'is' if unused.size == 1 else 'are'} "
                    "never used.",
                )
            )

    if loom.loom_type is LoomType.CUSTOM:
        out.append(
            Violation(
                "loom_type_custom",
                Severity.SOFT,
                Location(),
                "The loom type is not set (Custom). Choosing your loom's type lets Thrums check "
                "the draft against it.",
            )
        )
    return out


def _drawing_needs_more(draft: Draft, need: Need) -> Violation:
    """ "This drawing needs 6 shafts; the loom has 4." (DECISIONS 2026-12-10)"""
    loom = draft.loom
    treadles = loom.num_treadles or 0
    short_shafts = need.shafts > loom.num_shafts
    short_treadles = draft.control_mode is ControlMode.TREADLE and need.treadles > treadles
    if short_shafts and short_treadles:
        what = (
            f"{need.shafts} shafts and {need.treadles} treadles; the loom has "
            f"{loom.num_shafts} shafts and {treadles} treadles"
        )
    elif short_shafts:
        what = f"{need.shafts} shafts; the loom has {loom.num_shafts}"
    else:
        what = f"{need.treadles} treadles; the loom has {treadles}"
    grids = (
        "threading, tie-up and treadling"
        if draft.control_mode is ControlMode.TREADLE
        else "threading and liftplan"
    )
    return Violation(
        "drawing_needs_more",
        Severity.SOFT,
        Location(),
        f"This drawing needs {what}. The {grids} show the last drawing that fit.",
    )


def _long_floats(draft: Draft, limit: int, wrap: bool) -> list[Violation]:
    fa = float_analysis(draft, wrap)
    out: list[Violation] = []
    ends = fa.warp_ends_over(limit)
    if ends:
        longest = int(fa.warp[:, ends].max())
        out.append(
            Violation(
                "long_float",
                Severity.SOFT,
                Location(Quadrant.DRAWDOWN, cols=tuple(ends)),
                f"Warp floats on {_phrase('end', ends)} are longer than your limit of "
                f"{limit} (up to {longest} picks).",
            )
        )
    picks = fa.weft_picks_over(limit)
    if picks:
        longest = int(fa.weft[picks, :].max())
        out.append(
            Violation(
                "long_float",
                Severity.SOFT,
                Location(Quadrant.DRAWDOWN, rows=tuple(picks)),
                f"Weft floats on {_phrase('pick', picks)} are longer than your limit of "
                f"{limit} (up to {longest} ends).",
            )
        )
    return out


def _sett_far_from_estimate(draft: Draft, config: ValidationConfig) -> list[Violation]:
    if not draft.sett_epcm:
        return []
    estimate, warp = draft_estimate(draft)
    if estimate is None or warp is None:
        return []
    diff = (draft.sett_epcm - estimate.epcm) / estimate.epcm
    if abs(diff) <= config.sett_margin:
        return []
    if estimate.closest and diff < 0:
        return []  # more open than the closest sett is a choice, not a problem
    how = "denser" if diff > 0 else "more open"
    structure = STRUCTURE_LABELS[draft.structure] if draft.structure else ""
    mixed = " (the yarn most of the warp uses)" if warp.mixed else ""
    return [
        Violation(
            "sett_far_from_estimate",
            Severity.SOFT,
            Location(),
            f"The sett, {draft.sett_epcm:g} ends per cm ({draft.sett_epcm * CM_PER_INCH:.1f} "
            f"per inch), is {abs(diff):.0%} {how} than the "
            f"{'closest sett' if estimate.closest else 'estimate'} of {estimate.epcm:.1f} "
            f"ends per cm ({estimate.epi:.1f} per inch) for {warp.yarn.name}{mixed} in "
            f"{structure}, from the {estimate.basis}. Weave a sample to check.",
        )
    ]


def validate(
    draft: Draft, loom: LoomProfile | None = None, config: ValidationConfig = DEFAULT_CONFIG
) -> list[Violation]:
    """All violations of ``draft`` on ``loom`` (default: the draft's own loom), HARD first."""
    return hard_violations(draft, loom) + soft_violations(draft, loom, config)


def has_hard(violations: Sequence[Violation]) -> bool:
    return any(v.severity is Severity.HARD for v in violations)
