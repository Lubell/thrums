"""Drafts for the screen snapshots and the comparison with desktop renders, made from
the drawdown fixtures in tests/fixtures (repeated, with color stripes), so they always
match the current file format. Run with the desktop's Python:

    python web/tests/e2e/make_drafts.py OUT_FOLDER
"""

from __future__ import annotations

import json
import sys
from collections.abc import Callable
from pathlib import Path

import numpy as np

from thrums.core.model import Color, Draft, PaletteEntry
from thrums.core.transforms import Axis, Span, repeat
from thrums.io.native import draft_from_dict, dumps

FIXTURES = Path(__file__).resolve().parents[3] / "tests" / "fixtures"

# Stripe colors (a dark blue, a rust and a cream), as in a simple two-block towel.
STRIPES = [Color(0x2F, 0x4A, 0x6D), Color(0xB5, 0x52, 0x2E), Color(0xEF, 0xE6, 0xD2)]


def fixture(name: str) -> Draft:
    data = json.loads((FIXTURES / f"{name}.json").read_text(encoding="utf-8"))
    return draft_from_dict(data["draft"])


def grow(draft: Draft, ends: int, picks: int) -> Draft:
    """Repeats the draft until it has at least ``ends`` ends and ``picks`` picks."""
    while draft.num_ends < ends:
        draft = repeat(draft, Axis.ENDS, Span(0, draft.num_ends), 1)
    while draft.num_picks < picks:
        draft = repeat(draft, Axis.PICKS, Span(0, draft.num_picks), 1)
    return draft


def striped(draft: Draft, warp: int, weft: int) -> Draft:
    draft.palette = [PaletteEntry(c) for c in STRIPES]
    dtype = draft.warp_colors.dtype
    draft.warp_colors = (np.arange(draft.num_ends) // warp % 2 * 1).astype(dtype)
    draft.weft_colors = (np.arange(draft.num_picks) // weft % 2 * 2).astype(dtype)
    return draft


DRAFTS: dict[str, Callable[[], Draft]] = {
    "Point twill": lambda: striped(grow(fixture("point_twill"), 40, 40), 8, 6),
    "Liftplan twill": lambda: striped(grow(fixture("twill_2_2_liftplan"), 32, 32), 4, 4),
    "Sinking twill": lambda: grow(fixture("twill_2_2_sinking"), 24, 24),
}


def main(out: Path) -> int:
    out.mkdir(parents=True, exist_ok=True)
    for title, make in DRAFTS.items():
        draft = make()
        draft.meta.title = title
        (out / f"{title}.thrums").write_text(dumps(draft), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(Path(sys.argv[1])))
