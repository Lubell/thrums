"""install.sh in a temporary home folder: install, run again to update, then --uninstall
(DECISIONS 2026-12-15).

install.sh installs the wheel of the latest desktop release. Here it finds a wheel built
from this working tree, through a made-up list of releases (THRUMS_RELEASES, a file://
address shaped like GitHub's), with packages from uv's existing cache, and it skips the
system library check (THRUMS_SKIP_SYSTEM=1), so it changes nothing outside the temporary
folder. A `git` that records any call comes first on PATH: users no longer need git.

Building the wheel and resolving its dependencies make uv check its package index over
the network (offline, it can only resolve when that index is already cached), so the
install test is marked `network`: offline it is skipped, and the run's summary says
"no network".
"""

from __future__ import annotations

import json
import os
import shlex
import shutil
import socket
import subprocess
import sys
import urllib.request
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "install.sh"

pytestmark = pytest.mark.skipif(
    sys.platform != "linux" or shutil.which("uv") is None, reason="Linux with uv only"
)


INDEX = ("pypi.org", 443)  # where uv checks its package index
NO_NETWORK = "no network: install.sh needs uv to reach pypi.org"
GITHUB_API = ("api.github.com", 443)  # where install.sh finds the releases
NO_GITHUB = "no network: install.sh needs to reach api.github.com for the releases"
RELEASES_URL = "https://api.github.com/repos/Lubell/thrums/releases"


def require_network(address: tuple[str, int] = INDEX, reason: str = NO_NETWORK) -> None:
    """Skip, saying so, when `address` cannot be reached. Never a silent pass: pytest
    lists the skip and its reason at the end of every run (-ra)."""
    try:
        socket.create_connection(address, timeout=5).close()
    except OSError:
        pytest.skip(reason)


def _uv_cache() -> str:
    return subprocess.run(
        ["uv", "cache", "dir"], check=True, capture_output=True, text=True
    ).stdout.strip()


@pytest.fixture
def home(tmp_path: Path) -> Path:
    path = tmp_path / "home"
    path.mkdir()
    return path


def _asset(tag: str, name: str) -> dict[str, str]:
    url = f"https://github.com/Lubell/thrums/releases/download/{tag}/{name}"
    return {"name": name, "browser_download_url": url}


def releases(tmp_path: Path, name: str, *entries: tuple[str, bool, list[dict[str, str]]]) -> str:
    """A file:// address of a release list shaped like GitHub's, newest first. Each entry
    is (tag, marked as pre-release, assets)."""
    path = tmp_path / f"{name}.json"
    data = [{"tag_name": tag, "prerelease": pre, "assets": assets} for tag, pre, assets in entries]
    path.write_text(json.dumps(data, indent=2))  # GitHub writes '"key": "value"'
    return path.as_uri()


@pytest.fixture
def no_git(tmp_path: Path) -> tuple[Path, Path]:
    """A folder for the front of PATH whose `git` records that it was called, and fails."""
    folder = tmp_path / "no-git"
    folder.mkdir()
    called = tmp_path / "git-was-called"
    git = folder / "git"
    git.write_text(f'#!/bin/sh\necho "$@" >> "{called}"\nexit 1\n')
    git.chmod(0o755)
    return folder, called


