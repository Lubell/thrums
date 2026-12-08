"""Stage 0 smoke tests: the package imports, the CLI runs, and core stays Qt-free."""

from __future__ import annotations

import ast
from pathlib import Path

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

import thrums
from thrums import cli

CORE_DIR = Path(thrums.__file__).parent / "core"


def test_package_imports() -> None:
    assert isinstance(thrums.__version__, str)


def test_cli_help(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exc:
        cli.main(["--help"])
    assert exc.value.code == 0
    assert "thrums" in capsys.readouterr().out


def test_cli_no_args_prints_help(capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main([]) == 0
    assert "usage: thrums" in capsys.readouterr().out


def _imported_modules(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            names.add(node.module)
    return names


def test_core_never_imports_qt() -> None:
    files = sorted(CORE_DIR.rglob("*.py"))
    assert files, "thrums/core has no Python files"
    for path in files:
        for name in _imported_modules(path):
            top = name.split(".")[0]
            assert top not in {"PySide6", "PyQt5", "PyQt6", "shiboken6"}, (
                f"{path} imports {name}; core/ must not import Qt"
            )


@settings(max_examples=10)
@given(st.integers())
def test_hypothesis_is_configured(n: int) -> None:
    assert n == n


def test_qt_offscreen(qtbot: object) -> None:
    from PySide6.QtGui import QGuiApplication

    assert QGuiApplication.instance() is not None
    assert QGuiApplication.platformName() == "offscreen"
