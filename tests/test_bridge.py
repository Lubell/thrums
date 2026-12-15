"""thrums/bridge.py, the web app's way into Thrums (MOBILE-SPEC section 4, stage M1).

The bridge is checked here against the core directly; tests/bridge_contract.py, which
web/tests/pyodide/bridge.test.ts also runs inside Pyodide, must give the same answers in
both places.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from tests import bridge_contract
from tests.helpers import DRAWDOWN_FIXTURES, FIXTURES_DIR, load_fixture
from thrums import bridge
from thrums.core.analysis import find_repeat
from thrums.core.drawdown import compute_drawdown
from thrums.core.model import BoolGrid, ControlMode
from thrums.io.native import dumps, loads
from thrums.io.wif import loads_wif

FILES = bridge_contract.fixture_files(FIXTURES_DIR)
PRESET = "generic/counterbalance-4s-6t"


def ok(result: dict[str, Any]) -> dict[str, Any]:
    assert result["ok"], result
    return result


def grid(view: dict[str, Any], name: str) -> BoolGrid:
    g = view[name]
    cells = np.frombuffer(g["cells"], dtype=np.uint8).reshape(g["rows"], g["cols"])
    assert set(np.unique(cells)) <= {0, 1}
    return cells.astype(bool)


def opened(name: str, data: bytes) -> str:
    doc_id: str = ok(bridge.open_bytes(data, name))["doc_id"]
    return doc_id


def core_draft(name: str, data: bytes) -> Any:
    return loads_wif(data)[0] if name.endswith(".wif") else loads(data.decode("utf-8"))


@pytest.mark.parametrize(("name", "data"), FILES, ids=[n for n, _ in FILES])
def test_views_lay_out_the_core_grids(name: str, data: bytes) -> None:
    draft = core_draft(name, data)
    dd = compute_drawdown(draft)
    doc = opened(name, data)
    american = ok(bridge.view(doc, "american"))
    european = ok(bridge.view(doc, "european"))
    plain = ok(bridge.view(doc, bridge_contract.LAYOUTS[2]))
    # American: end 1 at the right, pick 1 at the top, shaft 1 at the bottom of the threading.
    assert np.array_equal(grid(american, "drawdown"), dd[:, ::-1])
    assert np.array_equal(grid(american, "threading"), draft.threading.T[::-1, ::-1])
    # European: end 1 at the right, pick 1 at the bottom, shaft 1 at the top.
    assert np.array_equal(grid(european, "drawdown"), dd[::-1, ::-1])
    assert np.array_equal(grid(european, "threading"), draft.threading.T[:, ::-1])
    # End 1 at the left, pick 1 at the top: the stored order.
    assert np.array_equal(grid(plain, "drawdown"), dd)
    assert american["layout"]["end_order"] == list(range(draft.num_ends))[::-1]
    assert european["layout"]["pick_order"] == list(range(draft.num_picks))[::-1]
    treadle = draft.control_mode is ControlMode.TREADLE
    assert (american["tieup"] is None) is not treadle
    assert (american["liftplan"] is None) is treadle
    bridge.close(doc)


@pytest.mark.parametrize("name", DRAWDOWN_FIXTURES)
def test_drawdowns_match_the_reference_fixtures(name: str) -> None:
    fixture = load_fixture(name)
    doc = opened(f"{name}.thrums", json.dumps(fixture.data).encode())
    plain = ok(bridge.view(doc, bridge_contract.LAYOUTS[2]))
    assert np.array_equal(grid(plain, "drawdown"), fixture.expected)


def test_the_tieup_uses_the_layouts_notation() -> None:
    name, data = next(f for f in FILES if f[0] == "twill_2_2_sinking.thrums")
    draft = core_draft(name, data)
    doc = opened(name, data)
    american = ok(bridge.view(doc, "american"))  # filled = rises, on a sinking loom
    european = ok(bridge.view(doc, "european"))  # filled = sinks
    assert american["layout"]["notation_differs"] is True
    assert european["layout"]["notation_differs"] is False
    assert np.array_equal(grid(american, "tieup"), ~draft.tieup.T[::-1])
    assert np.array_equal(grid(european, "tieup"), draft.tieup.T)


@pytest.mark.parametrize(("name", "data"), FILES, ids=[n for n, _ in FILES])
def test_saving_and_opening_again_keeps_the_draft(name: str, data: bytes) -> None:
    doc = opened(name, data)
    saved = ok(bridge.save_bytes(doc, "thrums"))
    assert saved["extension"] == ".thrums"
    assert dumps(loads(saved["data"].decode())) == dumps(core_draft(name, data))
    wif = ok(bridge.save_bytes(doc, "wif"))["data"]
    assert dumps(loads_wif(wif)[0]) == dumps(loads_wif(wif)[0])  # readable
    assert wif.startswith(b"[WIF]")


def test_edits_go_through_commands_with_undo_and_strokes() -> None:
    doc = ok(bridge.new_draft(PRESET, 8, 6))["doc_id"]
    first = ok(bridge.execute(doc, {"type": "set_threading_shaft", "end": 0, "shaft": 2}))
    assert first["applied"]
    assert first["changed_region"] == {
        "regions": ["drawdown", "threading"],
        "ends": [0],
        "picks": [],
    }
    assert first["summary"]["can_undo"]
    assert first["summary"]["dirty"]
    # One stroke (two requests with the same stroke id) is one undo step.
    for picks in ([[0, 0], [1, 0]], [[2, 0]]):
        paint = {"type": "paint_cells", "quadrant": "treadling", "cells": picks, "value": True}
        assert ok(bridge.execute(doc, {**paint, "stroke": 7}))["applied"]
    assert ok(bridge.execute(doc, {"type": "end_stroke"}))["applied"]
    undone = ok(bridge.undo(doc))
    assert undone["done"]
    assert undone["changed_region"]["picks"] == [0, 1, 2]
    assert not grid(ok(bridge.view(doc, "american")), "treadling").any()
    assert ok(bridge.redo(doc))["changed_region"]["picks"] == [0, 1, 2]
    assert grid(ok(bridge.view(doc, "american")), "treadling")[:3, 0].all()
    ok(bridge.undo(doc))
    ok(bridge.undo(doc))
    nothing = ok(bridge.undo(doc))
    assert nothing["done"] is False
    assert nothing["summary"]["can_undo"] is False


def test_refused_changes_leave_the_draft_as_it_was() -> None:
    doc = ok(bridge.new_draft(PRESET, 4, 4))["doc_id"]
    before = ok(bridge.save_bytes(doc, "thrums"))["data"]
    for command, reason in [
        (
            {"type": "set_cell", "quadrant": "liftplan", "row": 0, "col": 0, "value": True},
            "uses treadling",
        ),
        ({"type": "set_cell", "quadrant": "tieup", "row": 9, "col": 0, "value": True}, "outside"),
        ({"type": "set_warp_color", "indices": [0], "color": 9}, "palette color 9"),
        ({"type": "set_threading_shaft", "end": 0, "shaft": 40}, "shaft 41 does not exist"),
    ]:
        result = ok(bridge.execute(doc, command))
        assert result["applied"] is False
        assert reason in result["refused"][0]["message"]
        assert result["refused"][0]["severity"] == "hard"
        assert result["changed_region"]["regions"] == []
    assert ok(bridge.save_bytes(doc, "thrums"))["data"] == before
    assert ok(bridge.summary(doc))["summary"]["can_undo"] is False


@pytest.mark.parametrize(
    ("call", "code"),
    [
        (lambda: bridge.open_bytes(b"{", "a.thrums"), "unreadable"),
        (lambda: bridge.open_bytes(b"\xff\xfe", "a.thrums"), "unreadable"),
        (lambda: bridge.open_bytes(b"x", "a.png"), "unknown_type"),
        (
            lambda: bridge.open_bytes(b'{"format": "thrums", "version": 99}', "a.thrums"),
            "newer_version",
        ),
        (lambda: bridge.view("nope"), "no_such_draft"),
        (lambda: bridge.new_draft("nope", 4, 4), "no_such_loom"),
        (lambda: bridge.new_draft(PRESET, 0, 4), "bad_size"),
        (lambda: bridge.new_draft(PRESET, 4, 4001), "bad_size"),
        (
            lambda: bridge.execute(bridge.new_draft(PRESET, 2, 2)["doc_id"], {"type": "x"}),
            "unknown_command",
        ),
        (
            lambda: bridge.execute(bridge.new_draft(PRESET, 2, 2)["doc_id"], {"type": "set_cell"}),
            "bad_command",
        ),
        (
            lambda: bridge.save_bytes(bridge.new_draft(PRESET, 2, 2)["doc_id"], "pdf"),
            "bad_format",
        ),
        (
            lambda: bridge.view(bridge.new_draft(PRESET, 2, 2)["doc_id"], "sideways"),
            "bad_layout",
        ),
    ],
)
def test_errors_are_plain_and_never_tracebacks(call: Any, code: str) -> None:
    result = call()
    assert result["ok"] is False
    assert result["error"]["code"] == code
    message = result["error"]["message"]
    assert message
    assert "Traceback" not in message
    assert "\n" not in message


def test_an_unexpected_failure_is_reported_plainly(monkeypatch: pytest.MonkeyPatch) -> None:
    def broken(*_args: object) -> None:
        raise RuntimeError("boom")

    monkeypatch.setattr(bridge, "load_presets", broken)
    result = bridge.presets()
    assert result == {
        "ok": False,
        "error": {
            "code": "internal",
            "message": "Something went wrong inside Thrums. Nothing was changed.",
        },
    }


def test_results_are_plain_data() -> None:
    def plain(value: Any) -> bool:
        if isinstance(value, dict):
            return all(isinstance(k, str) and plain(v) for k, v in value.items())
        if isinstance(value, list):
            return all(plain(v) for v in value)
        return value is None or isinstance(value, str | int | float | bool | bytes)

    doc = ok(bridge.new_draft(PRESET, 3, 3))["doc_id"]
    for result in (
        bridge.presets(),
        bridge.yarns(),
        bridge.view(doc, "european"),
        bridge.execute(doc, {"type": "set_threading_shaft", "end": 0, "shaft": 0}),
        bridge.undo(doc),
        bridge.save_bytes(doc, "wif"),
        bridge.validate(doc),
    ):
        assert plain(result), result


def test_the_contract_runs_on_every_fixture(tmp_path: Path) -> None:
    result = bridge_contract.run(FIXTURES_DIR)
    assert len(result["files"]) == len(FILES) >= 12
    assert all(f["round_trip"] for f in result["files"].values())
    assert len(result["editing"]) == len(result["presets"]) > 0
    json.dumps(result)  # plain JSON, so the Pyodide run can be compared with it


def test_views_carry_the_repeat() -> None:
    name, data = next(f for f in FILES if f[0] == "plain_weave.thrums")
    draft = core_draft(name, data)
    repeat = ok(bridge.view(opened(name, data), "american"))["repeat"]
    expected = find_repeat(draft)
    assert repeat == {
        "ends": expected.ends,
        "picks": expected.picks,
        "threading_ends": expected.threading_ends,
        "treadling_picks": expected.treadling_picks,
        "woven_ends": expected.woven_ends,
        "woven_picks": expected.woven_picks,
        "repeats": expected.repeats,
    }
    assert repeat["repeats"] is True
    assert repeat["ends"] == 2
    assert repeat["woven_ends"] == 4