def run(
    home: Path, *args: str, releases: str = "", source: str = "", path_front: Path | None = None
) -> subprocess.CompletedProcess[str]:
    env = {
        "HOME": str(home),
        "PATH": os.environ["PATH"],
        "LANG": "C.UTF-8",
        "THRUMS_SKIP_SYSTEM": "1",
        "UV_CACHE_DIR": _uv_cache(),  # the packages are already there: no downloads
        "UV_PYTHON": str(Path(sys.base_prefix) / "bin" / "python3"),
        "UV_NO_PROGRESS": "1",
    }
    if path_front is not None:
        env["PATH"] = f"{path_front}{os.pathsep}{env['PATH']}"
    if releases:
        env["THRUMS_RELEASES"] = releases
    if source:
        env["THRUMS_SOURCE"] = source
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
def test_install_update_and_uninstall(
    home: Path, tmp_path: Path, no_git: tuple[Path, Path]
) -> None:
    require_network()
    data = home / ".local" / "share"
    desktop = data / "applications" / "thrums.desktop"
    program = home / ".local" / "bin" / "thrums"

    # The newest desktop release, built from this working tree, sits between a newer
    # release of something else and an older desktop release that no longer exists
    # (installing that one would fail). The newest is a beta, marked as a pre-release.
    built = tmp_path / "download" / "desktop-v9.9"
    subprocess.run(
        ["uv", "build", "--wheel", "--quiet", "--out-dir", str(built), str(ROOT)],
        check=True,
        env={**os.environ, "UV_CACHE_DIR": _uv_cache()},
    )
    (wheel,) = built.glob("thrums-*.whl")
    newest = {"name": wheel.name, "browser_download_url": wheel.as_uri()}
    listing = releases(
        tmp_path,
        "beta-newest",
        ("mobile-v0.1", False, [_asset("mobile-v0.1", "thrums-web.zip")]),
        ("desktop-v9.9", True, [_asset("desktop-v9.9", "notes.txt"), newest]),
        ("desktop-v0.1", False, [_asset("desktop-v0.1", "thrums-0.1-py3-none-any.whl")]),
    )
    # For the update, the newest desktop release is a full release, and the beta before
    # it no longer exists.
    full = tmp_path / "download" / "desktop-v10.0"
    full.mkdir()
    shutil.copy(wheel, full / wheel.name)
    update_listing = releases(
        tmp_path,
        "full-newest",
        (
            "desktop-v10.0",
            False,
            [{"name": wheel.name, "browser_download_url": (full / wheel.name).as_uri()}],
        ),
        ("desktop-v9.9", True, [_asset("desktop-v9.9", wheel.name)]),
    )
    git_folder, git_called = no_git

    first = run(home, releases=listing, path_front=git_folder)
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

    second = run(home, releases=update_listing, path_front=git_folder)
    assert second.returncode == 0, second.stdout + second.stderr
    assert "Step 2 of 3: updating Thrums" in second.stdout
    assert _exec_line(desktop)[0] == str(program)

    assert not git_called.exists(), "install.sh or uv called git: " + git_called.read_text()

    gone = run(home, "--uninstall")
    assert gone.returncode == 0, gone.stdout + gone.stderr
    assert "Thrums has been removed." in gone.stdout
    assert not desktop.exists()
    assert not (data / "mime" / "packages" / "thrums.xml").exists()
    assert not (data / "icons" / "hicolor" / "scalable" / "apps" / "thrums.svg").exists()
    assert not program.exists()


def test_a_failure_points_to_the_guide(home: Path) -> None:
    result = run(home, source=str(home / "no-such-folder"))
    assert result.returncode == 1
    assert "Thrums was not installed." in result.stderr
    assert "https://lubell.github.io/thrums/install/#if-something-goes-wrong" in result.stderr


def test_without_a_desktop_release_nothing_is_installed(home: Path, tmp_path: Path) -> None:
    listing = releases(
        tmp_path, "no-desktop", ("mobile-v0.1", False, [_asset("mobile-v0.1", "thrums-web.zip")])
    )
    result = run(home, releases=listing)
    assert result.returncode == 1
    assert "The newest Thrums release could not be found." in result.stderr
    assert "https://lubell.github.io/thrums/install/#if-something-goes-wrong" in result.stderr
    assert not (home / ".local" / "bin" / "thrums").exists()


def test_an_unreachable_release_list_says_so(home: Path, tmp_path: Path) -> None:
    result = run(home, releases=(tmp_path / "missing.json").as_uri())
    assert result.returncode == 1
    assert "Check your internet connection" in result.stderr


def test_offline_the_install_test_is_skipped_and_says_why(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def unreachable(*_args: object, **_kwargs: object) -> socket.socket:
        raise OSError("Network is unreachable")

    monkeypatch.setattr(socket, "create_connection", unreachable)
    with pytest.raises(pytest.skip.Exception, match=r"^no network: "):
        require_network()


def _published_release() -> tuple[str, str]:
    """The newest published desktop release on GitHub, pre-release or not: (tag, wheel)."""
    request = urllib.request.Request(RELEASES_URL, headers={"Accept": "application/json"})
    with urllib.request.urlopen(request, timeout=30) as response:
        listing = json.load(response)
    for release in listing:
        wheels = [a["name"] for a in release["assets"] if a["name"].endswith(".whl")]
        if release["tag_name"].startswith("desktop-v") and wheels and not release["draft"]:
            return release["tag_name"], wheels[0]
    pytest.fail(f"no desktop-v* release with a wheel is published at {RELEASES_URL}")


@pytest.mark.network
def test_this_install_sh_works_with_the_published_release(home: Path) -> None:
    """install.sh on main must work with the latest published desktop release (CLAUDE.md).
    This runs this install.sh as users get it, against GitHub's real list of releases."""
    require_network()
    require_network(GITHUB_API, NO_GITHUB)
    tag, wheel = _published_release()
    program = home / ".local" / "bin" / "thrums"

    result = run(home)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "Thrums is installed." in result.stdout

    version = subprocess.run(
        [str(program), "--version"], capture_output=True, text=True, check=True
    ).stdout.split()[-1]
    assert version == tag.removeprefix("desktop-v")
    assert wheel == f"thrums-{version}-py3-none-any.whl"
    tool_python = home / ".local" / "share" / "uv" / "tools" / "thrums" / "bin" / "python"
    window = subprocess.run(
        [str(tool_python), "-c", "import PySide6.QtWidgets"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert window.returncode == 0, window.stderr

    gone = run(home, "--uninstall")
    assert gone.returncode == 0, gone.stdout + gone.stderr
    assert not program.exists()
