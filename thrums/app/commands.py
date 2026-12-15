"""Undoable edits to a draft (SPEC section 8).

Every change to a ``Draft`` goes through a command executed by
``Document.execute``. A command's ``apply`` records whatever ``revert`` needs,
so apply followed by revert restores the draft exactly. A command that cannot
run raises ``CommandRejectedError`` from ``apply`` and leaves the draft untouched.

Indices are 0-based. Grid commands address a quadrant's own grid:
threading (end, shaft), tie-up (treadle, shaft), treadling (pick, treadle),
liftplan (pick, shaft). The drawdown is derived and cannot be edited.
"""

from __future__ import annotations

import dataclasses
from collections.abc import Sequence
from dataclasses import dataclass, field
from enum import Enum
from typing import Protocol

import numpy as np

from thrums.core import transforms
from thrums.core.convert import change_loom, change_loom_removing
from thrums.core.drawcloth import rederive, start_drawing, stop_drawing
from thrums.core.loom import LoomProfile
from thrums.core.model import (
    BoolGrid,
    ControlMode,
    Draft,
    DraftMeta,
    IndexArray,
    PaletteEntry,
    Quadrant,
    QuantityPlan,
    resize,
)
from thrums.core.sett import Structure
from thrums.core.transforms import Axis, Span, TransformError
from thrums.core.validate import Violation
from thrums.core.yarn import Yarn


class Region(Enum):
    """What a change touched, so views can redraw only that."""

    THREADING = "THREADING"
    TIEUP = "TIEUP"
    TREADLING = "TREADLING"
    LIFTPLAN = "LIFTPLAN"
    DRAWDOWN = "DRAWDOWN"
    WARP_COLORS = "WARP_COLORS"
    WEFT_COLORS = "WEFT_COLORS"
    PALETTE = "PALETTE"
    META = "META"
    CLOTH = "CLOTH"  # yarns, sett, picks per cm, structure
    STRUCTURE = "STRUCTURE"  # sizes or loom changed: redraw everything


EVERYTHING = frozenset(Region)

EDITABLE = {
    Quadrant.THREADING: Region.THREADING,
    Quadrant.TIEUP: Region.TIEUP,
    Quadrant.TREADLING: Region.TREADLING,
    Quadrant.LIFTPLAN: Region.LIFTPLAN,
}


@dataclass(frozen=True)
class Touched:
    """Which ends and picks of the drawdown a grid edit can change (0-based).

    Lets the document refresh only those parts of its cached drawdown, and the
    canvas repaint only those parts of the screen.
    """

    ends: frozenset[int] = frozenset()
    picks: frozenset[int] = frozenset()

    def __or__(self, other: Touched) -> Touched:
        return Touched(self.ends | other.ends, self.picks | other.picks)


def touched_by(cmd: Command, draft: Draft) -> Touched | None:
    """What ``cmd`` touched, or None if it does not say (treat as everything in its regions)."""
    method = getattr(cmd, "touched", None)
    if method is None:
        return None
    result: Touched | None = method(draft)
    return result


def _touched_cells(draft: Draft, quadrant: Quadrant, cells: Sequence[tuple[int, int]]) -> Touched:
    rows = frozenset(int(r) for r, _ in cells)
    if quadrant is Quadrant.THREADING:
        return Touched(ends=rows)
    if quadrant in (Quadrant.TREADLING, Quadrant.LIFTPLAN):
        return Touched(picks=rows)
    # Tie-up (treadle, shaft): every pick that uses one of those treadles.
    treadles = sorted(rows)
    if not treadles or draft.num_picks == 0:
        return Touched()
    used = draft.treadling[:, treadles].any(axis=1)
    return Touched(picks=frozenset(int(p) for p in np.flatnonzero(used)))


class CommandRejectedError(Exception):
    """Raised by ``apply`` when a command cannot run. The draft is unchanged."""

    def __init__(self, message: str, violations: Sequence[Violation] = ()) -> None:
        super().__init__(message)
        self.violations = list(violations)


class Command(Protocol):
    label: str  # shown in the Edit menu: "Undo Toggle threading"

    @property
    def regions(self) -> frozenset[Region]: ...

    def apply(self, draft: Draft) -> None: ...

    def revert(self, draft: Draft) -> None: ...

    def merge(self, other: Command) -> bool:
        """Absorb ``other`` (already applied) into this command; True if merged."""
        ...


