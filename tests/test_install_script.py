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
import re
import shlex
import shutil
import socket
import subprocess
import sys
import time
import tomllib
import urllib.request
from pathlib import Path
from typing import Any

import pytest
from packaging.specifiers import SpecifierSet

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
REPOSITORY = "https://github.com/Lubell/thrums"
LIST_WAIT = 90.0  # seconds to wait for GitHub's cached release list to catch up
RELEASE_0_9_0 = f"{REPOSITORY}/releases/download/desktop-v0.9.0/thrums-0.9.0-py3-none-any.whl"
INSTALL_SH_0_9_0 = "https://raw.githubusercontent.com/Lubell/thrums/desktop-v0.9.0/install.sh"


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


@pytest.fixture(scope="module")
def built_wheel(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """A wheel built from this working tree, in a folder named like a release download
    (.../desktop-v9.9/thrums-VERSION-py3-none-any.whl)."""
    require_network()
    folder = tmp_path_factory.mktemp("download") / "desktop-v9.9"
    subprocess.run(
        ["uv", "build", "--wheel", "--quiet", "--out-dir", str(folder), str(ROOT)],
        check=True,
        env={**os.environ, "UV_CACHE_DIR": _uv_cache()},
    )
    (wheel,) = folder.glob("thrums-*.whl")
    return wheel


def local_asset(wheel: Path) -> dict[str, str]:
    return {"name": wheel.name, "browser_download_url": wheel.as_uri()}


def thrums_version() -> str:
    """This working tree's version."""
    text = (ROOT / "thrums" / "__init__.py").read_text()
    return text.split('__version__ = "')[1].split('"')[0]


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


PYTHON = Path(sys.base_prefix) / "bin" / f"python{sys.version_info[0]}.{sys.version_info[1]}"


def run(
    home: Path,
    *args: str,
    releases: str = "",
    source: str = "",
    path_front: Path | None = None,
    path: str | None = None,
    pick_python: bool = True,
    script: Path = SCRIPT,
) -> subprocess.CompletedProcess[str]:
    """Run install.sh. Unless `pick_python` is False, uv is told to use the Python running
    these tests, so it downloads none; `path` replaces PATH entirely."""
    env = {
        "HOME": str(home),
        "PATH": os.environ["PATH"] if path is None else path,
        "LANG": "C.UTF-8",
        "THRUMS_SKIP_SYSTEM": "1",
        "UV_CACHE_DIR": _uv_cache(),  # the packages are already there: no downloads
        "UV_NO_PROGRESS": "1",
    }
    if "GITHUB_TOKEN" in os.environ:  # set in GitHub Actions; see install.sh
        env["GITHUB_TOKEN"] = os.environ["GITHUB_TOKEN"]
    if pick_python:
        env["UV_PYTHON"] = str(Path(sys.base_prefix) / "bin" / "python3")
    if path_front is not None:
        env["PATH"] = f"{path_front}{os.pathsep}{env['PATH']}"
    if releases:
        env["THRUMS_RELEASES"] = releases
    if source:
        env["THRUMS_SOURCE"] = source
    return subprocess.run(
        ["bash", str(script), *args],
        env=env,
        capture_output=True,
        text=True,
        timeout=600,
        check=False,
    )


def tool_python(home: Path) -> Path:
    return home / ".local" / "share" / "uv" / "tools" / "thrums" / "bin" / "python"


def installed_version(home: Path) -> str:
    program = home / ".local" / "bin" / "thrums"
    done = subprocess.run([str(program), "--version"], capture_output=True, text=True, check=True)
    return done.stdout.split()[-1]


def installed_extras(home: Path) -> list[str]:
    """The extras uv recorded for the installed thrums (its tool receipt)."""
    receipt = home / ".local" / "share" / "uv" / "tools" / "thrums" / "uv-receipt.toml"
    (requirement,) = tomllib.loads(receipt.read_text())["tool"]["requirements"]
    return list(requirement.get("extras", []))


# Starts the installed app the way the menu entry does (thrums gui), offscreen, and
# reports the main window once it is showing.
WINDOW_CHECK = """
import sys
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication

qapp = QApplication(["thrums"])

def report():
    shown = [w for w in QApplication.topLevelWidgets() if w.isVisible()]
    print("WINDOWS:", sorted(type(w).__name__ for w in shown))
    qapp.exit(0)

QTimer.singleShot(2000, report)
from thrums.cli import main
sys.exit(main(["gui"]))
"""


def window_opens(home: Path) -> None:
    """Fails unless the installed Thrums opens its main window."""
    done = subprocess.run(
        [str(tool_python(home)), "-I", "-c", WINDOW_CHECK],
        env={
            "HOME": str(home),
            "PATH": os.environ["PATH"],
            "LANG": "C.UTF-8",
            "QT_QPA_PLATFORM": "offscreen",
        },
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    assert done.returncode == 0, done.stdout + done.stderr
    assert "MainWindow" in done.stdout, done.stdout + done.stderr


# What install.sh runs besides uv and the installed Python; nothing else is on PATH.
COMMANDS = ("bash", "sh", "curl", "uname", "grep", "head", "sed", "install", "rm", "env", "uv")


def bare_path(tmp_path: Path, python: Path | None) -> str:
    """A PATH with only the commands install.sh needs, and `python` (if given) as the
    computer's own python3. Any other Python on the computer is out of sight."""
    folder = tmp_path / "bare-bin"
    folder.mkdir()
    for name in COMMANDS:
        found = shutil.which(name)
        assert found is not None, name
        (folder / name).symlink_to(found)
    if python is not None:
        (folder / "python3").symlink_to(python)
        (folder / python.name).symlink_to(python)
    return str(folder)


def _exec_line(desktop: Path) -> list[str]:
    line = next(x for x in desktop.read_text().splitlines() if x.startswith("Exec="))
    return shlex.split(line.removeprefix("Exec="))


@pytest.mark.network
def test_install_update_and_uninstall(
    home: Path, tmp_path: Path, no_git: tuple[Path, Path], built_wheel: Path
) -> None:
    require_network()
    data = home / ".local" / "share"
    desktop = data / "applications" / "thrums.desktop"
    program = home / ".local" / "bin" / "thrums"

    # The newest desktop release, built from this working tree, sits between a newer
    # release of something else and an older desktop release that no longer exists
    # (installing that one would fail). The newest is a beta, marked as a pre-release.
    wheel = built_wheel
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
    full.mkdir(parents=True)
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
    assert installed_extras(home) == ["gui"]
    window_opens(home)

    second = run(home, releases=update_listing, path_front=git_folder)
    assert second.returncode == 0, second.stdout + second.stderr
    assert "Step 2 of 3: updating Thrums" in second.stdout
    assert _exec_line(desktop)[0] == str(program)
    assert installed_extras(home) == ["gui"]
    window_opens(home)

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


def _released_tags() -> list[str]:
    """The desktop-v* tags pushed to GitHub, newest first (from git itself, which is
    never cached, unlike the API's release list)."""
    done = subprocess.run(
        ["git", "ls-remote", "--tags", "--refs", REPOSITORY, "desktop-v*"],
        capture_output=True,
        text=True,
        check=True,
        timeout=60,
    )
    tags = [line.split("refs/tags/")[1] for line in done.stdout.splitlines()]
    return sorted(tags, key=_version_key, reverse=True)


def _version_key(tag: str) -> tuple[int, ...]:
    return tuple(int(part) for part in tag.removeprefix("desktop-v").split("."))


def _release_list() -> list[dict[str, Any]]:
    headers = {"Accept": "application/json"}
    if "GITHUB_TOKEN" in os.environ:  # set in GitHub Actions: its address is shared
        headers["Authorization"] = f"Bearer {os.environ['GITHUB_TOKEN']}"
    request = urllib.request.Request(RELEASES_URL, headers=headers)
    with urllib.request.urlopen(request, timeout=30) as response:
        listing: list[dict[str, Any]] = json.load(response)
    return listing


def _newest_listed(listing: list[dict[str, Any]]) -> tuple[str, str] | None:
    """The first desktop release in the list that has a wheel: (tag, wheel)."""
    for release in listing:
        wheels = [a["name"] for a in release["assets"] if a["name"].endswith(".whl")]
        if release["tag_name"].startswith("desktop-v") and wheels and not release["draft"]:
            return release["tag_name"], wheels[0]
    return None


def published_release(wait: float = LIST_WAIT, every: float = 10.0) -> tuple[str, str]:
    """The newest published desktop release, pre-release or not: (tag, wheel).

    GitHub caches its release list for up to 60 seconds, and the release workflow needs
    a little while after a tag is pushed. So when the list does not yet show the newest
    pushed desktop-v* tag, ask again every `every` seconds, for up to `wait` seconds,
    before failing (DECISIONS 2026-12-15, M0)."""
    tags = _released_tags()
    assert tags, f"no desktop-v* tag is pushed to {REPOSITORY}"
    deadline = time.monotonic() + wait
    while True:
        found = _newest_listed(_release_list())
        if found is not None and found[0] == tags[0]:
            return found
        if time.monotonic() >= deadline:
            pytest.fail(
                f"after {wait:.0f} seconds, GitHub's release list still shows "
                f"{found[0] if found else 'no desktop release'}, not {tags[0]}, the newest "
                f"desktop-v* tag (has its release workflow failed?)"
            )
        time.sleep(every)


@pytest.mark.network
def test_this_install_sh_works_with_the_published_release(home: Path) -> None:
    """install.sh on main must work with the latest published desktop release (CLAUDE.md).
    This runs this install.sh as users get it, against GitHub's real list of releases."""
    require_network()
    require_network(GITHUB_API, NO_GITHUB)
    tag, wheel = published_release()
    program = home / ".local" / "bin" / "thrums"

    result = run(home)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "Thrums is installed." in result.stdout
    version = installed_version(home)
    assert version == tag.removeprefix("desktop-v")
    assert wheel == f"thrums-{version}-py3-none-any.whl"
    window_opens(home)

    gone = run(home, "--uninstall")
    assert gone.returncode == 0, gone.stdout + gone.stderr
    assert not program.exists()


@pytest.mark.network
def test_asking_for_the_gui_extra_of_0_9_0_only_warns(home: Path) -> None:
    """0.9.0 has Qt built in and no "gui" extra. Asking for the extra must not fail."""
    require_network()
    require_network(GITHUB_API, NO_GITHUB)
    done = subprocess.run(
        ["uv", "tool", "install", f"thrums[gui] @ {RELEASE_0_9_0}"],
        env={
            **os.environ,
            "HOME": str(home),
            "UV_CACHE_DIR": _uv_cache(),
            "UV_PYTHON": str(Path(sys.base_prefix) / "bin" / "python3"),
            "UV_NO_PROGRESS": "1",
        },
        capture_output=True,
        text=True,
        timeout=600,
        check=False,
    )
    assert done.returncode == 0, done.stderr
    assert "does not have an extra named `gui`" in done.stderr
    assert installed_version(home) == "0.9.0"
    window_opens(home)


@pytest.mark.network
def test_updating_a_0_9_0_install_keeps_the_window(
    home: Path, tmp_path: Path, built_wheel: Path
) -> None:
    """A computer set up by 0.9.0's own installer (which asked for no extra) is updated by
    this install.sh to a release where Qt comes only with the gui extra."""
    require_network()
    require_network(GITHUB_API, NO_GITHUB)
    old_script = tmp_path / "install-0.9.0.sh"
    with urllib.request.urlopen(INSTALL_SH_0_9_0, timeout=30) as response:
        old_script.write_bytes(response.read())

    first = run(home, source=RELEASE_0_9_0, script=old_script)
    assert first.returncode == 0, first.stdout + first.stderr
    assert installed_version(home) == "0.9.0"
    assert installed_extras(home) == []
    window_opens(home)

    listing = releases(
        tmp_path,
        "update",
        (
            "desktop-v9.9",
            False,
            [{"name": built_wheel.name, "browser_download_url": built_wheel.as_uri()}],
        ),
    )
    second = run(home, releases=listing)
    assert second.returncode == 0, second.stdout + second.stderr
    assert "Step 2 of 3: updating Thrums" in second.stdout
    assert installed_version(home) == thrums_version()
    assert installed_extras(home) == ["gui"]
    window_opens(home)


@pytest.mark.network
def test_the_computers_own_python_is_used_when_new_enough(
    home: Path, tmp_path: Path, built_wheel: Path
) -> None:
    require_network()
    listing = releases(
        tmp_path,
        "own-python",
        (
            "desktop-v9.9",
            False,
            [{"name": built_wheel.name, "browser_download_url": built_wheel.as_uri()}],
        ),
    )
    result = run(home, releases=listing, path=bare_path(tmp_path, PYTHON), pick_python=False)
    assert result.returncode == 0, result.stdout + result.stderr
    assert not (home / ".local" / "share" / "uv" / "python").exists()  # nothing downloaded
    used = subprocess.run(
        [str(tool_python(home)), "-c", "import sys; print(sys.base_prefix)"],
        capture_output=True,
        text=True,
        check=True,
    )
    assert Path(used.stdout.strip()).resolve() == Path(sys.base_prefix).resolve()


@pytest.mark.network
def test_python_is_downloaded_when_the_computer_has_none_new_enough(
    home: Path, tmp_path: Path, built_wheel: Path
) -> None:
    """No Python on PATH at all: uv downloads one into the home folder (about 30 MB)."""
    require_network()
    listing = releases(
        tmp_path,
        "no-python",
        (
            "desktop-v9.9",
            False,
            [{"name": built_wheel.name, "browser_download_url": built_wheel.as_uri()}],
        ),
    )
    result = run(home, releases=listing, path=bare_path(tmp_path, None), pick_python=False)
    assert result.returncode == 0, result.stdout + result.stderr
    downloaded = home / ".local" / "share" / "uv" / "python"
    assert any(downloaded.glob("cpython-3.*")), "uv did not download Python"
    used = subprocess.run(
        [str(tool_python(home)), "-c", "import sys; print(sys.base_prefix, *sys.version_info[:2])"],
        capture_output=True,
        text=True,
        check=True,
    )
    prefix, major, minor = used.stdout.split()
    assert Path(prefix).resolve().is_relative_to(downloaded.resolve())
    # A Python Thrums supports, not simply the newest (uv ignores upper bounds).
    assert SpecifierSet(install_sh_pythons()).contains(f"{major}.{minor}")
    window_opens(home)


def install_sh_pythons() -> str:
    line = next(x for x in SCRIPT.read_text().splitlines() if x.startswith("PYTHONS="))
    return line.removeprefix("PYTHONS=").strip('"')


def test_install_sh_asks_for_the_pythons_thrums_supports() -> None:
    project = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]
    assert install_sh_pythons() == project["requires-python"]


def _listing(*tags: str) -> list[dict[str, Any]]:
    return [
        {"tag_name": t, "draft": False, "assets": [{"name": f"thrums-{t[9:]}-py3-none-any.whl"}]}
        for t in tags
    ]


def test_a_stale_release_list_is_asked_again_until_it_catches_up(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    answers = [_listing("desktop-v0.9.0"), _listing("desktop-v0.9.0"), _listing("desktop-v0.10.0")]
    monkeypatch.setattr(sys.modules[__name__], "_released_tags", lambda: ["desktop-v0.10.0"])
    monkeypatch.setattr(sys.modules[__name__], "_release_list", lambda: answers.pop(0))
    assert published_release(wait=5, every=0) == (
        "desktop-v0.10.0",
        "thrums-0.10.0-py3-none-any.whl",
    )
    assert answers == []


def test_a_release_list_that_never_catches_up_fails_and_says_why(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(sys.modules[__name__], "_released_tags", lambda: ["desktop-v0.10.0"])
    monkeypatch.setattr(sys.modules[__name__], "_release_list", lambda: _listing("desktop-v0.9.0"))
    with pytest.raises(
        pytest.fail.Exception, match=re.escape("still shows desktop-v0.9.0, not desktop-v0.10.0")
    ):
        published_release(wait=0.05, every=0.01)


def test_tags_are_ordered_by_version_not_by_text() -> None:
    tags = ["desktop-v0.9.0", "desktop-v0.10.0", "desktop-v1.0"]
    assert sorted(tags, key=_version_key, reverse=True)[0] == "desktop-v1.0"
    assert _version_key("desktop-v0.10.0") > _version_key("desktop-v0.9.0")
