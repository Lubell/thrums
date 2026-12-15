"""install.sh in a temporary home folder: install, run again to update, then --uninstall
(DECISIONS 2026-12-15).

The installer installs from this working tree (THRUMS_SOURCE), with packages from uv's
existing cache, and skips the system library check (THRUMS_SKIP_SYSTEM=1), so it changes
nothing outside the temporary folder. uv checks its package index over the network
(offline, it can only resolve when that index is already cached), so the install test
is marked `network`: offline it is skipped, and the run's summary says "no network".
"""

from __future__ import annotations

import os
import shlex
import shutil
import socket
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "install.sh"

pytestmark = pytest.mark.skipif(
    sys.platform != "linux" or shutil.which("uv") is None, reason="Linux with uv only"
)


INDEX = ("pypi.org", 443)  # where uv checks its package index
NO_NETWORK = "no network: install.sh needs uv to reach pypi.org"


def require_network(address: tuple[str, int] = INDEX) -> None:
    """Skip, saying so, when the package index cannot be reached. Never a silent pass:
    pytest lists the skip and its reason at the end of every run (-ra)."""
    try:
        socket.create_connection(address, timeout=5).close()
    except OSError:
        pytest.skip(NO_NETWORK)


def _uv_cache() -> str:
    return subprocess.run(
        ["uv", "cache", "dir"], check=True, capture_output=True, text=True
    ).stdout.strip()


@pytest.fixture
def home(tmp_path: Path) -> Path:
    path = tmp_path / "home"
    path.mkdir()
    return path


def run(home: Path, *args: str) -> subprocess.CompletedProcess[str]:
    env = {
        "HOME": str(home),
        "PATH": os.environ["PATH"],
        "LANG": "C.UTF-8",
        "THRUMS_SKIP_SYSTEM": "1",
        "THRUMS_SOURCE": str(ROOT),
        "UV_CACHE_DIR": _uv_cache(),  # the packages are already there: no downloads
        "UV_PYTHON": str(Path(sys.base_prefix) / "bin" / "python3"),
        "UV_NO_PROGRESS": "1",
    }
    return subprocess.run(
        ["bash", str(SCRIPT), *args],
        env=env,
        capture_output=True,
        text=True,
        timeout=600,
        check=False,
    )


def _exec_line(desktop: Path) -> list[str]:
    line = next(x for x in desktop.read_text().splitlines() if x.startswith("Exec="))
    return shlex.split(line.removeprefix("Exec="))


@pytest.mark.network
def test_install_update_and_uninstall(home: Path) -> None:
    require_network()
    data = home / ".local" / "share"
    desktop = data / "applications" / "thrums.desktop"
    program = home / ".local" / "bin" / "thrums"

    first = run(home)
    assert first.returncode == 0, first.stdout + first.stderr
    assert "Step 2 of 3: downloading and installing Thrums" in first.stdout
    assert "Thrums is installed." in first.stdout
    assert "https://lubell.github.io/thrums/" in first.stdout

    # The menu entry starts the installed program by its full path.
    assert desktop.is_file()
    command = _exec_line(desktop)
    assert command[0] == str(program)
    assert Path(command[0]).is_absolute()
    assert command[1:] == ["gui", "%F"]
    assert f"TryExec={program}" in desktop.read_text()
    assert os.access(program, os.X_OK)
    assert (data / "mime" / "packages" / "thrums.xml").is_file()
    assert (data / "icons" / "hicolor" / "scalable" / "apps" / "thrums.svg").is_file()
    works = subprocess.run([str(program), "--help"], capture_output=True, text=True, check=False)
    assert works.returncode == 0, works.stderr

    second = run(home)
    assert second.returncode == 0, second.stdout + second.stderr
    assert "Step 2 of 3: updating Thrums" in second.stdout
    assert _exec_line(desktop)[0] == str(program)

    gone = run(home, "--uninstall")
    assert gone.returncode == 0, gone.stdout + gone.stderr
    assert "Thrums has been removed." in gone.stdout
    assert not desktop.exists()
    assert not (data / "mime" / "packages" / "thrums.xml").exists()
    assert not (data / "icons" / "hicolor" / "scalable" / "apps" / "thrums.svg").exists()
    assert not program.exists()


def test_a_failure_points_to_the_guide(home: Path) -> None:
    env_source = home / "no-such-folder"
    result = subprocess.run(
        ["bash", str(SCRIPT)],
        env={
            "HOME": str(home),
            "PATH": os.environ["PATH"],
            "THRUMS_SKIP_SYSTEM": "1",
            "THRUMS_SOURCE": str(env_source),
            "UV_CACHE_DIR": _uv_cache(),
            "UV_PYTHON": str(Path(sys.base_prefix) / "bin" / "python3"),
        },
        capture_output=True,
        text=True,
        timeout=300,
        check=False,
    )
    assert result.returncode == 1
    assert "Thrums was not installed." in result.stderr
    assert "https://lubell.github.io/thrums/install/#if-something-goes-wrong" in result.stderr


def test_offline_the_install_test_is_skipped_and_says_why(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def unreachable(*_args: object, **_kwargs: object) -> socket.socket:
        raise OSError("Network is unreachable")

    monkeypatch.setattr(socket, "create_connection", unreachable)
    with pytest.raises(pytest.skip.Exception, match=r"^no network: "):
        require_network()
