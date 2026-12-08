"""Writing the native format (stage 2 part; .bak and version protection come in stage 4)."""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest
from hypothesis import given

from tests.helpers import DRAWDOWN_FIXTURES, load_fixture
from tests.strategies import treadle_drafts
from thrums.core.convert import to_liftplan
from thrums.core.model import Draft
from thrums.io.native import draft_from_dict, dumps, load, save


@pytest.mark.parametrize("name", DRAWDOWN_FIXTURES)
def test_save_load_round_trip(name: str, tmp_path: Path) -> None:
    draft = load_fixture(name).draft
    path = tmp_path / f"{name}.thrums"
    save(draft, path)
    assert load(path) == draft


@given(treadle_drafts())
def test_dumps_round_trip(draft: Draft) -> None:
    assert draft_from_dict(json.loads(dumps(draft))) == draft
    lift = to_liftplan(draft)
    assert draft_from_dict(json.loads(dumps(lift))) == lift


def test_rows_are_one_line_each() -> None:
    text = dumps(load_fixture("twill_2_2").draft)
    assert "    [1, 2],\n" in text
    assert '"warp_colors": [0, 0, 0, 0]' in text


def test_atomic_save_leaves_no_temp_files(tmp_path: Path) -> None:
    path = tmp_path / "d.thrums"
    save(load_fixture("plain_weave").draft, path)
    save(load_fixture("twill_2_2").draft, path)
    assert os.listdir(tmp_path) == ["d.thrums"]


def test_failed_save_keeps_original(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    path = tmp_path / "d.thrums"
    save(load_fixture("plain_weave").draft, path)
    before = path.read_text(encoding="utf-8")

    def boom(src: str, dst: str) -> None:
        raise OSError("disk full")

    monkeypatch.setattr(os, "replace", boom)
    with pytest.raises(OSError, match="disk full"):
        save(load_fixture("twill_2_2").draft, path)
    assert path.read_text(encoding="utf-8") == before
    assert os.listdir(tmp_path) == ["d.thrums"]