# ---------------------------------------------------------------- helpers


DRAWING_OWNS_GRIDS = (
    "In draw cloth mode the threading, tie-up and treadling follow from the drawing. "
    "Choose Draft > Edit Threads to edit them."
)


def _not_drawing(draft: Draft) -> None:
    if draft.drawing is not None:
        raise CommandRejectedError(DRAWING_OWNS_GRIDS)


def grid_of(draft: Draft, quadrant: Quadrant) -> BoolGrid:
    """The editable grid for ``quadrant``; rejects quadrants the draft's mode does not use,
    and every grid in draw cloth mode (the drawing is the source of truth)."""
    _not_drawing(draft)
    if quadrant not in EDITABLE:
        raise CommandRejectedError(f"the {quadrant.value.lower()} can't be changed by clicking it")
    treadle_only = quadrant in (Quadrant.TIEUP, Quadrant.TREADLING)
    if treadle_only and draft.control_mode is ControlMode.LIFTPLAN:
        raise CommandRejectedError("this draft uses a liftplan; it has no tie-up or treadling")
    if quadrant is Quadrant.LIFTPLAN and draft.control_mode is ControlMode.TREADLE:
        raise CommandRejectedError(
            "this draft uses treadling; edit the tie-up and treadling instead"
        )
    grid: BoolGrid = getattr(draft, quadrant.value.lower())
    return grid


def _check_cell(grid: BoolGrid, row: int, col: int) -> None:
    rows, cols = grid.shape
    if not (0 <= row < rows and 0 <= col < cols):
        raise CommandRejectedError(f"cell ({row + 1}, {col + 1}) is outside the grid")


def assign(draft: Draft, source: Draft) -> None:
    """Make ``draft`` equal to ``source`` in place (``source`` is not shared afterwards)."""
    copy = source.copy()
    for f in dataclasses.fields(Draft):
        setattr(draft, f.name, getattr(copy, f.name))


def _cell_regions(quadrant: Quadrant) -> frozenset[Region]:
    return frozenset({EDITABLE[quadrant], Region.DRAWDOWN})


# ---------------------------------------------------------------- grid commands


@dataclass
class SetCell:
    quadrant: Quadrant
    row: int
    col: int
    value: bool
    label: str = "Toggle cell"
    _old: bool | None = field(default=None, init=False, repr=False)

    @property
    def regions(self) -> frozenset[Region]:
        return _cell_regions(self.quadrant)

    def apply(self, draft: Draft) -> None:
        grid = grid_of(draft, self.quadrant)
        _check_cell(grid, self.row, self.col)
        self._old = bool(grid[self.row, self.col])
        grid[self.row, self.col] = self.value

    def revert(self, draft: Draft) -> None:
        assert self._old is not None, "revert before apply"
        grid_of(draft, self.quadrant)[self.row, self.col] = self._old

    def touched(self, draft: Draft) -> Touched:
        return _touched_cells(draft, self.quadrant, [(self.row, self.col)])

    def merge(self, other: Command) -> bool:
        return False


@dataclass
class PaintCells:
    """Set many cells to one value. Commands with the same ``stroke`` id (one
    mouse drag) merge into a single undo step."""

    quadrant: Quadrant
    cells: Sequence[tuple[int, int]]
    value: bool
    stroke: int | None = None
    label: str = "Paint cells"
    _old: dict[tuple[int, int], bool] = field(default_factory=dict, init=False, repr=False)

    @property
    def regions(self) -> frozenset[Region]:
        return _cell_regions(self.quadrant)

    def apply(self, draft: Draft) -> None:
        grid = grid_of(draft, self.quadrant)
        cells = [(int(r), int(c)) for r, c in self.cells]
        for r, c in cells:
            _check_cell(grid, r, c)
        self._old = {}
        for r, c in cells:
            self._old.setdefault((r, c), bool(grid[r, c]))
        for r, c in cells:
            grid[r, c] = self.value

    def revert(self, draft: Draft) -> None:
        grid = grid_of(draft, self.quadrant)
        for (r, c), old in self._old.items():
            grid[r, c] = old

    def touched(self, draft: Draft) -> Touched:
        return _touched_cells(draft, self.quadrant, list(self._old) or list(self.cells))

    def merge(self, other: Command) -> bool:
        if not (
            isinstance(other, PaintCells)
            and self.stroke is not None
            and other.stroke == self.stroke
            and other.quadrant is self.quadrant
            and other.value == self.value
        ):
            return False
        for cell, old in other._old.items():
            self._old.setdefault(cell, old)  # keep the value from before the stroke
        self.cells = [*self.cells, *other.cells]
        return True


