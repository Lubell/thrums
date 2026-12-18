"""Files written by older Thrums still open (tests/fixtures/formats/README.md).

Every file format version has a permanent fixture written by the Thrums that first
wrote it. When a format version goes up, add a fixture for the new version written
by that stage's code; the coverage tests below fail until it exists.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest

from tests.helpers import FIXTURES_DIR, load_fixture
from thrums.app import settings as app_settings
from thrums.convention import EUROPEAN
from thrums.core.drawdown import compute_drawdown, woven_drawdown
from thrums.core.loom import PRESET_SCHEMA_VERSION, LoomType, load_preset_file
from thrums.core.model import QuantityPlan, ShedType
from thrums.core.sett import Structure
from thrums.core.yarn import YARN_SCHEMA_VERSION, CountSystem, load_yarn_file
from thrums.io.native import CURRENT_VERSION, file_version, load
from thrums.io.wif import load_wif

FORMATS = FIXTURES_DIR / "formats"
YARN_ID = "generic/cotton-8-2-unmercerized"


def _draft_fixture(version: int) -> Path:
    return FORMATS / f"draft-v{version}.thrums"


def test_every_draft_format_version_has_a_fixture() -> None:
    missing = [v for v in range(1, CURRENT_VERSION + 1) if not _draft_fixture(v).is_file()]
    assert missing == [], f"add a fixture written by the Thrums of format version(s) {missing}"


def test_every_other_file_version_has_a_fixture() -> None:
    for name, current in (
        ("settings", app_settings.SETTINGS_VERSION),
        ("yarn", YARN_SCHEMA_VERSION),
        ("loom-preset", PRESET_SCHEMA_VERSION),
    ):
        for version in range(1, current + 1):
            assert (FORMATS / f"{name}-v{version}.json").is_file(), f"{name} version {version}"


@pytest.mark.parametrize("version", range(1, CURRENT_VERSION + 1))
def test_old_draft_files_open(version: int) -> None:
    path = _draft_fixture(version)
    assert file_version(path) == version
    draft = load(path)
    reference = load_fixture("point_twill")
    assert draft.meta.title == "Format fixture"
    assert draft.meta.author == "Thrums test suite"
    assert draft.loom == reference.draft.loom
    np.testing.assert_array_equal(woven_drawdown(draft), reference.expected)
    np.testing.assert_array_equal(compute_drawdown(draft), reference.expected)
    assert [p.color for p in draft.palette] == [p.color for p in reference.draft.palette]

    if version >= 2:
        assert list(draft.yarns) == [YARN_ID]
        count = draft.yarns[YARN_ID].count
        assert count is not None
        assert count.system is CountSystem.COTTON
        assert draft.palette[0].yarn_id == YARN_ID
        assert (draft.sett_epcm, draft.ppcm, draft.structure) == (8.0, 7.5, Structure.TWILL)
    else:
        assert draft.yarns == {}
        assert (draft.sett_epcm, draft.ppcm, draft.structure) == (None, None, None)

    if version >= 3:
        assert draft.drawing is not None
        np.testing.assert_array_equal(draft.drawing, reference.expected)
    else:
        assert draft.drawing is None

    if version >= 4:
        assert (draft.plan.finished_length_cm, draft.plan.pieces) == (180.0, 2)
        assert draft.plan.extra_per_piece_cm == 10.0
    else:
        assert draft.plan == QuantityPlan()

    if version >= 2:
        yarn = draft.yarns[YARN_ID]
        if version >= 5:
            assert yarn.link == "https://example.com/yarns/cotton-8-2"
            assert yarn.put_up is not None
            assert (yarn.put_up.grams, yarn.put_up.length, yarn.put_up.unit) == (
                453.59237,
                3360,
                "yd",
            )
            assert yarn.weight_class == "Test weight class"
        else:
            assert (yarn.link, yarn.put_up, yarn.weight_class) == (None, None, None)


def test_old_settings_file_loads_without_warnings() -> None:
    data = json.loads((FORMATS / "settings-v1.json").read_text(encoding="utf-8"))
    s, warnings = app_settings.from_dict(data)
    assert warnings == []
    assert (s.theme, s.convention, s.drawdown, s.grain) == ("dark", EUROPEAN, "color", False)
    assert (s.cell, s.strong_every, s.sidebar) == (24, 8, False)
    assert s.recent == ["/home/weaver/scarf.thrums"]


def test_old_loom_preset_file_loads() -> None:
    (preset,) = load_preset_file(FORMATS / "loom-preset-v1.json")
    p = preset.profile
    assert preset.display_name == "My countermarch"
    assert (p.loom_type, p.num_shafts, p.num_treadles) == (LoomType.FLOOR_COUNTERMARCH, 8, 10)
    assert (p.shed_type, p.weaving_width_cm) == (ShedType.RISING, 100.0)


def test_old_yarn_file_loads() -> None:
    (yarn,) = load_yarn_file(FORMATS / "yarn-v1.json")
    assert (yarn.id, yarn.name, yarn.wpi) == ("my-yarns/cotton-8-2", "My 8/2 cotton", None)
    assert yarn.count is not None
    assert (yarn.count.system, yarn.count.singles, yarn.count.ply) == (CountSystem.COTTON, 8, 2)


def test_yarn_file_version_2_loads() -> None:
    (yarn,) = load_yarn_file(FORMATS / "yarn-v2.json")
    assert (yarn.id, yarn.link, yarn.weight_class) == (
        "my-yarns/cotton-8-2",
        "https://example.com/yarns/cotton-8-2",
        "Test weight class",
    )
    assert yarn.put_up is not None
    # One pound at 3360 yd is 8/2 cotton: the put-up and the count agree.
    assert yarn.put_up.meters_per_kg() == pytest.approx(yarn.meters_per_kg())


def test_wif_written_by_stage_12_keeps_its_private_draft() -> None:
    draft, notes = load_wif(FORMATS / "wif-from-thrums-stage-12.wif")
    assert notes == []
    reference = load_fixture("point_twill")
    np.testing.assert_array_equal(woven_drawdown(draft), reference.expected)
    # Only the private section carries yarns and the drawing.
    assert list(draft.yarns) == [YARN_ID]
    assert draft.drawing is not None
    assert draft.meta.title == "Format fixture"
