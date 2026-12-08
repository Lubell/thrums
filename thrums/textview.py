"""Plain-text rendering of drafts for the CLI (``thrums show``).

Layout (tie-up top right, the default orientation):

    threading   | tie-up            (shaft rows, highest shaft on top)
    drawdown    | treadling         (pick rows, pick 1 on top)

End 1 is the leftmost column. In LIFTPLAN mode the liftplan replaces the
treadling and there is no tie-up.
"""

from __future__ import annotations

from enum import Enum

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
    loom = draft.loom
    parts = [loom.name or loom.loom_type.value.replace("_", " ").lower()]
    parts.append(f"{loom.num_shafts} shafts")
    if loom.control_mode is ControlMode.TREADLE:
        parts.append(f"{loom.num_treadles} treadles")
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
