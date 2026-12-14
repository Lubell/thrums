"""``thrums show`` and the text view."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from tests.helpers import DRAWDOWN_FIXTURES, load_fixture
from thrums import cli
from thrums.textview import TextMode, drawdown_lines, render_draft


def _write(tmp_path: Path, name: str) -> Path:
    path = tmp_path / f"{name}.thrums"
    path.write_text(json.dumps(load_fixture(name).data), encoding="utf-8")
    return path


TWILL_SHOW = """\
2/2 twill
Loom: Generic 4-shaft jack, 4 shafts, 4 treadles, rising shed, treadling
Size: 4 ends x 4 picks

   Threading  Tie-up
4  ...X       ..XX
3  ..X.       .XX.
2  .X..       XX..
1  X...       X..X

   Drawdown   Treadling
1  XX..       X...
2  .XX.       .X..
3  ..XX       ..X.
4  X..X       ...X
"""


def test_show_twill_exact(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["show", str(_write(tmp_path, "twill_2_2"))]) == 0
    assert capsys.readouterr().out == TWILL_SHOW


def test_show_liftplan(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["show", str(_write(tmp_path, "twill_2_2_liftplan"))]) == 0
    out = capsys.readouterr().out
    assert "Liftplan" in out
    assert "Tie-up" not in out
    assert "1  XX..       XX.." in out


def test_show_ink_mode(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["show", "--mode", "ink", str(_write(tmp_path, "plain_weave"))]) == 0
    out = capsys.readouterr().out
    assert "█·█·" in out
    assert "X" not in out.split("\n", 4)[-1]


@pytest.mark.parametrize("name", DRAWDOWN_FIXTURES)
def test_show_prints_expected_drawdown(
    name: str, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    raw = json.loads((Path("tests/fixtures") / f"{name}.json").read_text(encoding="utf-8"))
    assert cli.main(["show", str(_write(tmp_path, name))]) == 0
    lines = capsys.readouterr().out.splitlines()
    start = next(i for i, ln in enumerate(lines) if "Drawdown" in ln) + 1
    shown = [ln.split()[1] for ln in lines[start:]]
    assert shown == raw["expected_drawdown"]


def test_drawdown_lines() -> None:
    assert drawdown_lines(load_fixture("plain_weave").draft) == ["X.X.", ".X.X"]
    assert drawdown_lines(load_fixture("plain_weave").draft, TextMode.INK)[0] == "█·" * 2


def test_render_untitled_empty_draft() -> None:
    d = load_fixture("plain_weave").draft
    d.meta.title = ""
    assert render_draft(d).startswith("Untitled draft\n")


def test_show_missing_file(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["show", str(tmp_path / "missing.thrums")]) == 2
    err = capsys.readouterr().err
    assert "missing.thrums: file not found" in err
    assert "Traceback" not in err


def test_show_corrupt_file(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    path = tmp_path / "bad.thrums"
    path.write_text("not json", encoding="utf-8")
    assert cli.main(["show", str(path)]) == 2
    assert "bad.thrums: the file is damaged and cannot be read" in capsys.readouterr().err