@dataclass
class SetThreadingShaft:
    """Thread ``end`` on ``shaft`` only (None: leave the end empty).

    Commands with the same ``stroke`` id (one mouse drag across the threading)
    merge into a single undo step.
    """

    end: int
    shaft: int | None
    stroke: int | None = None
    label: str = "Set threading"
    _steps: list[tuple[int, int | None]] = field(default_factory=list, init=False, repr=False)
    _old: dict[int, BoolGrid] = field(default_factory=dict, init=False, repr=False)

    def __post_init__(self) -> None:
        self._steps = [(self.end, self.shaft)]

    @property
    def regions(self) -> frozenset[Region]:
        return _cell_regions(Quadrant.THREADING)

    def apply(self, draft: Draft) -> None:
        _not_drawing(draft)
        for end, shaft in self._steps:
            if not 0 <= end < draft.num_ends:
                raise CommandRejectedError(f"end {end + 1} does not exist")
            if shaft is not None and not 0 <= shaft < draft.num_shafts:
                raise CommandRejectedError(
                    f"shaft {shaft + 1} does not exist; the loom has {draft.num_shafts} shafts"
                )
        self._old = {}
        for end, shaft in self._steps:
            self._old.setdefault(end, draft.threading[end].copy())
            draft.threading[end] = False
            if shaft is not None:
                draft.threading[end, shaft] = True

    def revert(self, draft: Draft) -> None:
        assert self._old, "revert before apply"
        for end, row in self._old.items():
            draft.threading[end] = row

    def touched(self, draft: Draft) -> Touched:
        return Touched(ends=frozenset(end for end, _ in self._steps))

    def merge(self, other: Command) -> bool:
        if not (
            isinstance(other, SetThreadingShaft)
            and self.stroke is not None
            and other.stroke == self.stroke
        ):
            return False
        for end, row in other._old.items():
            self._old.setdefault(end, row)  # keep the row from before the stroke
        self._steps.extend(other._steps)
        return True


# ---------------------------------------------------------------- colors and palette


@dataclass
class _SetColors:
    """Set the palette color of some ends (warp) or picks (weft).

    ``color`` is one palette index for every thread in ``indices``, or one index
    per thread (a color sequence). Commands with the same ``stroke`` id (one
    drag along a color band) merge into a single undo step.
    """

    indices: Sequence[int]
    color: int | Sequence[int]
    label: str
    stroke: int | None = None
    _attr: str = field(default="", init=False, repr=False)
    _steps: list[tuple[IndexArray, IndexArray]] = field(
        default_factory=list, init=False, repr=False
    )
    _old: dict[int, int] = field(default_factory=dict, init=False, repr=False)

    def _values(self) -> tuple[IndexArray, IndexArray]:
        idx = np.asarray(list(self.indices), dtype=np.intp)
        if isinstance(self.color, int | np.integer):
            values = np.full(idx.shape, int(self.color), dtype=np.intp)
        else:
            values = np.asarray(list(self.color), dtype=np.intp)
            if values.shape != idx.shape:
                raise CommandRejectedError("give one color per thread")
        return idx, values

    def apply(self, draft: Draft) -> None:
        colors: IndexArray = getattr(draft, self._attr)
        steps = self._steps or [self._values()]
        for idx, values in steps:
            if idx.size and (idx.min() < 0 or idx.max() >= len(colors)):
                raise CommandRejectedError("a color was set on a thread that does not exist")
            if values.size and (values.min() < 0 or values.max() >= len(draft.palette)):
                bad = int(values.max() if values.max() >= len(draft.palette) else values.min())
                raise CommandRejectedError(f"palette color {bad} does not exist")
        self._steps = steps
        self._old = {}
        for idx, values in steps:
            for i in idx:
                self._old.setdefault(int(i), int(colors[i]))
            colors[idx] = values

    def revert(self, draft: Draft) -> None:
        assert self._steps, "revert before apply"
        colors: IndexArray = getattr(draft, self._attr)
        for i, old in self._old.items():
            colors[i] = old

    def merge(self, other: Command) -> bool:
        if not (
            isinstance(other, type(self))
            and self.stroke is not None
            and other.stroke == self.stroke
        ):
            return False
        for i, old in other._old.items():
            self._old.setdefault(i, old)  # keep the color from before the stroke
        self._steps.extend(other._steps)
        return True

    def threads(self) -> frozenset[int]:
        return frozenset(int(i) for idx, _ in self._steps for i in idx)


