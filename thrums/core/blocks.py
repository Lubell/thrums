"""Block drafting (stage 18): expand a profile draft into a full draft.

The draft being edited is read as a profile: each shaft is a block, each end
of the threading one block square across, and each pick one square up. A
filled square in the profile's tie-up (or liftplan) weaves that block as
pattern on that pick; an empty one as background. Each square becomes one unit
of the chosen structure:

Summer and winter (Schacht Spindle Co., "Summer and Winter",
https://schachtspindle.com/blogs/archives/summer-and-winter): shafts 1 and 2
are shared, each block has its own pattern shaft (block A 1-3-2-3, block B
1-4-2-4). Tabby A raises 1-2, tabby B the pattern shafts; pattern treadle X1
raises shaft 1 with the pattern shafts, X2 shaft 2 with them. A square is
woven tabby A, X1, tabby B, X2.

Twill blocks (Handwoven, "Turned Twills Defined",
https://handwovenmagazine.com/turned-twills-defined/): "the pattern
interlacement is 1/3 twill and the background interlacement 3/1 twill", four
shafts for each block. Each block is threaded straight on its own four shafts
and each square is four picks of the twill.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

import numpy as np

from thrums.core.drawdown import selected_shafts
from thrums.core.loom import MAX_SHAFTS, LoomProfile, LoomType
from thrums.core.model import BoolGrid, ControlMode, Draft, ShedType

UNIT_SIZE = 4  # ends and picks per profile square, for both structures


class BlockStructure(Enum):
    SUMMER_AND_WINTER = "summer-and-winter"
    TWILL_BLOCKS = "twill-blocks"


BLOCK_LABELS = {
    BlockStructure.SUMMER_AND_WINTER: "summer and winter",
    BlockStructure.TWILL_BLOCKS: "twill blocks",
}

BLOCK_SOURCES = {
    BlockStructure.SUMMER_AND_WINTER: "Schacht Spindle Co., Summer and Winter",
    BlockStructure.TWILL_BLOCKS: "Handwoven, Turned Twills Defined",
}


class BlockError(ValueError):
    """The profile cannot be expanded (in words for the weaver)."""


def num_blocks(profile: Draft) -> int:
    """Blocks used: the highest threaded profile shaft (0 when nothing is threaded)."""
    used = np.flatnonzero(profile.threading.any(axis=0))
    return int(used[-1]) + 1 if used.size else 0


def shafts_needed(structure: BlockStructure, blocks: int) -> int:
    if structure is BlockStructure.SUMMER_AND_WINTER:
        return 2 + blocks
    return UNIT_SIZE * blocks


def _uses_one_treadle(profile: Draft) -> bool:
    return profile.control_mode is ControlMode.TREADLE and bool(
        (profile.treadling.sum(axis=1) <= 1).all()
    )


def treadles_needed(structure: BlockStructure, profile: Draft) -> int | None:
    """Treadles of the expanded draft, or None when it comes out as a liftplan."""
    if not _uses_one_treadle(profile):
        return None
    profile_treadles = int(profile.tieup.shape[0])
    if profile_treadles == 0:
        return None
    if structure is BlockStructure.SUMMER_AND_WINTER:
        return 2 + 2 * profile_treadles
    return UNIT_SIZE * profile_treadles


@dataclass(frozen=True)
class Expansion:
    draft: Draft
    blocks: int
    notes: tuple[str, ...]


def _unit_threading(structure: BlockStructure, block: int, shafts: int) -> BoolGrid:
    """The four ends of one block square: (4, shafts)."""
    out = np.zeros((UNIT_SIZE, shafts), dtype=np.bool_)
    if structure is BlockStructure.SUMMER_AND_WINTER:
        pattern = 2 + block
        for end, shaft in enumerate((0, pattern, 1, pattern)):
            out[end, shaft] = True
    else:
        for end in range(UNIT_SIZE):
            out[end, UNIT_SIZE * block + end] = True
    return out


def _unit_picks(structure: BlockStructure, pattern: BoolGrid, shafts: int) -> BoolGrid:
    """Shafts raised on the four picks of one square, from the blocks woven as pattern."""
    blocks = len(pattern)
    out = np.zeros((UNIT_SIZE, shafts), dtype=np.bool_)
    if structure is BlockStructure.SUMMER_AND_WINTER:
        pattern_shafts = 2 + np.flatnonzero(pattern)
        out[0, [0, 1]] = True  # tabby A
        out[1, 0] = True  # X1
        out[1, pattern_shafts] = True
        out[2, 2 : 2 + blocks] = True  # tabby B: every pattern shaft
        out[3, 1] = True  # X2
        out[3, pattern_shafts] = True
        return out
    for pick in range(UNIT_SIZE):
        for block in range(blocks):
            base = UNIT_SIZE * block
            # Pattern 1/3: one shaft up; background 3/1: three up. Both step one shaft a pick.
            up = (pick,) if pattern[block] else (pick, pick + 1, pick + 2)
            for s in up:
                out[pick, base + s % UNIT_SIZE] = True
    return out


def expand(profile: Draft, structure: BlockStructure) -> Expansion:
    """The full draft for ``profile`` woven in ``structure``.

    A treadled profile that uses one treadle a pick comes out treadled; anything
    else comes out as a liftplan. The loom is a custom rising-shed loom with
    exactly the shafts (and treadles) needed.
    """
    blocks = num_blocks(profile)
    if blocks == 0:
        raise BlockError("Thread the profile first: each shaft of the profile is one block.")
    shafts = shafts_needed(structure, blocks)
    label = BLOCK_LABELS[structure]
    if shafts > MAX_SHAFTS:
        raise BlockError(
            f"{blocks} blocks of {label} need {shafts} shafts; Thrums allows {MAX_SHAFTS}."
        )
    selected = selected_shafts(profile)[:, :blocks]  # (picks, blocks) woven as pattern
    drafted = (
        profile.treadling.any(axis=1)
        if profile.control_mode is ControlMode.TREADLE
        else profile.liftplan.any(axis=1)
    )
    treadles = treadles_needed(structure, profile)
    ends = profile.num_ends * UNIT_SIZE
    picks = profile.num_picks * UNIT_SIZE
    loom = LoomProfile(
        f"{label.capitalize()}, {shafts} shafts",
        LoomType.CUSTOM,
        shafts,
        treadles,
        ControlMode.TREADLE if treadles is not None else ControlMode.LIFTPLAN,
        ShedType.RISING,
    )
    out = Draft.new(loom, ends, picks)
    for end in range(profile.num_ends):
        row = np.flatnonzero(profile.threading[end])
        if row.size:
            out.threading[end * UNIT_SIZE : (end + 1) * UNIT_SIZE] = _unit_threading(
                structure, int(row[0]), shafts
            )
    if treadles is not None:
        # Full treadles for each profile treadle (the profile tie-up row is its pattern).
        if structure is BlockStructure.SUMMER_AND_WINTER:
            tabby = _unit_picks(structure, np.zeros(blocks, np.bool_), shafts)
            out.tieup[0] = tabby[0]
            out.tieup[1] = tabby[2]
            for t in range(profile.tieup.shape[0]):
                unit = _unit_picks(structure, profile.tieup[t, :blocks], shafts)
                out.tieup[2 + 2 * t] = unit[1]
                out.tieup[3 + 2 * t] = unit[3]
        else:
            for t in range(profile.tieup.shape[0]):
                unit = _unit_picks(structure, profile.tieup[t, :blocks], shafts)
                out.tieup[UNIT_SIZE * t : UNIT_SIZE * (t + 1)] = unit
        for pick in range(profile.num_picks):
            row = np.flatnonzero(profile.treadling[pick])
            if not row.size:
                continue
            t = int(row[0])
            base = pick * UNIT_SIZE
            if structure is BlockStructure.SUMMER_AND_WINTER:
                order: tuple[int, ...] = (0, 2 + 2 * t, 1, 3 + 2 * t)
            else:
                order = tuple(UNIT_SIZE * t + i for i in range(UNIT_SIZE))
            for i, treadle in enumerate(order):
                out.treadling[base + i, treadle] = True
    else:
        for pick in range(profile.num_picks):
            if drafted[pick]:
                out.liftplan[pick * UNIT_SIZE : (pick + 1) * UNIT_SIZE] = _unit_picks(
                    structure, selected[pick], shafts
                )
    out.palette = list(profile.palette)
    out.warp_colors = np.repeat(profile.warp_colors, UNIT_SIZE)
    out.weft_colors = np.repeat(profile.weft_colors, UNIT_SIZE)
    title = profile.meta.title or "Untitled"
    out.meta.title = f"{title} in {label}"
    out.yarns = dict(profile.yarns)
    notes = [
        f"Each profile square became {UNIT_SIZE} ends and {UNIT_SIZE} picks of {label} "
        f"({BLOCK_SOURCES[structure]}), on {shafts} shafts.",
    ]
    if profile.loom.shed_type is ShedType.SINKING:
        notes.append(
            "The profile's filled squares are read as pattern, whatever its shed type; "
            "the full draft is for a rising shed."
        )
    if treadles is None:
        notes.append("The full draft uses a liftplan.")
    if structure is BlockStructure.SUMMER_AND_WINTER:
        notes.append("Tabby picks keep the profile's weft colors; recolor them as you like.")
    return Expansion(out, blocks, tuple(notes))
