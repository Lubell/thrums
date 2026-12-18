"""Stage 1 reader for the native format: valid fixtures load, bad files give clear errors."""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from tests.helpers import DRAWDOWN_FIXTURES, load_fixture
from thrums.io.native import DraftFormatError, draft_from_dict, indices_to_rows, load


@pytest.mark.parametrize("name", DRAWDOWN_FIXTURES)
def test_fixture_grids_decode_to_their_index_lists(name: str) -> None:
    """Files may list indices in any order; the encoder writes them ascending."""
    fx = load_fixture(name)
    d = fx.draft

    def canonical(rows: list[list[int]]) -> list[list[int]]:
        return [sorted(row) for row in rows]

    assert indices_to_rows(d.threading) == canonical(fx.data["threading"])
    if fx.data["liftplan"] is None:
        assert indices_to_rows(d.tieup) == canonical(fx.data["tieup"])
        assert indices_to_rows(d.treadling) == canonical(fx.data["treadling"])
    else:
        assert indices_to_rows(d.liftplan) == canonical(fx.data["liftplan"])
    assert d.meta.title == fx.data["meta"]["title"]


def test_load_from_disk(tmp_path: Path) -> None:
    fx = load_fixture("twill_2_2")
    path = tmp_path / "twill.thrums"
    path.write_text(json.dumps(fx.data), encoding="utf-8")
    assert load(path) == fx.draft


def _twill() -> dict[str, Any]:
    return copy.deepcopy(load_fixture("twill_2_2").data)


def _error(data: Any) -> str:
    with pytest.raises(DraftFormatError) as exc:
        draft_from_dict(data)
    return str(exc.value)


def test_shaft_out_of_range_message() -> None:
    data = _twill()
    data["threading"][2] = [40]
    assert _error(data) == "threading end 3 refers to shaft 40, but the loom has 4 shafts"


def test_treadle_out_of_range_message() -> None:
    data = _twill()
    data["treadling"][1] = [9]
    assert _error(data) == "treadling pick 2 refers to treadle 9, but the loom has 4 treadles"


def test_zero_index_is_rejected() -> None:
    data = _twill()
    data["tieup"][0] = [0]
    assert "tieup treadle 1 refers to shaft 0" in _error(data)


def test_wrong_row_count() -> None:
    data = _twill()
    data["threading"].pop()
    assert _error(data) == "'threading' has 3 rows, expected 4"


def test_not_a_thrums_file() -> None:
    assert "not a Thrums draft" in _error({"hello": 1})
    assert "not a Thrums draft" in _error([1, 2])


def test_future_version_rejected() -> None:
    data = _twill()
    data["version"] = 99
    assert _error(data) == (
        "this draft was written by a newer version of Thrums, and this version cannot open "
        "it. Update Thrums to open it."
    )


def test_bad_enum() -> None:
    data = _twill()
    data["loom"]["shed_type"] = "SIDEWAYS"
    assert "loom shed type must be one of RISING, SINKING" in _error(data)


def test_bad_loom_values() -> None:
    data = _twill()
    data["loom"]["num_shafts"] = 100
    assert "2 to 64 shafts" in _error(data)


def test_bad_palette_index() -> None:
    data = _twill()
    data["weft_colors"][0] = 7
    assert "weft_colors entry 1 refers to palette color 7" in _error(data)


def test_bad_palette_entry() -> None:
    data = _twill()
    data["palette"][1]["color"]["g"] = 300
    assert "palette color 1" in _error(data)


def test_non_integer_index() -> None:
    data = _twill()
    data["threading"][0] = ["1"]
    assert "must be a whole number" in _error(data)


def test_bool_is_not_an_index() -> None:
    data = _twill()
    data["threading"][0] = [True]
    assert "must be a whole number" in _error(data)


def test_missing_file(tmp_path: Path) -> None:
    with pytest.raises(DraftFormatError, match="file not found"):
        load(tmp_path / "nope.thrums")


def test_invalid_json_names_file_and_line(tmp_path: Path) -> None:
    path = tmp_path / "broken.thrums"
    path.write_text('{\n  "format": "thrums",\n  oops\n}', encoding="utf-8")
    with pytest.raises(
        DraftFormatError, match=r"broken\.thrums: the file is damaged and cannot be read \(line 3"
    ):
        load(path)


def test_semantic_error_names_file(tmp_path: Path) -> None:
    data = _twill()
    data["threading"][0] = [5]
    path = tmp_path / "bad.thrums"
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(DraftFormatError, match=r"bad\.thrums: threading end 1 refers to shaft 5"):
        load(path)


def test_indices_to_rows_handles_empty_and_multi() -> None:
    grid = np.array([[False, False, False], [True, False, True]])
    assert indices_to_rows(grid) == [[], [1, 3]]
