"""web/src/theme.json is generated from thrums/ui/theme.py and never edited by hand
(MOBILE-SPEC section 5)."""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path
from types import ModuleType

from thrums.ui.theme import EVENING, LIGHT

ROOT = Path(__file__).resolve().parents[1]


def _load() -> ModuleType:
    path = ROOT / "scripts" / "export_theme.py"
    spec = importlib.util.spec_from_file_location("export_theme", path)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["export_theme"] = module
    spec.loader.exec_module(module)
    return module


export_theme = _load()


def test_theme_json_is_up_to_date() -> None:
    target = ROOT / "web" / "src" / "theme.json"
    assert target.read_text(encoding="utf-8") == export_theme.theme_json(), (
        "web/src/theme.json is out of date: run scripts/export_theme.py"
    )
    assert export_theme.main(["--check"]) == 0


def test_theme_json_carries_both_themes() -> None:
    data = json.loads(export_theme.theme_json())
    assert data["themes"]["light"]["colors"]["paper"] == LIGHT.colors.paper
    assert data["themes"]["dark"]["colors"]["ink"] == EVENING.colors.ink
    assert data["themes"]["light"]["fonts"]["ui"] == "IBM Plex Sans"
    assert data["contrast"]["text"] == 4.5
    assert "Do not edit" in data["_note"]
