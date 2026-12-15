"""Settings file: versioned, validated, defaults on damage (SPEC 14.3)."""

from __future__ import annotations

import json
import logging
from pathlib import Path

import pytest

from thrums.app import settings as s
from thrums.convention import EUROPEAN, Convention
from thrums.core.model import ShedType


def test_defaults_when_missing() -> None:
    assert not s.settings_path().exists()
    assert s.load() == s.Settings()


def test_round_trip(tmp_path: Path) -> None:
    custom = Convention(False, False, True, ShedType.SINKING)
    original = s.Settings(theme="dark", convention=custom, drawdown="color", grain=False, cell=24)
    original.add_recent(tmp_path / "a.thrums")
    s.save(original)
    data = json.loads(s.settings_path().read_text(encoding="utf-8"))
    assert data["version"] == s.SETTINGS_VERSION
    assert s.load() == original


def test_settings_live_in_the_config_folder(isolated_xdg: Path) -> None:
    assert s.settings_path() == isolated_xdg / "config" / "thrums" / "settings.json"


@pytest.mark.parametrize("text", ["{not json", "", "[1, 2]", '"text"', "null"])
def test_damaged_file_gives_defaults(text: str, caplog: pytest.LogCaptureFixture) -> None:
    path = s.settings_path()
    path.parent.mkdir(parents=True)
    path.write_text(text, encoding="utf-8")
    with caplog.at_level(logging.WARNING):
        assert s.load() == s.Settings()
    assert caplog.records


def test_bad_values_fall_back_one_by_one(caplog: pytest.LogCaptureFixture) -> None:
    data = s.to_dict(s.Settings(theme="dark", convention=EUROPEAN))
    data.update(cell=500, grain="yes", drawdown="plaid", recent=["a", 3], strong_every=True)
    data["future_setting"] = 1  # unknown keys are ignored
    with caplog.at_level(logging.WARNING):
        loaded, warnings = s.from_dict(data)
    assert loaded.theme == "dark"
    assert loaded.convention == EUROPEAN
    assert loaded.cell == s.DEFAULT_CELL
    assert loaded.grain is True
    assert loaded.drawdown == "ink"
    assert loaded.recent == []
    assert loaded.strong_every == 4
    assert len(warnings) == 5


def test_bad_convention_falls_back() -> None:
    loaded, warnings = s.from_dict({"convention": {"threading_above": "no"}})
    assert loaded.convention == s.Settings().convention
    assert warnings


def test_recent_is_capped_and_deduplicated(tmp_path: Path) -> None:
    st = s.Settings()
    for i in range(15):
        st.add_recent(tmp_path / f"{i}.thrums")
    st.add_recent(tmp_path / "3.thrums")
    assert len(st.recent) == s.MAX_RECENT
    assert st.recent[0].endswith("3.thrums")
    assert len(set(st.recent)) == len(st.recent)


def test_warnings_and_last_loom_round_trip(tmp_path: Path) -> None:
    path = tmp_path / "settings.json"
    s.save(s.Settings(show_warnings=False, last_loom="generic/table-8s"), path)
    loaded = s.load(path)
    assert loaded.show_warnings is False
    assert loaded.last_loom == "generic/table-8s"


def test_bad_warnings_and_last_loom_fall_back() -> None:
    loaded, warnings = s.from_dict({"show_warnings": "yes", "last_loom": 7})
    assert loaded.show_warnings is True
    assert loaded.last_loom is None
    assert len(warnings) == 2


def test_units_and_sett_margin_round_trip_and_fall_back() -> None:
    settings = s.Settings(units="imperial", sett_margin=0.3)
    loaded, warnings = s.from_dict(s.to_dict(settings))
    assert (loaded.units, loaded.sett_margin, warnings) == ("imperial", 0.3, [])
    loaded, warnings = s.from_dict({"units": "furlongs", "sett_margin": 5})
    assert (loaded.units, loaded.sett_margin) == ("metric", s.DEFAULT_SETT_MARGIN)
    assert len(warnings) == 2


def test_text_size_is_remembered_and_falls_back(tmp_path: Path) -> None:
    path = tmp_path / "settings.json"
    s.save(s.Settings(text_size="larger"), path)
    loaded = s.load(path)
    assert loaded.text_size == "larger"
    assert loaded.text_scale == 1.5
    assert s.Settings().text_scale == 1.0
    bad, warnings = s.from_dict({"text_size": "huge"})
    assert bad.text_size == "normal"
    assert len(warnings) == 1
