"""The bridge contract (MOBILE-SPEC section 4, stage M1): one script, run on the desktop by
pytest (tests/test_bridge.py) and inside Pyodide by the web tests
(web/tests/pyodide/bridge.test.ts), on every draft fixture in tests/fixtures.

It needs only the standard library and thrums, so Pyodide can run it unchanged. Its
result is plain JSON of hashes and small values; the two runs must give the same result.

    python tests/bridge_contract.py contract FIXTURES_DIR   print the contract result
    python tests/bridge_contract.py canonical FILE...       print each draft's canonical hash
    python tests/bridge_contract.py save FIXTURES_DIR OUT   save every fixture as .thrums and
                                                            .wif through the bridge into OUT
"""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path
from typing import Any

from thrums import bridge
from thrums.io.native import dumps, loads
from thrums.io.wif import loads_wif

LAYOUTS: list[Any] = [
    "american",
    "european",
    {
        "threading_above": False,
        "end1_right": False,
        "picks_top_down": True,
        "filled_means": "rising",
    },
]
GRIDS = ("threading", "tieup", "treadling", "liftplan", "drawdown")


def sha(data: bytes) -> str:
    return hashlib.sha256(bytes(data)).hexdigest()


def fixture_files(fixtures: Path) -> list[tuple[str, bytes]]:
    """Every draft fixture as (file name, contents). The drawdown fixtures (*.json) hold a
    .thrums draft under "draft", so they are opened as .thrums files."""
    files: list[tuple[str, bytes]] = []
    for path in sorted(fixtures.glob("*.json")):
        draft = json.loads(path.read_text(encoding="utf-8"))["draft"]
        files.append((f"{path.stem}.thrums", json.dumps(draft).encode("utf-8")))
    for path in sorted([*fixtures.rglob("*.thrums"), *fixtures.rglob("*.wif")]):
        files.append((path.relative_to(fixtures).as_posix(), path.read_bytes()))
    return files


def canonical(name: str, data: bytes) -> str:
    """A hash of the draft a file holds, as Thrums writes it (independent of the bridge)."""
    if name.lower().endswith(".wif"):
        draft, _ = loads_wif(bytes(data))
    else:
        draft = loads(bytes(data).decode("utf-8"))
    return sha(dumps(draft).encode("utf-8"))


def _ok(result: dict[str, Any]) -> dict[str, Any]:
    if not result["ok"]:
        raise AssertionError(result["error"])
    return result


def _view_digest(doc_id: str, layout: Any) -> dict[str, Any]:
    v = _ok(bridge.view(doc_id, layout))
    out: dict[str, Any] = {"layout": v["layout"], "violations": v["violations"]}
    for name in GRIDS:
        grid = v[name]
        out[name] = None if grid is None else [grid["rows"], grid["cols"], sha(grid["cells"])]
    out["colors"] = [v["warp_colors"], v["weft_colors"], v["palette"]]
    return out


def file_contract(name: str, data: bytes) -> dict[str, Any]:
    opened = _ok(bridge.open_bytes(data, name.rsplit("/", 1)[-1]))
    doc_id = opened["doc_id"]
    out: dict[str, Any] = {"summary": {**opened["summary"], "doc_id": None}}
    out["views"] = [_view_digest(doc_id, layout) for layout in LAYOUTS]
    saved = _ok(bridge.save_bytes(doc_id, "thrums"))["data"]
    wif = _ok(bridge.save_bytes(doc_id, "wif"))["data"]
    out["saved"] = {"thrums": sha(saved), "wif": sha(wif)}
    # Saved and opened again, the draft is the same.
    out["round_trip"] = canonical("x.thrums", saved) == canonical(name, data)
    bridge.close(doc_id)
    return out


