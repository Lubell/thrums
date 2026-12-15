"""Shared code never needs Qt (MOBILE-SPEC section 3, CLAUDE.md).

core/, io/ and app/, convention.py and (from stage M1) bridge.py also run in the browser,
where there is no Qt. Each check runs in a fresh Python with PySide6 blocked
(sys.modules["PySide6"] = None, so any import of it fails), and the CLI says plainly
what to install when a command needs the window.
"""

from __future__ import annotations

import subprocess
import sys
import textwrap
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PACKAGES = ("thrums.core", "thrums.io", "thrums.app")
# Single modules shared with the web app; thrums.bridge arrives in stage M1.
MODULES = ("thrums.convention", "thrums.bridge")
BLOCK_QT = 'import sys\nsys.modules["PySide6"] = None\n'


def _python(code: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-c", BLOCK_QT + textwrap.dedent(code)],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
        timeout=120,
    )


def test_every_shared_module_imports_without_qt() -> None:
    modules = [m for m in MODULES if (ROOT / (m.replace(".", "/") + ".py")).is_file()]
    assert "thrums.convention" in modules
    result = _python(
        f"""
        import importlib, pkgutil
        names = list({modules!r})
        for package in {PACKAGES!r}:
            module = importlib.import_module(package)
            names += [i.name for i in pkgutil.walk_packages(module.__path__, package + ".")]
        for name in names:
            importlib.import_module(name)
        loaded = [m for m, v in sys.modules.items() if v and m.startswith(("PySide6", "thrums.ui"))]
        assert not loaded, loaded
        print(len(names))
        """
    )
    assert result.returncode == 0, result.stderr
    expected = sum(1 for p in PACKAGES for _ in (ROOT / p.replace(".", "/")).rglob("*.py"))
    assert int(result.stdout) == expected - len(PACKAGES) + len(modules)  # every module found


def test_the_block_really_blocks_qt() -> None:
    result = _python("import thrums.ui.theme, thrums.ui.render\n")
    assert result.returncode != 0
    assert "PySide6" in result.stderr


def test_without_qt_the_window_command_says_what_to_install() -> None:
    result = _python(
        """
        from thrums.cli import main
        sys.exit(main(["gui"]))
        """
    )
    assert result.returncode == 2  # EXIT_ERROR
    assert result.stderr.startswith(
        "thrums: the Thrums window needs PySide6, which is not installed"
    )
    assert 'uv tool install "thrums[gui]"' in result.stderr
    assert "https://lubell.github.io/thrums/install/" in result.stderr
    assert "Traceback" not in result.stderr


def test_without_qt_the_text_commands_still_work(tmp_path: Path) -> None:
    draft = sorted((ROOT / "tests" / "fixtures" / "formats").glob("draft-v*.thrums"))[-1]
    result = _python(
        f"""
        from thrums.cli import main
        assert main(["show", {str(draft)!r}]) == 0
        assert main(["validate", {str(draft)!r}]) in (0, 1)
        sys.exit(main(["render", {str(draft)!r}, "-o", {str(tmp_path / "x.png")!r}]))
        """
    )
    assert "thrums render needs PySide6, which is not installed" in result.stderr, result.stderr
    assert result.returncode == 2  # EXIT_ERROR
    assert "Traceback" not in result.stderr
