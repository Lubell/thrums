"""Check a built Thrums wheel before it is released (DECISIONS 2026-12-15, releases).

    python scripts/check_wheel.py dist/thrums-1.0-py3-none-any.whl [--tag desktop-v1.0]

The wheel must hold the desktop app's package, thrums/, and its metadata, and nothing
else: never web/, tests, docs or compiled caches. With --tag, the wheel's version must be
the tag's ("desktop-v1.0" releases version 1.0). Prints each problem and exits 1 if there
are any. Standard library only, so the release workflow can run it with any Python.
"""

from __future__ import annotations

import argparse
import re
import sys
import zipfile
from pathlib import Path

TAG_PREFIX = "desktop-v"
# Files the installed app cannot do without; install.sh reads resources/desktop.
REQUIRED = (
    "thrums/__init__.py",
    "thrums/cli.py",
    "thrums/bridge.py",  # the web app calls Thrums through it (MOBILE-SPEC section 4)
    "thrums/core/__init__.py",
    "thrums/io/__init__.py",
    "thrums/app/__init__.py",
    "thrums/ui/__init__.py",
    "thrums/resources/desktop/thrums.desktop",
    "thrums/resources/desktop/thrums.xml",
    "thrums/resources/desktop/thrums.svg",
)
WHEEL_NAME = re.compile(r"^thrums-(?P<version>[^-]+)-py3-none-any\.whl$")


def wheel_problems(path: Path, tag: str | None = None) -> list[str]:
    """Everything wrong with the wheel at `path`, in plain words; empty if it is fine."""
    match = WHEEL_NAME.match(path.name)
    if match is None:
        return [f"{path.name}: not named like a Thrums wheel (thrums-VERSION-py3-none-any.whl)"]
    version = match["version"]
    problems = []
    if tag is not None:
        if not tag.startswith(TAG_PREFIX):
            problems.append(f"tag {tag} does not start with {TAG_PREFIX}")
        elif tag.removeprefix(TAG_PREFIX) != version:
            problems.append(
                f"tag {tag} is for version {tag.removeprefix(TAG_PREFIX)}, "
                f"but the wheel is version {version} (thrums/__init__.py)"
            )
    with zipfile.ZipFile(path) as archive:
        names = archive.namelist()
        entry_points = ""
        info = f"thrums-{version}.dist-info/"
        if info + "entry_points.txt" in names:
            entry_points = archive.read(info + "entry_points.txt").decode()
    for name in names:
        if not (name.startswith("thrums/") or name.startswith(info)):
            problems.append(f"{name}: only thrums/ belongs in the wheel")
        elif "__pycache__/" in name or name.endswith((".pyc", ".pyo")):
            problems.append(f"{name}: compiled cache files do not belong in the wheel")
    problems += [f"{name}: missing" for name in REQUIRED if name not in names]
    if "thrums = thrums.cli:main" not in entry_points:
        problems.append("the thrums command (thrums = thrums.cli:main) is not declared")
    return problems


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("wheel", type=Path)
    parser.add_argument("--tag", help="the release tag, such as desktop-v1.0")
    args = parser.parse_args(argv)
    problems = wheel_problems(args.wheel, args.tag)
    for problem in problems:
        print(problem)
    if not problems:
        print(f"{args.wheel.name}: fine")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
