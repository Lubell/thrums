"""Saving to My Yarns (stage 9)."""

from __future__ import annotations

import dataclasses
import json
from pathlib import Path

import pytest

from thrums.app import my_yarns
from thrums.core.schema import schema_errors
from thrums.core.yarn import Fiber, Yarn, load_yarn_file, load_yarns
from thrums.resources import BUILTIN_YARNS


def test_new_yarn_gets_its_file_and_overrides_nothing(tmp_path: Path) -> None:
    y = Yarn(id="my-yarns/rug-wool", name="Rug wool", fiber=Fiber.WOOL, wpi=8.0, source="measured")
    saved, path = my_yarns.save(y, tmp_path)
    assert path == tmp_path / "rug-wool.json"
    assert schema_errors(json.loads(path.read_text(encoding="utf-8")), "yarn") == []
    assert load_yarn_file(path) == [saved]


def test_measured_builtin_yarn_overrides_the_builtin(tmp_path: Path) -> None:
    library = load_yarns(BUILTIN_YARNS, None)
    base = library.get("generic/linen-16-2")
    assert base is not None
    measured = dataclasses.replace(base, wpi=22.0, source="measured by me")
    _, path = my_yarns.save(measured, tmp_path)
    assert path.name == "generic--linen-16-2.json"
    library = load_yarns(BUILTIN_YARNS, tmp_path)
    assert library.get("generic/linen-16-2") == measured
    assert not library.is_builtin("generic/linen-16-2")


def test_unsourced_figures_are_refused(tmp_path: Path) -> None:
    y = Yarn(id="my-yarns/x", name="X", fiber=Fiber.WOOL, wpi=8.0)
    with pytest.raises(ValueError, match="need a source"):
        my_yarns.save(y, tmp_path)
    assert not list(tmp_path.iterdir())
