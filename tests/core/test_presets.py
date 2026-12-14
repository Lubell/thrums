"""Loom presets: bundled set, schema, variants, overrides, corrupt files."""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

import pytest

from thrums.core.loom import (
    LoomType,
    PresetError,
    iter_named_without_source,
    load_preset_file,
    load_presets,
    preset_to_dict,
    presets_from_dict,
)
from thrums.core.model import ControlMode, ShedType
from thrums.core.schema import schema_errors
from thrums.resources import LOOM_PRESETS_DIR

BUNDLED = sorted(LOOM_PRESETS_DIR.glob("*.json"))

EXAMPLE: dict[str, Any] = {
    "schema": "thrums-loom-preset",
    "schema_version": 1,
    "id": "example-co/standard-8s-10t-100",
    "display_name": "Example Co Standard, 8 shafts, 100 cm",
    "manufacturer": "Example Co",
    "model": "Standard",
    "loom_type": "FLOOR_COUNTERMARCH",
    "shed_type": "RISING",
    "num_shafts": 8,
    "num_treadles": 10,
    "max_treadles_per_pick": 2,
    "max_dobby_bars": None,
    "weaving_width_cm": 100,
    "heddles_per_shaft": None,
    "variants": [
        {"suffix": "120 cm", "weaving_width_cm": 120},
        {"suffix": "4 shafts", "num_shafts": 4, "num_treadles": 6},
    ],
    "upgradable_to": {"num_shafts": [12, 16]},
    "source_url": "https://example.com/standard",
    "verified": False,
    "contributed_by": "",
    "notes": "",
    "discontinued": False,
}


def example(**changes: Any) -> dict[str, Any]:
    data = copy.deepcopy(EXAMPLE)
    data.update(changes)
    return data


def write(directory: Path, name: str, data: Any) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / name
    path.write_text(data if isinstance(data, str) else json.dumps(data), encoding="utf-8")
    return path


# ---------------------------------------------------------------- bundled set


@pytest.mark.parametrize("path", BUNDLED, ids=lambda p: p.name)
def test_bundled_preset_passes_schema(path: Path) -> None:
    data = json.loads(path.read_text(encoding="utf-8"))
    assert schema_errors(data, "loom-preset") == []
    assert load_preset_file(path, builtin=True)


def test_bundled_library_loads_without_warnings() -> None:
    library = load_presets(LOOM_PRESETS_DIR, None)
    assert library.warnings == []


def test_generic_presets_present() -> None:
    library = load_presets(LOOM_PRESETS_DIR, None)
    want = {
        ("FLOOR_JACK", 4, 6),
        ("FLOOR_COUNTERBALANCE", 4, 6),
        ("FLOOR_COUNTERMARCH", 8, 10),
        ("TABLE", 8, None),
        ("DOBBY_MECHANICAL", 16, None),
        ("DOBBY_COMPUTER", 24, None),
        ("DOBBY_COMPUTER", 32, None),
    }
    have = {
        (p.profile.loom_type.value, p.profile.num_shafts, p.profile.num_treadles)
        for p in library.presets.values()
        if p.is_generic
    }
    assert want <= have
    dobby = library.filter(loom_type=LoomType.DOBBY_MECHANICAL)[0]
    assert dobby.profile.max_dobby_bars == 40


def test_generic_floor_looms_allow_two_treadles() -> None:
    library = load_presets(LOOM_PRESETS_DIR, None)
    for p in library.presets.values():
        if p.profile.control_mode is ControlMode.TREADLE:
            assert p.profile.max_treadles_per_pick == 2, p.id


def test_every_named_bundled_preset_has_source_url() -> None:
    library = load_presets(LOOM_PRESETS_DIR, None)
    assert iter_named_without_source(library.presets.values()) == []


def test_bundled_presets_are_unverified_unless_confirmed() -> None:
    # Nothing bundled has been human-verified yet (DECISIONS 2026-12-08).
    library = load_presets(LOOM_PRESETS_DIR, None)
    assert not any(p.verified for p in library.presets.values())


def test_named_without_source_is_detected() -> None:
    presets = presets_from_dict(example(source_url=None))
    assert iter_named_without_source(presets) == presets


# ---------------------------------------------------------------- parsing and variants


def test_variant_expansion() -> None:
    presets = presets_from_dict(EXAMPLE)
    assert [p.id for p in presets] == [
        "example-co/standard-8s-10t-100",
        "example-co/standard-8s-10t-100-120-cm",
        "example-co/standard-8s-10t-100-4-shafts",
    ]
    base, wide, small = presets
    assert base.profile.weaving_width_cm == 100
    assert wide.profile.weaving_width_cm == 120
    assert wide.profile.num_shafts == 8  # not overridden
    assert small.profile.num_shafts == 4
    assert small.profile.num_treadles == 6
    assert small.profile.weaving_width_cm == 100
    assert small.display_name == "Example Co Standard, 8 shafts, 100 cm (4 shafts)"
    assert all(p.base_id == base.id for p in presets)
    assert base.upgradable_to == {"num_shafts": (12, 16)}


def test_variant_display_name_override() -> None:
    data = example(variants=[{"suffix": "120 cm", "display_name": "Standard 120"}])
    assert presets_from_dict(data)[1].display_name == "Standard 120"


