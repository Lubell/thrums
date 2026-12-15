"""The released wheel holds thrums/ only (DECISIONS 2026-12-15, releases).

scripts/check_wheel.py is what the release workflow runs before it attaches a wheel to
a desktop-v* release. Here it checks a wheel built from this working tree, and its own
rules are checked on small made-up wheels.
"""

from __future__ import annotations

import importlib.util
import os
import subprocess
import sys
import tomllib
import zipfile
from pathlib import Path
from types import ModuleType

import pytest

import thrums
from tests.test_install_script import _uv_cache, require_network

ROOT = Path(__file__).resolve().parents[1]


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location(
        "check_wheel", ROOT / "scripts" / "check_wheel.py"
    )
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["check_wheel"] = module
    spec.loader.exec_module(module)
    return module


check_wheel = _load()
REQUIRED = check_wheel.REQUIRED
main = check_wheel.main
wheel_problems = check_wheel.wheel_problems
ENTRY_POINTS = "[console_scripts]\nthrums = thrums.cli:main\n"


@pytest.mark.network
def test_the_built_wheel_holds_thrums_only(tmp_path: Path) -> None:
    require_network()
    subprocess.run(
        ["uv", "build", "--wheel", "--quiet", "--out-dir", str(tmp_path), str(ROOT)],
        check=True,
        env={**os.environ, "UV_CACHE_DIR": _uv_cache()},
    )
    (wheel,) = tmp_path.glob("*.whl")
    assert wheel.name == f"thrums-{thrums.__version__}-py3-none-any.whl"
    assert wheel_problems(wheel, tag=f"desktop-v{thrums.__version__}") == []
    names = zipfile.ZipFile(wheel).namelist()
    tops = {name.split("/")[0] for name in names}
    assert tops == {"thrums", f"thrums-{thrums.__version__}.dist-info"}
    # Everything the package needs at run time: the schemas, presets, yarns and fonts.
    resources = ROOT / "thrums" / "resources"
    shipped = {
        p.relative_to(ROOT).as_posix()
        for p in resources.rglob("*")
        if p.is_file() and "__pycache__" not in p.parts
    }
    assert shipped <= set(names)


def test_the_version_lives_in_one_place() -> None:
    project = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]
    assert "version" not in project
    assert project["dynamic"] == ["version"]
    assert thrums.__version__.replace(".", "").isdigit()


def _wheel(tmp_path: Path, extra: list[str], version: str = "1.0") -> Path:
    path = tmp_path / f"thrums-{version}-py3-none-any.whl"
    with zipfile.ZipFile(path, "w") as archive:
        for name in [*REQUIRED, *extra]:
            archive.writestr(name, "")
        info = f"thrums-{version}.dist-info/"
        archive.writestr(info + "entry_points.txt", ENTRY_POINTS)
        archive.writestr(info + "METADATA", "")
    return path


def test_a_good_wheel_passes(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    wheel = _wheel(tmp_path, ["thrums/core/model.py"])
    assert wheel_problems(wheel, tag="desktop-v1.0") == []
    assert main([str(wheel), "--tag", "desktop-v1.0"]) == 0
    assert "fine" in capsys.readouterr().out


@pytest.mark.parametrize(
    "stray",
    ["web/src/main.ts", "tests/test_core.py", "docs/user/install.md", "thrums/__pycache__/x.pyc"],
)
def test_anything_but_thrums_fails(tmp_path: Path, stray: str) -> None:
    problems = wheel_problems(_wheel(tmp_path, [stray]))
    assert len(problems) == 1
    assert problems[0].startswith(stray)


def test_a_missing_file_or_command_fails(tmp_path: Path) -> None:
    path = tmp_path / "thrums-1.0-py3-none-any.whl"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("thrums/__init__.py", "")
    problems = wheel_problems(path)
    assert "thrums/cli.py: missing" in problems
    assert any("thrums = thrums.cli:main" in p for p in problems)


def test_the_tag_must_match_the_version(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    wheel = _wheel(tmp_path, [])
    assert main([str(wheel), "--tag", "desktop-v1.1"]) == 1
    assert "tag desktop-v1.1 is for version 1.1, but the wheel is version 1.0" in (
        capsys.readouterr().out
    )
    assert wheel_problems(wheel, tag="v1.0") == ["tag v1.0 does not start with desktop-v"]
