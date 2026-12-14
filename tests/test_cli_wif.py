"""thrums wif export / import, and other commands reading .wif files (stage 12)."""

from __future__ import annotations

from pathlib import Path

import pytest

from tests.helpers import FIXTURES_DIR, load_fixture
from thrums.cli import EXIT_ERROR, EXIT_OK, main
from thrums.io.native import load, save
from thrums.io.wif import load_wif


def _run(capsys: pytest.CaptureFixture[str], *args: str) -> tuple[int, str, str]:
    code = main(list(args))
    out, err = capsys.readouterr()
    return code, out, err


def test_export_and_import(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    draft = load_fixture("point_twill").draft
    src = tmp_path / "a.thrums"
    save(draft, src)
    code, out, _ = _run(capsys, "wif", "export", str(src), "-o", str(tmp_path / "a"))
    assert (code, out) == (EXIT_OK, f"Wrote {tmp_path / 'a.wif'}\n")  # .wif is added
    assert load_wif(tmp_path / "a.wif")[0] == draft
    code, _, err = _run(capsys, "wif", "export", str(src), "-o", str(tmp_path / "a.wif"))
    assert code == EXIT_ERROR
    assert "already exists; use --force" in err
    back = tmp_path / "b.thrums"
    assert _run(capsys, "wif", "import", str(tmp_path / "a.wif"), "-o", str(back))[0] == EXIT_OK
    assert load(back) == draft


def test_other_commands_read_wif_and_print_notes(capsys: pytest.CaptureFixture[str]) -> None:
    code, out, err = _run(capsys, "show", str(FIXTURES_DIR / "wif" / "handwritten_liftplan.wif"))
    assert code == EXIT_OK
    assert out
    assert err.startswith("thrums: note: The warp spacing is given in decipoints")


def test_a_broken_wif_is_a_clear_error(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    bad = tmp_path / "bad.wif"
    bad.write_text("hello\n")
    code, _, err = _run(capsys, "validate", str(bad))
    assert code == EXIT_ERROR
    assert err == (
        f"thrums: {bad} could not be read as a WIF file: it is not a WIF file "
        "(it has no [WIF] section)\n"
    )


def test_flip_shed(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    from thrums.core.model import ShedType
    from thrums.io.native import load

    out = tmp_path / "flipped.thrums"
    source = FIXTURES_DIR / "wif" / "handwritten_no_shed.wif"
    code, stdout, err = _run(capsys, "flip-shed", str(source), "-o", str(out))
    assert code == EXIT_OK
    assert "Thrums assumed they rise" in err  # the note says why you might want this
    assert stdout.startswith(f"Wrote {out}")
    assert load(out).loom.shed_type is ShedType.SINKING
    code, _, err = _run(capsys, "flip-shed", str(source), "-o", str(out))
    assert code != EXIT_OK  # never replaces a file without --force
