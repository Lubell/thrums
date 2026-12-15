"""Draft data model.

Indexing is 0-based internally and 1-based in the UI and CLI output.
All grids are boolean NumPy matrices (SPEC section 4).
"""

from __future__ import annotations

import dataclasses
from dataclasses import dataclass, field
from enum import Enum
from typing import TYPE_CHECKING, Any

import numpy as np
from numpy.typing import NDArray

if TYPE_CHECKING:
    from thrums.core.loom import LoomProfile
    from thrums.core.sett import Structure
    from thrums.core.yarn import Yarn

BoolGrid = NDArray[np.bool_]
IndexArray = NDArray[np.intp]


class ShedType(Enum):
    RISING = "RISING"
    SINKING = "SINKING"


class ControlMode(Enum):
    TREADLE = "TREADLE"
    LIFTPLAN = "LIFTPLAN"


MAX_THREADS = 4000
"""The most ends or picks a draft may have (the New Draft and Resize limits)."""


class Quadrant(Enum):
    THREADING = "THREADING"
    TIEUP = "TIEUP"
    TREADLING = "TREADLING"
    LIFTPLAN = "LIFTPLAN"
    DRAWDOWN = "DRAWDOWN"


@dataclass(frozen=True)
class Color:
    r: int
    g: int
    b: int
    name: str | None = None

    def __post_init__(self) -> None:
        for channel in (self.r, self.g, self.b):
            if not 0 <= channel <= 255:
                raise ValueError(f"color channel {channel} is outside 0..255")


@dataclass(frozen=True)
class PaletteEntry:
    color: Color
    yarn_id: str | None = None  # links to a Yarn in draft.yarns (stage 9)


class PutUpUnit(Enum):
    GRAMS = "g"
    METERS = "m"


@dataclass(frozen=True)
class PutUp:
    """How much one cone, tube or skein of a yarn holds."""

    amount: float  # > 0
    unit: PutUpUnit


# Starting values for the quantity plan, from Handwoven magazine (Madelyn van der
# Hoogt, "Ask Madelyn" columns; see DECISIONS.md, stage 15). Starting points only:
# weavers adjust them from their own samples.
DEFAULT_WARP_ALLOWANCE_PCT = 10.0  # warp take-up and shrinkage, of the on-loom length
DEFAULT_WEFT_TAKEUP_PCT = 10.0
DEFAULT_LOOM_WASTE_CM = 27 * 2.54  # 27 inches


@dataclass(frozen=True)
class QuantityPlan:
    """What the weaver plans to weave, for warp and weft quantities (stage 15).

    Lengths are in cm and per piece. The measured lengths describe one finished
    piece, for comparing the actual take-up and shrinkage with the plan.
    """

    finished_length_cm: float | None = None
    pieces: int = 1
    extra_per_piece_cm: float = 0.0  # fringe or hems
    loom_waste_cm: float = DEFAULT_LOOM_WASTE_CM
    warp_allowance_pct: float = DEFAULT_WARP_ALLOWANCE_PCT
    weft_takeup_pct: float = DEFAULT_WEFT_TAKEUP_PCT
    put_ups: dict[str, PutUp] = field(default_factory=dict)  # yarn id -> put-up
    measured_on_loom_cm: float | None = None
    measured_off_loom_cm: float | None = None
    measured_finished_cm: float | None = None

    def problems(self) -> list[str]:
        """What is out of range, in words; empty when the plan is usable."""
        out = []
        if self.finished_length_cm is not None and not self.finished_length_cm > 0:
            out.append("the finished length must be greater than 0")
        if self.pieces < 1:
            out.append("there must be at least 1 piece")
        if self.extra_per_piece_cm < 0:
            out.append("fringe and hems cannot be negative")
        if self.loom_waste_cm < 0:
            out.append("loom waste cannot be negative")
        if not 0 <= self.warp_allowance_pct < 100:
            out.append("warp take-up and shrinkage must be at least 0% and under 100%")
        if not 0 <= self.weft_takeup_pct < 1000:
            out.append("weft take-up must be at least 0% and under 1000%")
        for yarn_id, put_up in self.put_ups.items():
            if not put_up.amount > 0:
                out.append(f"the put-up of {yarn_id} must be greater than 0")
        for value in (
            self.measured_on_loom_cm,
            self.measured_off_loom_cm,
            self.measured_finished_cm,
        ):
            if value is not None and not value > 0:
                out.append("measured lengths must be greater than 0")
                break
        return out


@dataclass
class DraftMeta:
    title: str = ""
    author: str = ""
    notes: str = ""
    created: str = ""  # ISO 8601
    modified: str = ""  # ISO 8601


WARP_PALETTE_INDEX = 0
WEFT_PALETTE_INDEX = 1


def default_palette() -> list[PaletteEntry]:
    """Two neutral entries: index 0 for warp, index 1 for weft."""
    return [
        PaletteEntry(Color(47, 42, 38, "Dark")),
        PaletteEntry(Color(244, 237, 225, "Light")),
    ]