def test_profile_from_preset() -> None:
    preset = presets_from_dict(EXAMPLE)[0]
    profile = preset.to_profile()
    assert profile.preset_id == preset.id
    assert profile.name == preset.display_name
    assert profile.control_mode is ControlMode.TREADLE
    assert profile.shed_type is ShedType.RISING
    assert preset.to_profile("My loom").name == "My loom"


def test_duplicate_variant_ids_rejected() -> None:
    data = example(variants=[{"suffix": "120 cm"}, {"suffix": "120-cm"}])
    with pytest.raises(PresetError, match="two variants would both be called"):
        presets_from_dict(data)


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"num_shafts": 80}, "num_shafts"),
        ({"id": "Bad Id"}, "id"),
        ({"loom_type": "RIGID_HEDDLE"}, "loom_type"),
        ({"schema_version": 2}, "schema_version"),
        ({"surprise": 1}, "surprise"),
        ({"source_url": "example.com"}, "source_url"),
        ({"loom_type": "CUSTOM"}, "control_mode"),
    ],
)
def test_schema_rejects(changes: dict[str, Any], message: str) -> None:
    with pytest.raises(PresetError, match=message):
        presets_from_dict(example(**changes))


def test_variant_field_error_names_variant() -> None:
    data = example(variants=[{"suffix": "huge", "num_shafts": 100}])
    with pytest.raises(PresetError, match=r"variants\.1\.num_shafts"):
        presets_from_dict(data)


def test_semantic_errors() -> None:
    with pytest.raises(PresetError, match="does not match loom type"):
        presets_from_dict(example(control_mode="LIFTPLAN"))
    with pytest.raises(PresetError, match="needs at least 1 treadle"):
        presets_from_dict(example(num_treadles=None))
    with pytest.raises(PresetError, match="no treadles"):
        presets_from_dict(example(loom_type="TABLE"))
    with pytest.raises(PresetError, match="heddles_per_shaft lists 2 shafts"):
        presets_from_dict(example(heddles_per_shaft=[100, 100]))
    with pytest.raises(PresetError, match="only a mechanical dobby loom has a bar limit"):
        presets_from_dict(example(max_dobby_bars=20))
    with pytest.raises(PresetError, match="variant '4 shafts'"):
        presets_from_dict(example(heddles_per_shaft=[100] * 8))


def test_custom_preset_with_control_mode() -> None:
    p = presets_from_dict(
        example(loom_type="CUSTOM", control_mode="LIFTPLAN", num_treadles=None, variants=[])
    )[0]
    assert p.profile.control_mode is ControlMode.LIFTPLAN


def test_preset_to_dict_round_trip() -> None:
    for preset in presets_from_dict(EXAMPLE):
        again = presets_from_dict(preset_to_dict(preset))
        assert len(again) == 1
        assert again[0].profile == preset.profile
        assert again[0].display_name == preset.display_name


# ---------------------------------------------------------------- loading


def test_user_preset_overrides_builtin(tmp_path: Path) -> None:
    builtin, user = tmp_path / "builtin", tmp_path / "user"
    write(builtin, "a.json", EXAMPLE)
    write(user, "mine.json", example(display_name="Mine", variants=[], weaving_width_cm=90))
    library = load_presets(builtin, user)
    assert library.warnings == []
    base = library.presets["example-co/standard-8s-10t-100"]
    assert base.display_name == "Mine"
    assert not base.builtin
    # The user file has no variants, so the built-in variants go too.
    assert "example-co/standard-8s-10t-100-120-cm" not in library.presets


def test_corrupt_and_invalid_files_are_skipped_with_warnings(tmp_path: Path) -> None:
    user = tmp_path / "user"
    write(user, "broken.json", "{ not json")
    write(user, "invalid.json", example(id="example-co/other", num_shafts=1))
    write(user, "good.json", example(id="example-co/good", variants=[]))
    library = load_presets(LOOM_PRESETS_DIR, user)
    assert "example-co/good" in library.presets
    assert len(library.warnings) == 2
    assert any(
        "broken.json: the file is damaged and cannot be read (line 1" in w for w in library.warnings
    )
    assert any("invalid.json" in w and "num_shafts" in w for w in library.warnings)
    assert len([p for p in library.presets.values() if p.is_generic]) == 7


def test_duplicate_id_in_one_folder_keeps_first(tmp_path: Path) -> None:
    user = tmp_path / "user"
    write(user, "a.json", example(variants=[]))
    write(user, "b.json", example(variants=[], display_name="Second"))
    library = load_presets(None, user)
    assert library.presets["example-co/standard-8s-10t-100"].display_name == EXAMPLE["display_name"]
    assert any("b.json" in w and "already used by a.json" in w for w in library.warnings)


def test_missing_folders_are_fine(tmp_path: Path) -> None:
    library = load_presets(tmp_path / "nope", tmp_path / "also-nope")
    assert library.presets == {}
    assert library.warnings == []


def test_find_and_filter(tmp_path: Path) -> None:
    library = load_presets(LOOM_PRESETS_DIR, None)
    assert library.find("generic/table-8s") is not None
    found = library.find("generic TABLE loom, 8 SHAFTS")
    assert found is not None
    assert found.id == "generic/table-8s"
    assert library.find("nothing") is None
    eight = library.filter(shafts=8)
    assert {p.id for p in eight} == {"generic/countermarch-8s-10t", "generic/table-8s"}
    assert library.filter(manufacturer="generic") == library.filter(manufacturer="Generic")
    assert library.filter(manufacturer="Nobody") == []
