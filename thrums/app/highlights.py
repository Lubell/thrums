"""Which cells the canvas marks for soft warnings (SPEC 6.3, DECISIONS 2026-12-09).

Qt-free: turns violations into highlights the renderer draws as a wash plus
hatching. Informational rules and whole-draft issues are listed in the
warnings panel only. Ends that are not threaded yet and picks that select
nothing yet are not highlighted, so a new or half-drafted draft is not
covered in warnings; the panel lists them in one "not drafted yet" note.
Validation already leaves them out of the interlacing rules; the filters
below also drop stale indices.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

from thrums.core.model import ControlMode, Draft, Quadrant
from thrums.core.validate import INFORMATIONAL_RULES, Severity, Violation


@dataclass(frozen=True)
class Highlight:
    """Rows and/or columns of one quadrant's data grid (as in ``validate.Location``).

    Only ``rows``: whole rows. Only ``cols``: whole columns. Both: just those cells.
    """

    quadrant: Quadrant
    rows: tuple[int, ...] = ()
    cols: tuple[int, ...] = ()
    rule: str = ""


def _selected(draft: Draft, pick: int) -> bool:
    grid = draft.treadling if draft.control_mode is ControlMode.TREADLE else draft.liftplan
    return bool(grid[pick].any())


def highlight_for(draft: Draft, v: Violation) -> Highlight | None:
    """The highlight for one violation, or None if it is not drawn on the canvas."""
    loc = v.location
    if v.severity is not Severity.SOFT or v.rule in INFORMATIONAL_RULES or loc.quadrant is None:
        return None
    rows, cols = loc.rows, loc.cols
    if v.rule == "end_never_interlaces":
        if not any(_selected(draft, p) for p in range(draft.num_picks)):
            return None  # no picks drafted yet: every end trivially fails to interlace
        cols = tuple(e for e in cols if e < draft.num_ends and draft.threading[e].any())
    elif v.rule == "pick_no_interlace":
        rows = tuple(p for p in rows if p < draft.num_picks and _selected(draft, p))
    if not rows and not cols:
        return None
    return Highlight(loc.quadrant, rows, cols, v.rule)


def highlights(draft: Draft, violations: Iterable[Violation]) -> list[Highlight]:
    return [h for v in violations if (h := highlight_for(draft, v)) is not None]
