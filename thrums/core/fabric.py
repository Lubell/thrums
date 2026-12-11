"""Fabric simulation (stage 17): how much of each thread's space its yarn fills.

A thread's cover is its yarn's diameter divided by the spacing of the threads:
the warp is spaced by the sett, the weft by the picks per cm. The diameter is
1 / WPI when the weaver measured the yarn, else Ashenhurst's threads per inch
from its count (``core/sett.py``). Cover 1 means the threads touch; less shows
gaps between them. Threads whose yarn size or spacing is unknown get
``DEFAULT_COVER`` and are marked unsized: beneath another thread they fill their
whole space, so with nothing known the picture matches the thread drawdown.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

from thrums.core.model import Draft
from thrums.core.sett import threads_per_inch
from thrums.core.units import CM_PER_INCH
from thrums.core.yarn import Yarn

DEFAULT_COVER = 0.84  # the thread drawdown's thread width, when the real size is unknown
MIN_COVER = 0.15  # thinner threads would vanish on screen


@dataclass(frozen=True)
class FabricCover:
    warp: NDArray[np.float32]  # (num_ends,), 0 to 1
    weft: NDArray[np.float32]  # (num_picks,)
    notes: tuple[str, ...]  # what is guessed, in words
    warp_sized: NDArray[np.bool_]  # (num_ends,): False where the width is a guess
    weft_sized: NDArray[np.bool_]  # (num_picks,)

    @property
    def known(self) -> bool:
        return not self.notes


def yarn_diameter_cm(yarn: Yarn) -> float | None:
    """From measured WPI, else from the count by Ashenhurst's rule; None if neither."""
    if yarn.wpi:
        return CM_PER_INCH / yarn.wpi
    tpi = threads_per_inch(yarn)
    return CM_PER_INCH / tpi if tpi else None


def thread_cover(draft: Draft) -> FabricCover:
    """Cover for every end and pick, and notes on what had to be guessed."""
    sizes: list[float] = []
    for entry in draft.palette:
        yarn = draft.yarns.get(entry.yarn_id) if entry.yarn_id else None
        size = yarn_diameter_cm(yarn) if yarn else None
        sizes.append(np.nan if size is None else size)
    diameters = np.array(sizes, dtype=np.float64)
    notes: list[str] = []

    def side(
        colors: NDArray[np.intp], per_cm: float | None, what: str, density: str
    ) -> tuple[NDArray[np.float32], NDArray[np.bool_]]:
        out = np.full(len(colors), DEFAULT_COVER, dtype=np.float32)
        sized = np.zeros(len(colors), dtype=np.bool_)
        if len(colors) == 0:
            return out, sized
        if per_cm is None:
            notes.append(f"Set the {density} in the Cloth section to see the {what} spacing.")
            return out, sized
        d = diameters[colors]
        sized = ~np.isnan(d)
        out[sized] = np.clip(d[sized] * per_cm, MIN_COVER, 1.0)
        unknown = int((~sized).sum())
        if unknown:
            notes.append(
                f"{unknown} {what} {'thread has' if unknown == 1 else 'threads have'} no yarn "
                "with a WPI or a count Thrums can size, so they are drawn at a usual width."
            )
        return out, sized

    warp, warp_sized = side(draft.warp_colors, draft.sett_epcm, "warp", "sett")
    weft, weft_sized = side(draft.weft_colors, draft.ppcm, "weft", "picks per cm")
    return FabricCover(warp, weft, tuple(notes), warp_sized, weft_sized)


def cover_text(cover: FabricCover) -> str:
    """One line for the status bar: what the simulation is based on."""
    if cover.known:
        return "Fabric simulation: threads drawn at their yarns' sizes for the sett."
    return "Fabric simulation: " + " ".join(cover.notes)