@dataclass
class SetWarpColor(_SetColors):
    label: str = "Set warp color"

    def __post_init__(self) -> None:
        self._attr = "warp_colors"

    @property
    def regions(self) -> frozenset[Region]:
        return frozenset({Region.WARP_COLORS, Region.DRAWDOWN})

    def touched(self, draft: Draft) -> Touched:
        return Touched(ends=self.threads())


@dataclass
class SetWeftColor(_SetColors):
    label: str = "Set weft color"

    def __post_init__(self) -> None:
        self._attr = "weft_colors"

    @property
    def regions(self) -> frozenset[Region]:
        return frozenset({Region.WEFT_COLORS, Region.DRAWDOWN})

    def touched(self, draft: Draft) -> Touched:
        return Touched(picks=self.threads())


@dataclass
class RemovePaletteColor:
    """Remove palette color ``index``; threads using it take ``replacement`` first.

    ``replacement`` is an index in the palette before removal. Later colors move
    down by one, so every thread keeps its color.
    """

    index: int
    replacement: int | None = None
    label: str = "Remove color"
    _old: tuple[list[PaletteEntry], IndexArray, IndexArray] | None = field(
        default=None, init=False, repr=False
    )

    @property
    def regions(self) -> frozenset[Region]:
        return frozenset({Region.PALETTE, Region.DRAWDOWN, Region.WARP_COLORS, Region.WEFT_COLORS})

    def apply(self, draft: Draft) -> None:
        n = len(draft.palette)
        if not 0 <= self.index < n:
            raise CommandRejectedError(f"palette color {self.index + 1} does not exist")
        if n == 1:
            raise CommandRejectedError("the palette needs at least one color")
        used = bool(
            (draft.warp_colors == self.index).any() or (draft.weft_colors == self.index).any()
        )
        if used:
            r = self.replacement
            if r is None or r == self.index or not 0 <= r < n:
                raise CommandRejectedError(
                    f"palette color {self.index + 1} is in use; choose a color to replace it"
                )
        self._old = (list(draft.palette), draft.warp_colors.copy(), draft.weft_colors.copy())
        for attr in ("warp_colors", "weft_colors"):
            colors: IndexArray = getattr(draft, attr)
            if used and self.replacement is not None:
                colors[colors == self.index] = self.replacement
            colors[colors > self.index] -= 1
        draft.palette = [e for i, e in enumerate(draft.palette) if i != self.index]

    def revert(self, draft: Draft) -> None:
        assert self._old is not None, "revert before apply"
        palette, warp, weft = self._old
        draft.palette = list(palette)
        draft.warp_colors[:] = warp
        draft.weft_colors[:] = weft

    def merge(self, other: Command) -> bool:
        return False


@dataclass
class EditPalette:
    """Replace the palette. Every color in use by the warp or weft must still exist."""

    palette: Sequence[PaletteEntry]
    label: str = "Edit palette"
    _old: list[PaletteEntry] | None = field(default=None, init=False, repr=False)

    @property
    def regions(self) -> frozenset[Region]:
        return frozenset({Region.PALETTE, Region.DRAWDOWN, Region.WARP_COLORS, Region.WEFT_COLORS})

    def apply(self, draft: Draft) -> None:
        new = list(self.palette)
        if not new:
            raise CommandRejectedError("the palette needs at least one color")
        used = max(int(draft.warp_colors.max(initial=0)), int(draft.weft_colors.max(initial=0)))
        if used >= len(new):
            raise CommandRejectedError(
                f"palette color {used} is still used by the warp or weft; recolor those "
                "threads first"
            )
        self._old = list(draft.palette)
        draft.palette = new

    def revert(self, draft: Draft) -> None:
        assert self._old is not None, "revert before apply"
        draft.palette = list(self._old)

    def merge(self, other: Command) -> bool:
        return False

    @classmethod
    def add(cls, draft: Draft, entry: PaletteEntry) -> EditPalette:
        return cls([*draft.palette, entry], label="Add color")

    @classmethod
    def replace(cls, draft: Draft, index: int, entry: PaletteEntry) -> EditPalette:
        palette = list(draft.palette)
        palette[index] = entry
        return cls(palette, label="Change color")


