"""CLI: thrums validate, convert, and loom list/show/validate/export."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from tests.core.test_presets import EXAMPLE
from tests.helpers import load_fixture
from thrums import cli
from thrums.core.drawdown import compute_drawdown
from thrums.core.model import ControlMode
from thrums.io.native import load

Capture = pytest.CaptureFixture[str]


def write_fixture(tmp_path: Path, name: str, **loom_changes: Any) -> Path:
    data = load_fixture(name).data
    data["loom"].update(loom_changes)
    path = tmp_path / f"{name}.thrums"
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


# ---------------------------------------------------------------- validate


def test_validate_clean(tmp_path: Path, capsys: Capture) -> None:
    path = write_fixture(tmp_path, "twill_2_2")
    assert cli.main(["validate", str(path)]) == 0
    assert "0 errors, 0 warnings and notes" in capsys.readouterr().out


def test_validate_warnings_exit_zero(tmp_path: Path, capsys: Capture) -> None:
    path = write_fixture(tmp_path, "twill_2_2_sinking")  # CUSTOM loom
    assert cli.main(["validate", str(path)]) == 0
    out = capsys.readouterr().out
    assert "note: The loom type is not set (Custom)." in out
    assert "[loom_type_custom]" in out


def test_validate_hard_exits_one(tmp_path: Path, capsys: Capture) -> None:
    data = load_fixture("twill_2_2").data
    data["treadling"][0] = [1, 2]  # max_treadles_per_pick is 1
    path = tmp_path / "two.thrums"
    path.write_text(json.dumps(data), encoding="utf-8")
    assert cli.main(["validate", str(path)]) == 1
    out = capsys.readouterr().out
    assert "error: Pick 1 presses more than 1 treadle at once" in out
    assert "1 error," in out


def test_validate_unreadable_exits_two(tmp_path: Path, capsys: Capture) -> None:
    assert cli.main(["validate", str(tmp_path / "missing.thrums")]) == 2
    assert "file not found" in capsys.readouterr().err


# ---------------------------------------------------------------- convert


def test_convert_to_liftplan_without_loom(tmp_path: Path, capsys: Capture) -> None:
    src = write_fixture(tmp_path, "twill_2_2")
    out = tmp_path / "lift.thrums"
    assert cli.main(["convert", str(src), "--to", "liftplan", "-o", str(out)]) == 0
    converted = load(out)
    assert converted.control_mode is ControlMode.LIFTPLAN
    assert (compute_drawdown(converted) == compute_drawdown(load(src))).all()
    assert "Wrote" in capsys.readouterr().out


def test_convert_to_treadling_with_preset(tmp_path: Path) -> None:
    src = write_fixture(tmp_path, "twill_2_2_liftplan")
    out = tmp_path / "jack.thrums"
    assert (
        cli.main(
            [
                "convert",
                str(src),
                "--to",
                "treadling",
                "--loom",
                "generic/jack-4s-6t",
                "-o",
                str(out),
            ]
        )
        == 0
    )
    converted = load(out)
    assert converted.loom.preset_id == "generic/jack-4s-6t"
    assert converted.num_treadles == 6
    assert (compute_drawdown(converted) == compute_drawdown(load(src))).all()


def test_convert_with_preset_file(tmp_path: Path) -> None:
    preset = tmp_path / "custom.json"
    data = {**EXAMPLE, "num_shafts": 4, "num_treadles": 4, "variants": []}
    preset.write_text(json.dumps(data), encoding="utf-8")
    src = write_fixture(tmp_path, "twill_2_2_liftplan")
    out = tmp_path / "out.thrums"
    assert (
        cli.main(["convert", str(src), "--to", "treadling", "--loom", str(preset), "-o", str(out)])
        == 0
    )
    assert load(out).loom.preset_id == EXAMPLE["id"]


def test_convert_over_capacity_writes_nothing(tmp_path: Path, capsys: Capture) -> None:
    data = load_fixture("twill_2_2_liftplan").data
    data["num_picks"] = 8
    data["liftplan"] = [[1], [2], [3], [4], [1, 2], [2, 3], [3, 4], [1, 4]]
    data["weft_colors"] = [1] * 8
    src = tmp_path / "eight.thrums"
    src.write_text(json.dumps(data), encoding="utf-8")
    out = tmp_path / "out.thrums"
    assert (
        cli.main(
            [
                "convert",
                str(src),
                "--to",
                "treadling",
                "--loom",
                "generic/jack-4s-6t",
                "-o",
                str(out),
            ]
        )
        == 1
    )
    err = capsys.readouterr().err
    assert "needs 8 different treadle tie-ups, but the loom has 6 treadles" in err
    assert "nothing was written" in err
    assert not out.exists()


def test_convert_errors(tmp_path: Path, capsys: Capture) -> None:
    src = write_fixture(tmp_path, "twill_2_2")
    out = tmp_path / "out.thrums"
    assert cli.main(["convert", str(src), "--to", "treadling", "-o", str(out)]) == 2
    assert "needs --loom" in capsys.readouterr().err
    assert (
        cli.main(
            ["convert", str(src), "--to", "treadling", "--loom", "generic/table-8s", "-o", str(out)]
        )
        == 2
    )
    assert "uses liftplan control, not treadling" in capsys.readouterr().err
    assert (
        cli.main(["convert", str(src), "--to", "liftplan", "--loom", "nope", "-o", str(out)]) == 2
    )
    assert "no loom preset named 'nope'" in capsys.readouterr().err


def test_convert_refuses_to_overwrite(tmp_path: Path, capsys: Capture) -> None:
    src = write_fixture(tmp_path, "twill_2_2")
    out = tmp_path / "out.thrums"
    out.write_text("keep me", encoding="utf-8")
    assert cli.main(["convert", str(src), "--to", "liftplan", "-o", str(out)]) == 2
    assert "already exists" in capsys.readouterr().err
    assert out.read_text(encoding="utf-8") == "keep me"
    assert cli.main(["convert", str(src), "--to", "liftplan", "-o", str(out), "--force"]) == 0


# ---------------------------------------------------------------- loom


def test_loom_list(capsys: Capture) -> None:
    assert cli.main(["loom", "list"]) == 0
    out = capsys.readouterr().out
    assert out.splitlines()[0].split() == ["ID", "NAME", "TYPE", "SHAFTS", "TREADLES"]
    assert "generic/jack-4s-6t" in out
    assert len(out.splitlines()) == 8


def test_loom_list_filters(capsys: Capture) -> None:
    assert cli.main(["loom", "list", "--shafts", "8"]) == 0
    lines = capsys.readouterr().out.splitlines()[1:]
    assert sorted(line.split()[0] for line in lines) == [
        "generic/countermarch-8s-10t",
        "generic/table-8s",
    ]
    assert cli.main(["loom", "list", "--type", "dobby_computer"]) == 0
    assert len(capsys.readouterr().out.splitlines()) == 3
    assert cli.main(["loom", "list", "--manufacturer", "Nobody"]) == 0
    assert "No loom presets match." in capsys.readouterr().out


def test_loom_list_includes_user_presets(isolated_xdg: Path, capsys: Capture) -> None:
    looms = isolated_xdg / "config" / "thrums" / "looms"
    looms.mkdir(parents=True)
    (looms / "mine.json").write_text(json.dumps(EXAMPLE), encoding="utf-8")
    (looms / "broken.json").write_text("{", encoding="utf-8")
    assert cli.main(["loom", "list", "--manufacturer", "example co"]) == 0
    captured = capsys.readouterr()
    assert captured.out.count("example-co/standard") == 3
    assert "user" in captured.out
    assert "warning: Skipped loom preset" in captured.err
    assert "broken.json" in captured.err


def test_loom_show(capsys: Capture) -> None:
    assert cli.main(["loom", "show", "generic/dobby-mechanical-16s-40b"]) == 0
    out = capsys.readouterr().out
    assert "dobby bars:          40" in out
    assert "verified:            no" in out
    assert cli.main(["loom", "show", "missing"]) == 2


def test_loom_validate(tmp_path: Path, capsys: Capture) -> None:
    good = tmp_path / "good.json"
    good.write_text(json.dumps(EXAMPLE), encoding="utf-8")
    assert cli.main(["loom", "validate", str(good)]) == 0
    assert "valid (3 presets including variants)" in capsys.readouterr().out
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps({**EXAMPLE, "num_shafts": 99}), encoding="utf-8")
    assert cli.main(["loom", "validate", str(bad)]) == 1
    assert "num_shafts" in capsys.readouterr().out
    unsourced = tmp_path / "unsourced.json"
    unsourced.write_text(json.dumps({**EXAMPLE, "source_url": None}), encoding="utf-8")
    assert cli.main(["loom", "validate", str(unsourced)]) == 0
    assert "add a source_url" in capsys.readouterr().out


def test_loom_export_round_trip(isolated_xdg: Path, tmp_path: Path, capsys: Capture) -> None:
    looms = isolated_xdg / "config" / "thrums" / "looms"
    looms.mkdir(parents=True)
    mine = {
        **EXAMPLE,
        "id": "me/home-loom",
        "display_name": "My home loom",
        "manufacturer": "Me",
        "source_url": None,
        "variants": [],
        "verified": True,
    }
    (looms / "home.json").write_text(json.dumps(mine), encoding="utf-8")
    out = tmp_path / "share.json"
    assert cli.main(["loom", "export", "my home loom", "-o", str(out)]) == 0
    assert "add a source_url" in capsys.readouterr().out
    exported = json.loads(out.read_text(encoding="utf-8"))
    assert exported["id"] == "me/home-loom"
    assert exported["verified"] is False
    assert cli.main(["loom", "validate", str(out)]) == 0
    assert cli.main(["loom", "export", "my home loom", "-o", str(out)]) == 2
    assert cli.main(["loom", "export", "nobody", "-o", str(tmp_path / "x.json")]) == 2