def _empty(rows: int, cols: int) -> BoolGrid:
    return np.zeros((rows, cols), dtype=np.bool_)


@dataclass(eq=False)
class Draft:
    """A complete draft.

    In TREADLE mode, ``tieup`` and ``treadling`` are the source of truth and
    ``liftplan`` is an empty ``(0, num_shafts)`` array (use
    ``drawdown.lifted_shafts`` to derive it). In LIFTPLAN mode, ``liftplan`` is
    the source of truth and ``tieup``/``treadling`` are empty arrays.
    """

    meta: DraftMeta
    loom: LoomProfile
    num_ends: int
    num_picks: int

    threading: BoolGrid  # (num_ends, num_shafts)
    tieup: BoolGrid  # (num_treadles, num_shafts)   TREADLE mode
    treadling: BoolGrid  # (num_picks, num_treadles)    TREADLE mode
    liftplan: BoolGrid  # (num_picks, num_shafts)      LIFTPLAN mode

    palette: list[PaletteEntry]
    warp_colors: IndexArray  # (num_ends,)
    weft_colors: IndexArray  # (num_picks,)

    # Cloth parameters (stage 9).
    sett_epcm: float | None = None  # warp ends per cm
    ppcm: float | None = None  # weft picks per cm
    yarns: dict[str, Yarn] = field(default_factory=dict)  # copied in from the library
    structure: Structure | None = None  # chosen by the weaver, for sett estimates
    # Draw cloth mode (stage 11): the drawn drawdown, (num_picks, num_ends), True where
    # the warp is on top. When set it is the source of truth and the grids follow it
    # (core/drawcloth.py); None in the thread editor.
    drawing: BoolGrid | None = None
    # Warp and weft quantities (stage 15).
    plan: QuantityPlan = field(default_factory=QuantityPlan)

    __hash__ = None  # type: ignore[assignment]  # mutable, compared by value

    def __post_init__(self) -> None:
        self.check_shapes()

    # ------------------------------------------------------------ construction

    @classmethod
    def new(cls, loom: LoomProfile, num_ends: int, num_picks: int) -> Draft:
        """Create an empty draft for ``loom``."""
        if num_ends < 0 or num_picks < 0:
            raise ValueError("the number of ends and picks cannot be negative")
        shafts = loom.num_shafts
        if loom.control_mode is ControlMode.TREADLE:
            treadles = loom.num_treadles or 0
            tieup, treadling = _empty(treadles, shafts), _empty(num_picks, treadles)
            liftplan = _empty(0, shafts)
        else:
            tieup, treadling = _empty(0, shafts), _empty(num_picks, 0)
            liftplan = _empty(num_picks, shafts)
        return cls(
            meta=DraftMeta(),
            loom=loom,
            num_ends=num_ends,
            num_picks=num_picks,
            threading=_empty(num_ends, shafts),
            tieup=tieup,
            treadling=treadling,
            liftplan=liftplan,
            palette=default_palette(),
            warp_colors=np.full(num_ends, WARP_PALETTE_INDEX, dtype=np.intp),
            weft_colors=np.full(num_picks, WEFT_PALETTE_INDEX, dtype=np.intp),
        )

    def copy(self) -> Draft:
        """A deep copy (arrays and palette list are not shared)."""
        return dataclasses.replace(
            self,
            meta=dataclasses.replace(self.meta),
            threading=self.threading.copy(),
            tieup=self.tieup.copy(),
            treadling=self.treadling.copy(),
            liftplan=self.liftplan.copy(),
            palette=list(self.palette),
            warp_colors=self.warp_colors.copy(),
            weft_colors=self.weft_colors.copy(),
            yarns=dict(self.yarns),
            drawing=None if self.drawing is None else self.drawing.copy(),
        )

    # ------------------------------------------------------------ derived

    @property
    def num_shafts(self) -> int:
        return self.loom.num_shafts

    @property
    def num_treadles(self) -> int:
        """Treadles in use by the grids (0 in LIFTPLAN mode)."""
        return int(self.tieup.shape[0])

    @property
    def control_mode(self) -> ControlMode:
        return self.loom.control_mode

    # ------------------------------------------------------------ invariants

    def check_shapes(self) -> None:
        """Raise ``ValueError`` if any grid has the wrong shape or dtype."""
        s, e, p = self.num_shafts, self.num_ends, self.num_picks
        expected: dict[str, tuple[int, ...]] = {"threading": (e, s)}
        if self.control_mode is ControlMode.TREADLE:
            t = self.loom.num_treadles
            if t is None:
                raise ValueError("a treadle loom needs a number of treadles")
            expected |= {"tieup": (t, s), "treadling": (p, t), "liftplan": (0, s)}
        else:
            expected |= {"tieup": (0, s), "treadling": (p, 0), "liftplan": (p, s)}
        for name, shape in expected.items():
            grid: NDArray[Any] = getattr(self, name)
            if grid.dtype != np.bool_:
                raise ValueError(f"{name} must be a bool array, got {grid.dtype}")
            if grid.shape != shape:
                raise ValueError(f"{name} has shape {grid.shape}, expected {shape}")
        for name, length in (("warp_colors", e), ("weft_colors", p)):
            colors: NDArray[Any] = getattr(self, name)
            if colors.shape != (length,):
                raise ValueError(f"{name} has shape {colors.shape}, expected ({length},)")
            if not np.issubdtype(colors.dtype, np.integer):
                raise ValueError(f"the {name.replace('_', ' ')} must be whole numbers")
            if length and (colors.min() < 0 or colors.max() >= len(self.palette)):
                raise ValueError(f"{name} refers to a palette entry that does not exist")
        if self.drawing is not None:
            if self.drawing.dtype != np.bool_:
                raise ValueError(f"drawing must be a bool array, got {self.drawing.dtype}")
            if self.drawing.shape != (p, e):
                raise ValueError(f"drawing has shape {self.drawing.shape}, expected {(p, e)}")

    # ------------------------------------------------------------ equality

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Draft):
            return NotImplemented
        return (
            self.meta == other.meta
            and self.loom == other.loom
            and self.num_ends == other.num_ends
            and self.num_picks == other.num_picks
            and np.array_equal(self.threading, other.threading)
            and np.array_equal(self.tieup, other.tieup)
            and np.array_equal(self.treadling, other.treadling)
            and np.array_equal(self.liftplan, other.liftplan)
            and self.palette == other.palette
            and np.array_equal(self.warp_colors, other.warp_colors)
            and np.array_equal(self.weft_colors, other.weft_colors)
            and self.sett_epcm == other.sett_epcm
            and self.ppcm == other.ppcm
            and self.yarns == other.yarns
            and self.structure == other.structure
            and _same_drawing(self.drawing, other.drawing)
            and self.plan == other.plan
        )