# ---------------------------------------------------------------- whole-draft commands


@dataclass
class _Snapshot:
    """Base for commands that replace the whole draft; revert restores a copy."""

    label: str
    _before: Draft | None = field(default=None, init=False, repr=False)

    @property
    def regions(self) -> frozenset[Region]:
        return EVERYTHING

    def build(self, draft: Draft) -> Draft:
        raise NotImplementedError

    def apply(self, draft: Draft) -> None:
        new = self.build(draft)  # may raise CommandRejectedError before anything changes
        self._before = draft.copy()
        assign(draft, new)

    def revert(self, draft: Draft) -> None:
        assert self._before is not None, "revert before apply"
        assign(draft, self._before)

    def merge(self, other: Command) -> bool:
        return False


@dataclass
class ResizeDraft(_Snapshot):
    """Change the number of ends, picks, shafts, or treadles (None keeps the current value).

    Content outside the new size is removed; the UI confirms that first (SPEC 14.2).
    With ``continue_pattern``, added ends and picks continue the pattern of the ones
    before them (``transforms.continue_pattern``) instead of staying empty; either
    way it is one undo step.
    """

    num_ends: int | None = None
    num_picks: int | None = None
    num_shafts: int | None = None
    num_treadles: int | None = None
    continue_pattern: bool = False
    label: str = "Resize draft"

    def build(self, draft: Draft) -> Draft:
        try:
            resized = resize(
                draft,
                num_ends=self.num_ends,
                num_picks=self.num_picks,
                num_shafts=self.num_shafts,
                num_treadles=self.num_treadles,
            )
            if self.continue_pattern:
                resized = transforms.continue_pattern(resized, Axis.ENDS, draft.num_ends)
                resized = transforms.continue_pattern(resized, Axis.PICKS, draft.num_picks)
            return rederive(resized)  # draw cloth mode: the grids follow the resized drawing
        except ValueError as exc:
            raise CommandRejectedError(str(exc)) from None


@dataclass
class ChangeLoom(_Snapshot):
    """Move the draft to another loom, keeping the cloth (see ``convert.change_loom``).

    With ``remove_misfits`` it first removes the marks on shafts and treadles the
    new loom lacks (``convert.plan_loom_change`` lists them; the UI confirms first).
    Removal and loom change are one undo step.
    """

    loom: LoomProfile | None = None
    remove_misfits: bool = False
    label: str = "Change loom"

    def build(self, draft: Draft) -> Draft:
        if self.loom is None:
            raise CommandRejectedError("no loom given")
        convert = change_loom_removing if self.remove_misfits else change_loom
        new, problems = convert(draft, self.loom)
        if problems:
            raise CommandRejectedError(problems[0].message, problems)
        return new


@dataclass
class EditMeta:
    """Change title, author, notes, or dates. Fields left as None are kept."""

    title: str | None = None
    author: str | None = None
    notes: str | None = None
    created: str | None = None
    modified: str | None = None
    label: str = "Edit draft info"
    _old: DraftMeta | None = field(default=None, init=False, repr=False)

    @property
    def regions(self) -> frozenset[Region]:
        return frozenset({Region.META})

    def changes(self) -> dict[str, str]:
        names = ("title", "author", "notes", "created", "modified")
        return {n: v for n in names if (v := getattr(self, n)) is not None}

    def apply(self, draft: Draft) -> None:
        self._old = dataclasses.replace(draft.meta)
        draft.meta = dataclasses.replace(draft.meta, **self.changes())

    def revert(self, draft: Draft) -> None:
        assert self._old is not None, "revert before apply"
        draft.meta = dataclasses.replace(self._old)

    def merge(self, other: Command) -> bool:
        return False


