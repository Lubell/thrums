"""``thrums render`` (stage 5)."""

from __future__ import annotations

from pathlib import Path

import pytest
from PySide6.QtGui import QImage

from tests.helpers import load_fixture
from thrums.cli import main
from thrums.io.native import save
from thrums.ui.render import RenderOptions, image_size


@pytest.fixture
def twill(tmp_path: Path) -> Path:
    path = tmp_path / "twill.thrums"
    save(load_fixture("twill_2_2").draft, path)
    return path


def test_render_writes_a_png(
    qapp: object, twill: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    out = tmp_path / "twill.png"
    assert main(["render", str(twill), "-o", str(out)]) == 0
    image = QImage(str(out))
    assert (image.width(), image.height()) == image_size(
        load_fixture("twill_2_2").draft, RenderOptions(header=True)
    )
    assert f"Wrote {out}" in capsys.readouterr().out


@pytest.mark.parametrize(
    "extra",
    [
        ["--theme", "dark"],
        ["--convention", "european"],
        ["--drawdown", "color"],
        ["--drawdown", "fabric", "--cloth-only"],
        ["--no-header", "--cell", "8"],
    ],
)
def test_render_options(qapp: object, twill: Path, tmp_path: Path, extra: list[str]) -> None:
    out = tmp_path / "out.png"
    assert main(["render", str(twill), "-o", str(out), *extra]) == 0
    assert not QImage(str(out)).isNull()


def test_scale_doubles_the_pixels(qapp: object, twill: Path, tmp_path: Path) -> None:
    one, two = tmp_path / "1.png", tmp_path / "2.png"
    main(["render", str(twill), "-o", str(one)])
    main(["render", str(twill), "-o", str(two), "--scale", "2"])
    a, b = QImage(str(one)), QImage(str(two))
    assert (b.width(), b.height()) == (2 * a.width(), 2 * a.height())


def test_render_will_not_overwrite_without_force(
    qapp: object, twill: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    out = tmp_path / "out.png"
    out.write_bytes(b"keep me")
    assert main(["render", str(twill), "-o", str(out)]) == 2
    assert "already exists; use --force" in capsys.readouterr().err
    assert out.read_bytes() == b"keep me"
    assert main(["render", str(twill), "-o", str(out), "--force"]) == 0
    assert not QImage(str(out)).isNull()


@pytest.mark.parametrize(
    ("args", "message"),
    [
        (["-o", "out.jpg"], "the output must be a .png, .svg or .pdf file"),
        (["-o", "out.png", "--cell", "2"], "--cell must be between 4 and 64 pixels"),
        (["-o", "out.png", "--scale", "9"], "--scale must be between 0.5 and 4"),
    ],
)
def test_render_rejects_bad_options(
    twill: Path,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    args: list[str],
    message: str,
) -> None:
    args = [a if not a.startswith("out.") else str(tmp_path / a) for a in args]
    assert main(["render", str(twill), *args]) == 2
    assert message in capsys.readouterr().err


def test_render_bad_draft(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    bad = tmp_path / "bad.thrums"
    bad.write_text("{", encoding="utf-8")
    assert main(["render", str(bad), "-o", str(tmp_path / "x.png")]) == 2
    assert "the file is damaged and cannot be read" in capsys.readouterr().err
    assert not (tmp_path / "x.png").exists()


# ---------------------------------------------------------------- stage 13: SVG and PDF


def test_render_writes_svg_and_pdf(
    qapp: object, twill: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    svg, pdf = tmp_path / "out.svg", tmp_path / "out.pdf"
    assert main(["render", str(twill), "-o", str(svg), "--drawdown", "color"]) == 0
    assert svg.read_text(encoding="utf-8").lstrip().startswith("<?xml")
    assert main(["render", str(twill), "-o", str(pdf), "--paper", "a4", "--cloth-only"]) == 0
    assert pdf.read_bytes().startswith(b"%PDF")
    out = capsys.readouterr().out
    assert f"Wrote {svg}" in out
    assert f"Wrote {pdf}" in out


def test_cloth_only_png_is_smaller(qapp: object, twill: Path, tmp_path: Path) -> None:
    whole, cloth = tmp_path / "whole.png", tmp_path / "cloth.png"
    main(["render", str(twill), "-o", str(whole)])
    main(["render", str(twill), "-o", str(cloth), "--cloth-only", "--no-header"])
    a, b = QImage(str(whole)), QImage(str(cloth))
    assert b.width() < a.width()
    assert b.height() < a.height()


def test_paper_is_only_for_pdf(
    qapp: object, twill: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    out = tmp_path / "out.svg"
    assert main(["render", str(twill), "-o", str(out), "--paper", "a4"]) == 2
    assert "--paper is only for .pdf output" in capsys.readouterr().err
    assert not out.exists()
