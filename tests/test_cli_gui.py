"""`thrums gui` and `thrums show --convention` (stage 6)."""

from __future__ import annotations

from pathlib import Path

import pytest

from tests.helpers import load_fixture
from thrums import cli
from thrums.io.native import save


@pytest.fixture
def twill(tmp_path: Path) -> Path:
    path = tmp_path / "twill.thrums"
    save(load_fixture("twill_2_2").draft, path)
    return path


def test_gui_opens_the_files(twill: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import thrums.ui.application as application

    seen: list[list[Path]] = []

    def fake_run(paths: list[Path]) -> int:
        seen.append(paths)
        return 0

    monkeypatch.setattr(application, "run", fake_run)
    assert cli.main(["gui", str(twill)]) == 0
    assert seen == [[twill]]


def test_gui_missing_file(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["gui", str(tmp_path / "nope.thrums")]) == cli.EXIT_ERROR
    assert "no such file" in capsys.readouterr().err


def test_show_default_is_unchanged(twill: Path, capsys: pytest.CaptureFixture[str]) -> None:
    cli.main(["show", str(twill)])
    out = capsys.readouterr().out
    assert "Layout:" not in out


def _block(out: str, title: str) -> list[str]:
    lines = out.splitlines()
    start = next(i for i, line in enumerate(lines) if line.strip().startswith(title))
    block = []
    for line in lines[start + 1 :]:
        if not line.strip():
            break
        block.append(line)
    return block


def test_show_american(twill: Path, capsys: pytest.CaptureFixture[str]) -> None:
    cli.main(["show", str(twill), "--convention", "american"])
    out = capsys.readouterr().out
    assert "Layout: american (filled cells mean rising shafts)" in out
    lines = out.splitlines()
    assert lines.index(next(x for x in lines if x.strip().startswith("Threading"))) < lines.index(
        next(x for x in lines if x.strip().startswith("Drawdown"))
    )
    threading = _block(out, "Threading")
    # Shaft 1 is the last row (next to the drawdown); end 1 is the rightmost column.
    assert threading[-1].split()[0] == "1"
    assert threading[-1].split()[1][-1] == "X"


def test_show_european(twill: Path, capsys: pytest.CaptureFixture[str]) -> None:
    from thrums.io.native import load

    cli.main(["show", str(twill), "--convention", "european"])
    out = capsys.readouterr().out
    assert "Layout: european (filled cells mean sinking shafts)" in out
    lines = out.splitlines()
    dd_at = lines.index(next(x for x in lines if x.strip().startswith("Drawdown")))
    th_at = lines.index(next(x for x in lines if x.strip().startswith("Threading")))
    assert dd_at < th_at  # threading below
    threading = _block(out, "Threading")
    assert threading[0].split()[0] == "1"  # shaft 1 next to the drawdown
    drawdown = _block(out, "Drawdown")
    assert drawdown[-1].split()[0] == "1"  # pick 1 at the bottom
    # The tie-up shows the complement of the stored (rising) tie-up.
    draft = load(twill)
    tie = threading[0].split()[2]
    expected = "".join("." if v else "X" for v in draft.tieup[:, 0])
    assert tie == expected
