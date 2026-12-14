"""Shared pytest configuration.

Hypothesis profiles (SPEC 14.1):
  default   modest example counts, used by scripts/check.sh
  thorough  longer runs: pytest --hypothesis-profile=thorough

Reproducing a Hypothesis failure (DECISIONS 2026-12-14):
  - every failure prints a ``@reproduce_failure(...)`` line; add it to the test to
    replay that exact case;
  - scripts/check.sh picks a seed, prints it, and passes ``--hypothesis-seed``; rerun
    with ``THRUMS_HYPOTHESIS_SEED=<seed> scripts/check.sh`` (or pass the same
    ``--hypothesis-seed`` to pytest) to repeat the whole run;
  - the default profile keeps no example database, so a run depends only on its seed
    and not on what earlier runs found.
"""

from __future__ import annotations

import logging
import os
from collections.abc import Iterator
from pathlib import Path

import pytest
from hypothesis import HealthCheck, settings

# GUI tests always run headless.
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

settings.register_profile(
    "default",
    max_examples=50,
    deadline=None,
    suppress_health_check=[HealthCheck.too_slow],
    database=None,
    print_blob=True,
)
settings.register_profile(
    "thorough",
    max_examples=2000,
    deadline=None,
    suppress_health_check=[HealthCheck.too_slow],
    print_blob=True,
)
settings.load_profile("default")


@pytest.fixture(autouse=True)
def isolated_xdg(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Point XDG config and state folders at a temp dir so tests never touch real user files."""
    home = tmp_path / "xdg"
    monkeypatch.setenv("XDG_CONFIG_HOME", str(home / "config"))
    monkeypatch.setenv("XDG_STATE_HOME", str(home / "state"))
    return home


@pytest.fixture(autouse=True)
def restore_log_handlers() -> Iterator[None]:
    """Remove log handlers a test added (for example the GUI's log file)."""
    root = logging.getLogger()
    before = list(root.handlers)
    level = root.level
    yield
    for handler in list(root.handlers):
        if handler not in before:
            root.removeHandler(handler)
            handler.close()
    root.setLevel(level)


def pytest_report_header(config: pytest.Config) -> str:
    seed = config.getoption("hypothesis_seed", None)
    if seed is None:
        return "hypothesis seed: random (failures print @reproduce_failure)"
    return f"hypothesis seed: {seed} (rerun with --hypothesis-seed={seed})"


def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addoption(
        "--update-snapshots",
        action="store_true",
        default=False,
        help="rewrite reference images in tests/ui/snapshots/ instead of comparing (SPEC 14.1)",
    )
