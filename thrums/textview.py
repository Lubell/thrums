"""Plain-text rendering of drafts for the CLI (``thrums show``).

Layout (tie-up top right, the default orientation):

    threading   | tie-up            (shaft rows, highest shaft on top)
    drawdown    | treadling         (pick rows, pick 1 on top)

End 1 is the leftmost column. In LIFTPLAN mode the liftplan replaces the
treadling and there is no tie-up.
"""

from __future__ import annotations

import re
from enum import Enum

from thrums.convention import Convention
from thrums.core.drawdown import compute_drawdown
from thrums.core.model import BoolGrid, ControlMode, Draft, ShedType

GUTTER = "  "


class TextMode(Enum):
    ASCII = "ascii"
    INK = "ink"


MARKS: dict[TextMode, tuple[str, str]] = {
    TextMode.ASCII: ("X", "."),
    TextMode.INK: ("█", "·"),  # full block, middle dot
}


def grid_lines(grid: BoolGrid, mode: TextMode = TextMode.ASCII) -> list[str]:
    """One string per row of ``grid``."""
    on, off = MARKS[mode]
    return ["".join(on if v else off for v in row) for row in grid]


def drawdown_lines(draft: Draft, mode: TextMode = TextMode.ASCII) -> list[str]:
    """The drawdown alone, one line per pick, pick 1 first."""
    return grid_lines(compute_drawdown(draft), mode)


def describe_loom(draft: Draft) -> str:
    """ "Generic jack loom, 4 shafts, 6 treadles, rising shed, treadling". Counts already
    in the loom's name are not repeated."""
    loom = draft.loom
    name = loom.name or loom.loom_type.value.replace("_", " ").lower()
    parts = [name]
    counts = [f"{loom.num_shafts} shafts"]
    if loom.control_mode is ControlMode.TREADLE:
        counts.append(f"{loom.num_treadles} treadles")
    parts += [c for c in counts if not re.search(rf"(?<!\d){c}\b", name, re.IGNORECASE)]
    parts.append("rising shed" if loom.shed_type is ShedType.RISING else "sinking shed")
    parts.append("treadling" if loom.control_mode is ControlMode.TREADLE else "liftplan")
    return ", ".join(parts)


def render_draft(draft: Draft, mode: TextMode = TextMode.ASCII) -> str:
    """All quadrants as text, with a short header."""
    treadle = draft.control_mode is ControlMode.TREADLE
    shafts, ends = draft.num_shafts, draft.num_ends
    label_w = len(str(max(shafts, draft.num_picks, 1)))
    left_w = max(ends, len("Threading"))

    # Top half: threading (shaft rows, highest first) and tie-up.
    threading_rows = grid_lines(draft.threading.T[::-1], mode)
    tieup_rows = grid_lines(draft.tieup.T[::-1], mode) if treadle else [""] * shafts

    # Bottom half: drawdown and treadling or liftplan.
    side = draft.treadling if treadle else draft.liftplan
    dd_rows = drawdown_lines(draft, mode)
    side_rows = grid_lines(side, mode)

    def line(label: str, left: str, right: str) -> str:
        return f"{label:>{label_w}}{GUTTER}{left:<{left_w}}{GUTTER}{right}".rstrip()

    out = [
        draft.meta.title or "Untitled draft",
        f"Loom: {describe_loom(draft)}",
        f"Size: {ends} ends x {draft.num_picks} picks",
        "",
        line("", "Threading", "Tie-up" if treadle else ""),
    ]
    for i, (thr, tie) in enumerate(zip(threading_rows, tieup_rows, strict=True)):
        out.append(line(str(shafts - i), thr, tie))
    out.append("")
    out.append(line("", "Drawdown", "Treadling" if treadle else "Liftplan"))
    for p, (dd, sd) in enumerate(zip(dd_rows, side_rows, strict=True)):
        out.append(line(str(p + 1), dd, sd))
    return "\n".join(out) + "\n"


def render_draft_in(draft: Draft, convention: Convention, mode: TextMode = TextMode.ASCII) -> str:
    """All quadrants as text, arranged in a drafting convention (as the canvas shows them).

    Shaft 1 and treadle 1 sit next to the drawdown. The tie-up and liftplan use
    the convention's notation: on a loom whose shed differs, the complement is shown.
    """
    treadle = draft.control_mode is ControlMode.TREADLE
    shafts, ends, picks = draft.num_shafts, draft.num_ends, draft.num_picks
    shed = draft.loom.shed_type
    label_w = len(str(max(shafts, picks, 1)))
    left_w = max(ends, len("Threading"))

    shaft_order = list(range(shafts))
    if convention.threading_above:
        shaft_order.reverse()  # shaft 1 at the bottom, next to the drawdown
    end_order = list(range(ends))
    if convention.end1_right:
        end_order.reverse()
    pick_order = list(range(picks))
    if not convention.picks_top_down:
        pick_order.reverse()

    threading = draft.threading.T[shaft_order][:, end_order]
    dd = compute_drawdown(draft)[pick_order][:, end_order]
    if treadle:
        tieup = convention.displayed_selection(draft.tieup.T, shed)[shaft_order]
        side = draft.treadling[pick_order]
    else:
        side = convention.displayed_selection(draft.liftplan, shed)[pick_order]

    def line(label: str, left: str, right: str) -> str:
        return f"{label:>{label_w}}{GUTTER}{left:<{left_w}}{GUTTER}{right}".rstrip()

    top = [line("", "Threading", "Tie-up" if treadle else "")]
    tieup_rows = grid_lines(tieup, mode) if treadle else [""] * shafts
    for s, thr, tie in zip(shaft_order, grid_lines(threading, mode), tieup_rows, strict=True):
        top.append(line(str(s + 1), thr, tie))
    bottom = [line("", "Drawdown", "Treadling" if treadle else "Liftplan")]
    for p, row, sd in zip(pick_order, grid_lines(dd, mode), grid_lines(side, mode), strict=True):
        bottom.append(line(str(p + 1), row, sd))

    notation = "rising" if convention.filled_means is ShedType.RISING else "sinking"
    out = [
        draft.meta.title or "Untitled draft",
        f"Loom: {describe_loom(draft)}",
        f"Size: {ends} ends x {picks} picks",
        f"Layout: {convention.name.value.lower()} (filled cells mean {notation} shafts)",
        "",
    ]
    blocks = [top, bottom] if convention.threading_above else [bottom, top]
    out += blocks[0] + [""] + blocks[1]
    return "\n".join(out) + "\n"