# ---------------------------------------------------------------- yarns and cloth (stage 9)


@dataclass
class AddYarn:
    """Copy ``yarn`` into the draft, replacing a yarn with the same id (an edit)."""

    yarn: Yarn
    label: str = "Add yarn"
    _old: Yarn | None = field(default=None, init=False, repr=False)
    _existed: bool = field(default=False, init=False, repr=False)

    @property
    def regions(self) -> frozenset[Region]:
        return frozenset({Region.CLOTH, Region.PALETTE})

    def apply(self, draft: Draft) -> None:
        self._existed = self.yarn.id in draft.yarns
        self._old = draft.yarns.get(self.yarn.id)
        draft.yarns = {**draft.yarns, self.yarn.id: self.yarn}

    def revert(self, draft: Draft) -> None:
        yarns = dict(draft.yarns)
        if self._existed and self._old is not None:
            yarns[self.yarn.id] = self._old
        else:
            yarns.pop(self.yarn.id, None)
        draft.yarns = yarns

    def merge(self, other: Command) -> bool:
        return False


@dataclass
class RemoveYarn:
    """Remove a yarn from the draft; palette colors linked to it lose the link."""

    yarn_id: str
    label: str = "Remove yarn"
    _old: tuple[dict[str, Yarn], list[PaletteEntry], QuantityPlan] | None = field(
        default=None, init=False, repr=False
    )

    @property
    def regions(self) -> frozenset[Region]:
        return frozenset({Region.CLOTH, Region.PALETTE})

    def apply(self, draft: Draft) -> None:
        if self.yarn_id not in draft.yarns:
            raise CommandRejectedError(f"the draft has no yarn {self.yarn_id}")
        self._old = (dict(draft.yarns), list(draft.palette), draft.plan)
        draft.yarns = {k: v for k, v in draft.yarns.items() if k != self.yarn_id}
        if self.yarn_id in draft.plan.put_ups:
            put_ups = {k: v for k, v in draft.plan.put_ups.items() if k != self.yarn_id}
            draft.plan = dataclasses.replace(draft.plan, put_ups=put_ups)
        draft.palette = [
            dataclasses.replace(e, yarn_id=None) if e.yarn_id == self.yarn_id else e
            for e in draft.palette
        ]

    def revert(self, draft: Draft) -> None:
        assert self._old is not None, "revert before apply"
        yarns, palette, plan = self._old
        draft.yarns, draft.palette, draft.plan = dict(yarns), list(palette), plan

    def merge(self, other: Command) -> bool:
        return False


@dataclass
class LinkPaletteYarn:
    """Link palette color ``index`` to a yarn in the draft (None removes the link)."""

    index: int
    yarn_id: str | None
    label: str = "Link color to yarn"
    _old: str | None = field(default=None, init=False, repr=False)

    @property
    def regions(self) -> frozenset[Region]:
        return frozenset({Region.CLOTH, Region.PALETTE})

    def apply(self, draft: Draft) -> None:
        if not 0 <= self.index < len(draft.palette):
            raise CommandRejectedError(f"palette color {self.index + 1} does not exist")
        if self.yarn_id is not None and self.yarn_id not in draft.yarns:
            raise CommandRejectedError(f"the draft has no yarn {self.yarn_id}; add it first")
        entry = draft.palette[self.index]
        self._old = entry.yarn_id
        palette = list(draft.palette)
        palette[self.index] = dataclasses.replace(entry, yarn_id=self.yarn_id)
        draft.palette = palette

    def revert(self, draft: Draft) -> None:
        palette = list(draft.palette)
        palette[self.index] = dataclasses.replace(palette[self.index], yarn_id=self._old)
        draft.palette = palette

    def merge(self, other: Command) -> bool:
        return False


@dataclass
class _SetDensity:
    """Set a per-cm density on the draft (None clears it)."""

    value: float | None
    label: str = ""
    _old: float | None = field(default=None, init=False, repr=False)
    attr = ""  # overridden
    what = ""

    @property
    def regions(self) -> frozenset[Region]:
        return frozenset({Region.CLOTH})

    def apply(self, draft: Draft) -> None:
        v = self.value
        if v is not None and not (v > 0 and v < float("inf")):
            raise CommandRejectedError(f"the {self.what} must be greater than 0")
        self._old = getattr(draft, self.attr)
        setattr(draft, self.attr, v)

    def revert(self, draft: Draft) -> None:
        setattr(draft, self.attr, self._old)

    def merge(self, other: Command) -> bool:
        return False  # the sidebar applies a value once editing finishes


