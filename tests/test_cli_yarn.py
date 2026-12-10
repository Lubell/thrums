"""``thrums yarn ...`` (SPEC 11, stage 9)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from thrums.cli import EXIT_ERROR, EXIT_FAILED, EXIT_OK, main
from thrums.core.yarn import CountSystem, Fiber, Yarn, YarnCount, library_document, load_yarn_file
from thrums.paths import user_yarns_dir

MINE = Yarn(
    id="my-yarns/cottolin",
    name="Cottolin 22/2",
    fiber=Fiber.BLEND,
    count=YarnCount(CountSystem.COTTON, 22, 2),
    wpi=30.0,
    source="measured by me",
)


def _run(capsys: pytest.CaptureFixture[str], *args: str) -> tuple[int, str, str]:
    code = main(list(args))
    out, err = capsys.readouterr()
    return code, out, err


def _write(path: Path, *yarns: Yarn) -> Path:
    path.write_text(json.dumps(library_document(yarns)), encoding="utf-8")
    return path


def test_grist(capsys: pytest.CaptureFixture[str]) -> None:
    assert _run(capsys, "yarn", "grist", "8/2", "--system", "cotton")[1] == (
        "8/2 cotton: 6,773 m/kg, 3,360 yd/lb\n"
    )
    assert (
        _run(capsys, "yarn", "grist", "16/2", "linen")[1] == "16/2 linen: 4,838 m/kg, 2,400 yd/lb\n"
    )
    assert _run(capsys, "yarn", "grist", "Nm 20/2")[1].startswith("Nm 20/2: 10,000 m/kg")


def test_ambiguous_grist_asks_for_the_system(capsys: pytest.CaptureFixture[str]) -> None:
    code, _, err = _run(capsys, "yarn", "grist", "8/2")
    assert code == EXIT_ERROR
    assert "choose the count system" in err
    assert "--system" in err


def test_list_and_fiber_filter(capsys: pytest.CaptureFixture[str]) -> None:
    code, out, _ = _run(capsys, "yarn", "list", "--fiber", "linen")
    assert code == EXIT_OK
    lines = out.splitlines()
    assert lines[0].split() == ["ID", "NAME", "FIBER", "COUNT", "YD/LB", "WPI"]
    assert {line.split()[0] for line in lines[1:]} == {
        "generic/linen-16-2",
        "generic/linen-20-2",
        "generic/linen-8-1",
    }


def test_sett_with_and_without_a_basis(capsys: pytest.CaptureFixture[str]) -> None:
    code, out, _ = _run(capsys, "yarn", "sett", "generic/wool-nm-20-2", "--structure", "plain")
    assert code == EXIT_FAILED
    assert "has no WPI or suggested sett" in out
    # Stage 16: linen gets Ashenhurst's estimate from its count.
    code, out, _ = _run(capsys, "yarn", "sett", "generic/linen-16-2", "--structure", "plain")
    assert code == EXIT_OK
    assert "Ashenhurst" in out
    user_yarns_dir().mkdir(parents=True)
    _write(user_yarns_dir() / "mine.json", MINE)
    code, out, _ = _run(capsys, "yarn", "sett", "my-yarns/cottolin", "--structure", "twill")
    assert code == EXIT_OK
    assert out.splitlines() == [
        "Cottolin 22/2, twill: 7.9 ends per cm (20.0 per inch)",
        "Basis: WPI rule of thumb (twill = WPI x 2/3)",
        "A starting point only: weave a sample and adjust before warping the loom.",
    ]
    code, out, _ = _run(capsys, "yarn", "sett", "Cottolin 22/2", "--structure", "satin")
    assert code == EXIT_FAILED
    assert "only for plain weave and twill" in out


def test_show(capsys: pytest.CaptureFixture[str]) -> None:
    code, out, _ = _run(capsys, "yarn", "show", "generic/worsted-2-18")
    assert code == EXIT_OK
    assert "  grist:       10,160 m/kg, 5,040 yd/lb" in out
    assert _run(capsys, "yarn", "show", "nope")[0] == EXIT_ERROR


def test_validate_export_import(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    good = _write(tmp_path / "good.json", MINE)
    code, out, _ = _run(capsys, "yarn", "validate", str(good))
    assert (code, out.splitlines()[0]) == (EXIT_OK, f"{good}: valid (1 yarn)")
    bad = tmp_path / "bad.json"
    bad.write_text(
        json.dumps(
            {
                "schema": "thrums-yarns",
                "schema_version": 1,
                "yarns": [{**json.loads(good.read_text())["yarns"][0], "source": None}],
            }
        )
    )
    code, out, _ = _run(capsys, "yarn", "validate", str(bad))
    assert code == EXIT_FAILED
    assert "need a source" in out

    code, out, _ = _run(capsys, "yarn", "import", str(good))
    assert code == EXIT_OK
    assert load_yarn_file(user_yarns_dir() / "good.json") == [MINE]
    assert _run(capsys, "yarn", "import", str(good))[0] == EXIT_ERROR  # exists; --force needed
    assert _run(capsys, "yarn", "import", str(bad))[0] == EXIT_FAILED

    out_file = tmp_path / "shared.json"
    code, out, _ = _run(capsys, "yarn", "export", "--mine", "-o", str(out_file))
    assert code == EXIT_OK
    assert load_yarn_file(out_file) == [MINE]
    two = tmp_path / "two.json"
    assert (
        _run(capsys, "yarn", "export", "generic/linen-16-2", "my-yarns/cottolin", "-o", str(two))[0]
        == EXIT_OK
    )
    assert [y.id for y in load_yarn_file(two)] == ["generic/linen-16-2", "my-yarns/cottolin"]
    assert _run(capsys, "yarn", "export", "-o", str(tmp_path / "none.json"))[0] == EXIT_ERROR
