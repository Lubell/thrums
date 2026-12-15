"""PySide6 is the optional "gui" extra (MOBILE-SPEC section 3, DECISIONS 2026-12-15, M0).

Read from uv.lock, so no network: installing thrums without extras brings no Qt, and
the gui extra brings PySide6.
"""

from __future__ import annotations

import subprocess
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _requirements(*extra: str) -> str:
    done = subprocess.run(
        [
            "uv",
            "export",
            "--frozen",
            "--no-dev",
            "--no-default-groups",
            "--no-hashes",
            "--no-emit-project",
            "--quiet",
            *extra,
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    )
    return done.stdout.lower()


def test_without_extras_no_qt_is_installed() -> None:
    plain = _requirements()
    assert "numpy==" in plain
    assert "jsonschema==" in plain
    assert "pyside6" not in plain
    assert "shiboken" not in plain


def test_the_gui_extra_installs_pyside6() -> None:
    assert "pyside6-essentials==6.12." in _requirements("--extra", "gui")


def test_pyside6_is_only_in_the_gui_extra() -> None:
    project = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]
    assert not [d for d in project["dependencies"] if d.lower().startswith("pyside6")]
    assert project["optional-dependencies"]["gui"] == ["PySide6-Essentials>=6.12,<6.13"]
