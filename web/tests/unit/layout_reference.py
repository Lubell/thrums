"""The desktop's layout of every drawdown fixture, in every drafting layout, with the
bridge's view of the same draft: web/tests/unit/layout.test.ts checks the web's layout
(src/render/layout.ts) against it. Run with the desktop's Python; prints JSON.
"""

from __future__ import annotations

import itertools
import json
import sys
from pathlib import Path
from typing import Any

from thrums import bridge
from thrums.convention import Convention
from thrums.core.model import ShedType
from thrums.io.native import draft_from_dict, dumps
from thrums.ui.layout import compute_layout

FIXTURES = Path(__file__).resolve().parents[3] / "tests" / "fixtures"


def conventions() -> list[tuple[Any, Convention]]:
    out: list[tuple[Any, Convention]] = []
    for above, right, top in itertools.product((True, False), repeat=3):
        conv = Convention(above, right, top, ShedType.RISING)
        out.append(
            (
                {
                    "threading_above": above,
                    "end1_right": right,
                    "picks_top_down": top,
                    "filled_means": "rising",
                },
                conv,
            )
        )
    return out


def plain(value: Any) -> Any:
    if isinstance(value, bytes):
        return list(value)
    if isinstance(value, dict):
        return {k: plain(v) for k, v in value.items()}
    if isinstance(value, list):
        return [plain(v) for v in value]
    return value


def main() -> int:
    cases = []
    for path in sorted(FIXTURES.glob("*.json")):
        draft = draft_from_dict(json.loads(path.read_text(encoding="utf-8"))["draft"])
        opened = bridge.open_bytes(dumps(draft).encode("utf-8"), f"{path.stem}.thrums")
        for name, conv in conventions():
            view = bridge.view(opened["doc_id"], name)
            layout = compute_layout(draft, conv)
            blocks = {
                area.value: {
                    "x": b.x,
                    "y": b.y,
                    "cols": b.cols,
                    "rows": b.rows,
                    "transposed": b.transposed,
                    "colData": [list(b.to_data(0, c)) for c in range(b.cols)],
                    "rowData": [list(b.to_data(r, 0)) for r in range(b.rows)],
                }
                for area, b in layout.blocks.items()
            }
            cases.append(
                {
                    "fixture": path.stem,
                    "convention": name,
                    "view": plain(view),
                    "layout": {"width": layout.width, "height": layout.height, "blocks": blocks},
                }
            )
    json.dump(cases, sys.stdout)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
