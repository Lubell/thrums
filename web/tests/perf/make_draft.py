"""Writes the performance budgets' large draft (web/perf.config.json "largeDraft"): a
random draft with the given shafts, treadles, ends and picks, and warp and weft stripes in
a few colors. Run with the desktop's Python:

    python web/tests/perf/make_draft.py OUT.thrums
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

from thrums.core.loom import LoomProfile, LoomType
from thrums.core.model import Color, ControlMode, Draft, PaletteEntry, ShedType
from thrums.io.native import dumps

CONFIG = Path(__file__).resolve().parents[2] / "perf.config.json"


def large_draft() -> Draft:
    spec = json.loads(CONFIG.read_text(encoding="utf-8"))["largeDraft"]
    shafts, treadles, ends, picks = spec["shafts"], spec["treadles"], spec["ends"], spec["picks"]
    rng = np.random.default_rng(1)
    loom = LoomProfile(
        "perf",
        LoomType.CUSTOM,
        shafts,
        treadles,
        ControlMode.TREADLE,
        ShedType.RISING,
        max_treadles_per_pick=treadles,
    )
    draft = Draft.new(loom, ends, picks)
    draft.threading[np.arange(ends), rng.integers(0, shafts, ends)] = True
    draft.tieup[:] = rng.random((treadles, shafts)) < 0.5
    draft.treadling[np.arange(picks), rng.integers(0, treadles, picks)] = True
    colors = [
        Color(int(r), int(g), int(b)) for r, g, b in rng.integers(0, 256, (spec["colors"], 3))
    ]
    draft.palette = [PaletteEntry(c) for c in colors]
    draft.warp_colors = (np.arange(ends) // 8 % len(colors)).astype(draft.warp_colors.dtype)
    draft.weft_colors = (np.arange(picks) // 6 % len(colors)).astype(draft.weft_colors.dtype)
    draft.meta.title = "Large draft for the budgets"
    return draft


if __name__ == "__main__":
    Path(sys.argv[1]).write_text(dumps(large_draft()), encoding="utf-8")