def _same_drawing(a: BoolGrid | None, b: BoolGrid | None) -> bool:
    if a is None or b is None:
        return a is None and b is None
    return np.array_equal(a, b)


# ---------------------------------------------------------------- resizing


def _fit(grid: BoolGrid, rows: int, cols: int) -> BoolGrid:
    """Copy ``grid`` into a new ``(rows, cols)`` grid, keeping what fits."""
    out = _empty(rows, cols)
    r, c = min(rows, grid.shape[0]), min(cols, grid.shape[1])
    out[:r, :c] = grid[:r, :c]
    return out


def _fit_colors(colors: IndexArray, length: int, default: int) -> IndexArray:
    fill = int(colors[-1]) if len(colors) else default
    out = np.full(length, fill, dtype=np.intp)
    n = min(length, len(colors))
    out[:n] = colors[:n]
    return out


def resize(
    draft: Draft,
    *,
    num_ends: int | None = None,
    num_picks: int | None = None,
    num_shafts: int | None = None,
    num_treadles: int | None = None,
) -> Draft:
    """Return a resized copy of ``draft``, preserving existing data where it fits.

    Data outside the new bounds is dropped; callers that need confirmation
    before removing content (SPEC 14.2) must check first. New ends and picks
    take the color of the last existing end or pick.

    Changing ``num_shafts`` or ``num_treadles`` also updates the draft's loom
    profile; ``num_treadles`` is only meaningful in TREADLE mode.
    """
    e = draft.num_ends if num_ends is None else num_ends
    p = draft.num_picks if num_picks is None else num_picks
    s = draft.num_shafts if num_shafts is None else num_shafts
    if e < 0 or p < 0:
        raise ValueError("the number of ends and picks cannot be negative")

    loom = draft.loom
    last_color = len(draft.palette) - 1
    if num_shafts is not None:
        loom = dataclasses.replace(loom, num_shafts=s)
    if draft.control_mode is ControlMode.TREADLE:
        t = draft.num_treadles if num_treadles is None else num_treadles
        if num_treadles is not None:
            loom = dataclasses.replace(loom, num_treadles=t)
        tieup, treadling = _fit(draft.tieup, t, s), _fit(draft.treadling, p, t)
        liftplan = _empty(0, s)
    else:
        if num_treadles is not None:
            raise ValueError("a LIFTPLAN draft has no treadles to resize")
        tieup, treadling = _empty(0, s), _empty(p, 0)
        liftplan = _fit(draft.liftplan, p, s)

    return dataclasses.replace(
        draft,
        meta=dataclasses.replace(draft.meta),
        loom=loom,
        num_ends=e,
        num_picks=p,
        threading=_fit(draft.threading, e, s),
        tieup=tieup,
        treadling=treadling,
        liftplan=liftplan,
        palette=list(draft.palette),
        # New threads take the last thread's color; with none, the default warp or weft
        # color if the palette has it, else its last color.
        warp_colors=_fit_colors(draft.warp_colors, e, min(WARP_PALETTE_INDEX, last_color)),
        weft_colors=_fit_colors(draft.weft_colors, p, min(WEFT_PALETTE_INDEX, last_color)),
        yarns=dict(draft.yarns),
        drawing=None if draft.drawing is None else _fit(draft.drawing, p, e),
    )