@dataclass
class SetSett(_SetDensity):
    """Warp ends per cm."""

    label: str = "Set sett"
    attr = "sett_epcm"
    what = "sett"


@dataclass
class SetPpcm(_SetDensity):
    """Weft picks per cm."""

    label: str = "Set picks per cm"
    attr = "ppcm"
    what = "picks per cm"


@dataclass
class SetStructure:
    structure: Structure | None
    label: str = "Set structure"
    _old: Structure | None = field(default=None, init=False, repr=False)

    @property
    def regions(self) -> frozenset[Region]:
        return frozenset({Region.CLOTH})

    def apply(self, draft: Draft) -> None:
        self._old = draft.structure
        draft.structure = self.structure

    def revert(self, draft: Draft) -> None:
        draft.structure = self._old

    def merge(self, other: Command) -> bool:
        return False


@dataclass
class SetQuantityPlan:
    """Replace the quantity plan (stage 15)."""

    plan: QuantityPlan
    label: str = "Change quantities"
    _old: QuantityPlan | None = field(default=None, init=False, repr=False)

    @property
    def regions(self) -> frozenset[Region]:
        return frozenset({Region.CLOTH})

    def apply(self, draft: Draft) -> None:
        problems = self.plan.problems()
        if problems:
            raise CommandRejectedError(problems[0][0].upper() + problems[0][1:] + ".")
        for yarn_id in self.plan.put_ups:
            if yarn_id not in draft.yarns:
                raise CommandRejectedError(f"the draft has no yarn {yarn_id}; add it first")
        self._old = draft.plan
        draft.plan = self.plan

    def revert(self, draft: Draft) -> None:
        assert self._old is not None, "revert before apply"
        draft.plan = self._old

    def merge(self, other: Command) -> bool:
        return False  # the sidebar applies a value once editing finishes


# ---------------------------------------------------------------- transforms (stage 10)


@dataclass
class _Transform(_Snapshot):
    """A ``core.transforms`` function as an undoable command. Transforms that remove or
    overwrite content are confirmed by the UI first (``transforms.plan_*``)."""

    def transform(self, draft: Draft) -> Draft:
        raise NotImplementedError

    def build(self, draft: Draft) -> Draft:
        try:
            return self.transform(draft)
        except TransformError as exc:
            raise CommandRejectedError(str(exc)) from None


@dataclass(kw_only=True)
class InsertThreads(_Transform):
    axis: Axis
    at: int
    how_many: int
    label: str = "Insert"

    def transform(self, draft: Draft) -> Draft:
        return transforms.insert(draft, self.axis, self.at, self.how_many)


@dataclass(kw_only=True)
class DeleteThreads(_Transform):
    axis: Axis
    span: Span
    label: str = "Delete"

    def transform(self, draft: Draft) -> Draft:
        return transforms.delete(draft, self.axis, self.span)


@dataclass(kw_only=True)
class RepeatThreads(_Transform):
    axis: Axis
    span: Span
    times: int
    label: str = "Repeat"

    def transform(self, draft: Draft) -> Draft:
        return transforms.repeat(draft, self.axis, self.span, self.times)


@dataclass(kw_only=True)
class FillThreads(_Transform):
    axis: Axis
    span: Span
    label: str = "Fill"

    def transform(self, draft: Draft) -> Draft:
        return transforms.fill(draft, self.axis, self.span)


@dataclass(kw_only=True)
class PointThreads(_Transform):
    axis: Axis
    span: Span
    label: str = "Point"

    def transform(self, draft: Draft) -> Draft:
        return transforms.point(draft, self.axis, self.span)


@dataclass(kw_only=True)
class ReverseThreads(_Transform):
    axis: Axis
    span: Span
    label: str = "Reverse"

    def transform(self, draft: Draft) -> Draft:
        return transforms.reverse(draft, self.axis, self.span)


