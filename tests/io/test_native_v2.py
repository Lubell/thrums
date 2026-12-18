"""File format version 2: yarns and cloth, and migrating version 1 files (SPEC 9)."""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

import pytest

from tests.helpers import DRAWDOWN_FIXTURES, FIXTURES_DIR, load_fixture
from thrums.core.model import PaletteEntry
from thrums.core.sett import Structure
from thrums.core.yarn import CountSystem, Fiber, Yarn, YarnCount, yarn_to_dict
from thrums.io import native
from thrums.io.base import DraftFormatError
from thrums.io.native import CURRENT_VERSION, draft_from_dict, draft_to_dict, dumps, migrate_1_to_2

YARN = Yarn(
    id="my-yarns/rust-cottolin",
    name="Rust cottolin",
    fiber=Fiber.BLEND,
    fiber_detail="60% cotton, 40% linen",
    count=YarnCount(CountSystem.COTTON, 22, 2),
    wpi=30.0,
    source="measured by me",
)


def _v1(name: str) -> dict[str, Any]:
    data: dict[str, Any] = copy.deepcopy(load_fixture(name).data)
    return data


def test_current_version_is_5() -> None:
    # Version 3 (stage 11) adds the drawing, version 4 (stage 15) the quantity plan,
    # version 5 (the Ravelry groundwork) yarn links, put-ups and weight classes; the
    # version 1 to 2 step is still the same.
    assert CURRENT_VERSION == 5
    assert native.MIGRATIONS[1] is migrate_1_to_2


@pytest.mark.parametrize("name", DRAWDOWN_FIXTURES)
def test_version_1_files_load_and_migrate(name: str) -> None:
    raw = json.loads((FIXTURES_DIR / f"{name}.json").read_text(encoding="utf-8"))["draft"]
    assert raw["version"] == 1
    draft = draft_from_dict(raw)
    assert draft == load_fixture(name).draft
    assert draft.yarns == {}
    assert (draft.sett_epcm, draft.ppcm, draft.structure) == (None, None, None)
    saved = json.loads(dumps(draft))
    assert saved["version"] == CURRENT_VERSION
    assert saved["cloth"] == {"sett_epcm": None, "ppcm": None, "structure": None}
    assert draft_from_dict(saved) == draft


def test_migration_adds_the_new_fields_and_clears_dangling_links() -> None:
    data = _v1("twill_2_2")
    data["palette"][0]["yarn_id"] = "generic/cotton-8-2-unmercerized"  # nothing to point at in v1
    before = copy.deepcopy(data)
    out = migrate_1_to_2(data)
    assert data == before  # the input is untouched
    assert out["version"] == 2
    assert out["yarns"] == {}
    assert out["cloth"] == {"sett_epcm": None, "ppcm": None, "structure": None}
    assert [e["yarn_id"] for e in out["palette"]] == [None, None]
    assert draft_from_dict(data).palette[0].yarn_id is None


def test_yarns_and_cloth_round_trip(tmp_path: Path) -> None:
    d = load_fixture("twill_2_2").draft
    d.yarns = {YARN.id: YARN}
    d.palette = [PaletteEntry(d.palette[0].color, YARN.id), d.palette[1]]
    d.sett_epcm, d.ppcm, d.structure = 9.5, 8.0, Structure.TWILL
    path = tmp_path / "d.thrums"
    native.save(d, path)
    text = path.read_text(encoding="utf-8")
    data = json.loads(text)
    assert data["cloth"] == {"sett_epcm": 9.5, "ppcm": 8.0, "structure": "TWILL"}
    assert data["yarns"][YARN.id]["name"] == "Rust cottolin"
    assert native.load(path) == d


def _v2() -> dict[str, Any]:
    d = load_fixture("twill_2_2").draft
    d.yarns = {YARN.id: YARN}
    d.palette = [PaletteEntry(d.palette[0].color, YARN.id), d.palette[1]]
    return draft_to_dict(d)


@pytest.mark.parametrize(
    ("change", "message"),
    [
        (
            lambda d: d["palette"][1].update(yarn_id="my-yarns/gone"),
            "palette color 2 refers to the yarn my-yarns/gone, which the file does not include",
        ),
        (lambda d: d.update(yarns=[]), "'yarns' must be an object"),
        (
            lambda d: d["yarns"][YARN.id].update(id="my-yarns/other"),
            "yarn my-yarns/rust-cottolin has the id my-yarns/other",
        ),
        (
            lambda d: d["yarns"][YARN.id].update(fiber="MOHAIR"),
            "yarn my-yarns/rust-cottolin: fiber: 'MOHAIR' is not one of",
        ),
        (
            lambda d: d["yarns"][YARN.id].update(source=None),
            "WPI and suggested setts need a source",
        ),
        (lambda d: d.update(cloth=3), "'cloth' must be an object"),
        (lambda d: d["cloth"].update(sett_epcm=0), "cloth sett_epcm must be greater than 0"),
        (lambda d: d["cloth"].update(ppcm="8"), "cloth ppcm must be a number"),
        (lambda d: d["cloth"].update(structure="TWEED"), "cloth structure must be one of PLAIN"),
    ],
)
def test_clear_errors(change: Any, message: str) -> None:
    data = _v2()
    change(data)
    with pytest.raises(DraftFormatError, match=message.replace("(", r"\(").replace(")", r"\)")):
        draft_from_dict(data)


def test_yarn_entries_match_the_library_format() -> None:
    assert _v2()["yarns"][YARN.id] == yarn_to_dict(YARN)
