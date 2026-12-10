"""Stage 18: ``thrums blocks``."""

from __future__ import annotations

from pathlib import Path

import pytest

from tests.helpers import load_fixture
from thrums.cli import EXIT_ERROR, EXIT_OK, main
from thrums.io.native import load, save


def test_blocks_writes_the_full_draft(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    profile = tmp_path / "profile.thrums"
    save(load_fixture("twill_2_2").draft, profile)  # 4 blocks, threaded 1-2-3-4
    out = tmp_path / "full.thrums"
    args = ["blocks", str(profile), "--structure", "summer-and-winter", "-o", str(out)]
    assert main(args) == EXIT_OK
    captured = capsys.readouterr()
    assert f"Wrote {out}" in captured.out
    assert "4 ends and 4 picks of summer and winter" in captured.err
    full = load(out)
    assert full.loom.num_shafts == 6
    assert full.num_ends == 16
    assert main(args) == EXIT_ERROR  # will not overwrite
    assert "already exists" in capsys.readouterr().err