# Edits for a new draft: (command, expected to be applied).
def _edits(shafts: int, treadles: int, liftplan: bool) -> list[tuple[dict[str, Any], bool]]:
    side = "liftplan" if liftplan else "treadling"
    edits: list[tuple[dict[str, Any], bool]] = [
        ({"type": "set_threading_shaft", "end": e, "shaft": e % shafts, "stroke": 1}, True)
        for e in range(8)
    ]
    edits.append(({"type": "end_stroke"}, True))
    if not liftplan:
        edits += [
            (
                {
                    "type": "set_cell",
                    "quadrant": "tieup",
                    "row": t,
                    "col": t % shafts,
                    "value": True,
                },
                True,
            )
            for t in range(min(treadles, shafts))
        ]
    cols = treadles if not liftplan else shafts
    cells = [[p, p % cols] for p in range(6)]
    edits += [
        (
            {"type": "paint_cells", "quadrant": side, "cells": cells, "value": True, "stroke": 2},
            True,
        ),
        ({"type": "end_stroke"}, True),
        ({"type": "set_warp_color", "indices": [0, 2, 4], "color": 1}, True),
        ({"type": "set_weft_color", "indices": [1, 3], "color": [1, 0]}, True),
        # Refused: outside the grid, and a palette color that does not exist.
        ({"type": "set_cell", "quadrant": side, "row": 99, "col": 0, "value": True}, False),
        ({"type": "set_warp_color", "indices": [0], "color": 99}, False),
    ]
    return edits


def editing_contract(preset_id: str) -> dict[str, Any]:
    made = _ok(bridge.new_draft(preset_id, 10, 8))["summary"]
    doc_id = made["doc_id"]
    liftplan = made["control_mode"] == "liftplan"
    steps = []
    for command, expected in _edits(made["num_shafts"], made["num_treadles"], liftplan):
        result = _ok(bridge.execute(doc_id, command))
        if result["applied"] is not expected:
            raise AssertionError(f"{preset_id}: {command} applied={result['applied']}")
        steps.append([result["applied"], result["changed_region"], len(result["refused"])])
    edited = _view_digest(doc_id, "american")
    undos = [_ok(bridge.undo(doc_id))["changed_region"] for _ in range(3)]
    after_undo = _view_digest(doc_id, "american")
    redos = [_ok(bridge.redo(doc_id))["changed_region"] for _ in range(3)]
    after_redo = _view_digest(doc_id, "american")
    if after_redo != edited:
        raise AssertionError(f"{preset_id}: undo then redo did not give the edited draft back")
    saved = _ok(bridge.save_bytes(doc_id, "thrums"))["data"]
    bridge.close(doc_id)
    return {
        "steps": steps,
        "edited": edited,
        "undos": undos,
        "after_undo": after_undo,
        "redos": redos,
        "saved": canonical("x.thrums", saved),
    }


def run(fixtures: Path) -> dict[str, Any]:
    presets = _ok(bridge.presets())["presets"]
    return {
        "files": {name: file_contract(name, data) for name, data in fixture_files(fixtures)},
        "editing": {p["id"]: editing_contract(p["id"]) for p in presets},
        "presets": presets,
        "yarns": sha(json.dumps(_ok(bridge.yarns())["yarns"], sort_keys=True).encode("utf-8")),
        "errors": [
            bridge.open_bytes(b"{", "broken.thrums")["error"],
            bridge.open_bytes(b"", "empty.thrums")["error"],
            bridge.open_bytes(b"x", "picture.png")["error"],
            bridge.view("no-such-id")["error"],
            bridge.new_draft("no-such-loom", 4, 4)["error"],
        ],
    }


def save_all(fixtures: Path, out: Path) -> list[str]:
    """Save every fixture through the bridge, as .thrums and as .wif, into ``out``.
    Returns the file names written (the fixture's path with "/" as "__")."""
    out.mkdir(parents=True, exist_ok=True)
    written = []
    for name, data in fixture_files(fixtures):
        doc_id = _ok(bridge.open_bytes(data, name.rsplit("/", 1)[-1]))["doc_id"]
        stem = name.replace("/", "__").rsplit(".", 1)[0]
        for fmt in ("thrums", "wif"):
            saved = _ok(bridge.save_bytes(doc_id, fmt))
            target = out / f"{stem}{saved['extension']}"
            target.write_bytes(saved["data"])
            written.append(target.name)
        bridge.close(doc_id)
    return written


def main(argv: list[str]) -> int:
    if argv[:1] == ["contract"]:
        print(json.dumps(run(Path(argv[1])), sort_keys=True))
        return 0
    if argv[:1] == ["save"]:
        print(json.dumps(save_all(Path(argv[1]), Path(argv[2]))))
        return 0
    if argv[:1] == ["canonical"]:
        print(json.dumps([canonical(p, Path(p).read_bytes()) for p in argv[1:]]))
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