@dataclass
class InvertTieup(_Transform):
    label: str = "Invert tie-up"

    def transform(self, draft: Draft) -> Draft:
        return transforms.invert_tieup(draft)


@dataclass
class FlipShed(_Transform):
    """Rising shed to sinking or back, keeping the tie-up and treadling or liftplan."""

    label: str = "Flip shed"

    def transform(self, draft: Draft) -> Draft:
        return transforms.flip_shed(draft)


@dataclass
class TreadleAsDrawnIn(_Transform):
    label: str = "Treadle as drawn in"

    def transform(self, draft: Draft) -> Draft:
        return transforms.treadle_as_drawn_in(draft)


# ---------------------------------------------------------------- draw cloth mode (stage 11)

GRID_REGIONS = frozenset(
    {Region.THREADING, Region.TIEUP, Region.TREADLING, Region.LIFTPLAN, Region.DRAWDOWN}
)


@dataclass
class PaintDrawing:
    """Set cells of the drawing (pick, end) and rebuild the grids from it. Commands with
    the same ``stroke`` id (one mouse drag) merge into a single undo step."""

    cells: Sequence[tuple[int, int]]
    value: bool
    stroke: int | None = None
    label: str = "Draw cloth"
    _old: dict[tuple[int, int], bool] = field(default_factory=dict, init=False, repr=False)
    _grids: tuple[BoolGrid, ...] | None = field(default=None, init=False, repr=False)

    @property
    def regions(self) -> frozenset[Region]:
        return GRID_REGIONS

    def apply(self, draft: Draft) -> None:
        drawing = draft.drawing
        if drawing is None:
            raise CommandRejectedError(
                "The drawdown follows from the threading and treadling. Choose Draft > Draw "
                "Cloth to draw it."
            )
        cells = [(int(r), int(c)) for r, c in self.cells]
        for r, c in cells:
            _check_cell(drawing, r, c)
        self._grids = _grids(draft)
        self._old = {}
        for r, c in cells:
            self._old.setdefault((r, c), bool(drawing[r, c]))
        for r, c in cells:
            drawing[r, c] = self.value
        _set_grids(draft, rederive(draft))

    def revert(self, draft: Draft) -> None:
        assert draft.drawing is not None, "revert outside draw cloth mode"
        assert self._grids is not None, "revert before apply"
        for (r, c), old in self._old.items():
            draft.drawing[r, c] = old
        draft.threading, draft.tieup, draft.treadling, draft.liftplan = (
            g.copy() for g in self._grids
        )

    def touched(self, draft: Draft) -> Touched:
        cells = list(self._old) or [(int(r), int(c)) for r, c in self.cells]
        return Touched(ends=frozenset(c for _, c in cells), picks=frozenset(r for r, _ in cells))

    def merge(self, other: Command) -> bool:
        if not (
            isinstance(other, PaintDrawing)
            and self.stroke is not None
            and other.stroke == self.stroke
            and other.value == self.value
        ):
            return False
        for cell, old in other._old.items():
            self._old.setdefault(cell, old)  # keep the value from before the stroke
        self.cells = [*self.cells, *other.cells]
        return True  # self._grids still holds the grids from before the stroke


def _grids(draft: Draft) -> tuple[BoolGrid, ...]:
    return tuple(g.copy() for g in (draft.threading, draft.tieup, draft.treadling, draft.liftplan))


def _set_grids(draft: Draft, source: Draft) -> None:
    draft.threading, draft.tieup, draft.treadling, draft.liftplan = _grids(source)


@dataclass
class StartDrawing(_Snapshot):
    """Draw cloth mode for this draft: its drawdown becomes the drawing and the grids are
    rebuilt from it (the UI confirms first when that renumbers them)."""

    label: str = "Draw cloth"

    def build(self, draft: Draft) -> Draft:
        if draft.drawing is not None:
            raise CommandRejectedError("The draft is already in draw cloth mode.")
        return start_drawing(draft)


@dataclass
class StopDrawing(_Snapshot):
    """Back to the thread editor: the grids stay and the drawdown follows them again."""

    label: str = "Edit threads"

    def build(self, draft: Draft) -> Draft:
        if draft.drawing is None:
            raise CommandRejectedError("The draft is not in draw cloth mode.")
        return stop_drawing(draft)
