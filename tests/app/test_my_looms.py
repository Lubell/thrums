"""Saving looms to My Looms (user presets)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from thrums.app import my_looms
from thrums.core.loom import LoomProfile, LoomType, load_presets
from thrums.core.model import ControlMode, ShedType
from thrums.core.schema import schema_errors
from thrums.resources import LOOM_PRESETS_DIR


def test_saved_loom_appears_in_the_library(tmp_path: Path) -> None:
    profile = LoomProfile.of_type(
        LoomType.FLOOR_COUNTERMARCH, 8, 10, name="My Glimåkra", weaving_width_cm=100.0
    )
    saved, path = my_looms.save(profile, tmp_path)
    assert path == tmp_path / "my-glimakra.json"
    assert saved.preset_id == "my-looms/my-glimakra"
    library = load_presets(LOOM_PRESETS_DIR, tmp_path)
    assert library.warnings == []
    preset = library.get("my-looms/my-glimakra")
    assert preset is not None
    assert preset.manufacturer == my_looms.MY_LOOMS
    assert preset.to_profile() == saved
    assert not preset.verified


def test_saved_file_passes_the_preset_schema(tmp_path: Path) -> None:
    profile = LoomProfile("Odd", LoomType.CUSTOM, 6, None, ControlMode.LIFTPLAN, ShedType.SINKING)
    _, path = my_looms.save(profile, tmp_path)
    assert schema_errors(json.loads(path.read_text(encoding="utf-8")), "loom-preset") == []


def test_saving_again_replaces_the_same_file(tmp_path: Path) -> None:
    a = LoomProfile.of_type(LoomType.TABLE, 8, name="Bench loom")
    my_looms.save(a, tmp_path)
    my_looms.save(LoomProfile.of_type(LoomType.TABLE, 12, name="Bench loom"), tmp_path)
    assert len(list(tmp_path.glob("*.json"))) == 1
    preset = load_presets(None, tmp_path).get("my-looms/bench-loom")
    assert preset is not None
    assert preset.profile.num_shafts == 12


def test_a_loom_needs_a_name(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="name"):
        my_looms.save(LoomProfile.of_type(LoomType.TABLE, 8, name="  "), tmp_path)
