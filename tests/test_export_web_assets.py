"""The web app's fonts, paper texture and licenses (web/public/assets/) are generated
from thrums/resources by scripts/export_web_assets.py and never edited by hand
(MOBILE-SPEC section 5)."""

from __future__ import annotations

import importlib.util
import json
import shutil
import sys
from pathlib import Path
from types import ModuleType

import pytest

from thrums.ui.theme import Fonts

ROOT = Path(__file__).resolve().parents[1]


def _load() -> ModuleType:
    path = ROOT / "scripts" / "export_web_assets.py"
    spec = importlib.util.spec_from_file_location("export_web_assets", path)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["export_web_assets"] = module
    spec.loader.exec_module(module)
    return module


export_web_assets = _load()


def test_the_web_assets_are_up_to_date() -> None:
    assert export_web_assets.problems() == []
    assert export_web_assets.main(["--check"]) == 0


def test_every_interface_font_is_there_as_woff2() -> None:
    data = json.loads(export_web_assets.MANIFEST.read_text(encoding="utf-8"))
    families = {entry["family"] for entry in data["fonts"]}
    fonts = Fonts()
    assert families == {fonts.ui, fonts.heading, fonts.numerals}
    for entry in data["fonts"]:
        assert (export_web_assets.TARGET / entry["file"]).read_bytes()[:4] == b"wOF2"


def test_the_font_licenses_ship_with_the_fonts() -> None:
    licenses = export_web_assets.TARGET / "licenses"
    assert (licenses / "IBM-Plex-OFL.txt").exists()
    assert (licenses / "Fraunces-OFL.txt").exists()


def test_a_changed_source_or_output_is_found(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    target = tmp_path / "assets"
    shutil.copytree(export_web_assets.TARGET, target, dirs_exist_ok=True)
    monkeypatch.setattr(export_web_assets, "TARGET", target)
    monkeypatch.setattr(export_web_assets, "MANIFEST", target / "assets.json")
    assert export_web_assets.problems() == []
    (target / "textures" / "paper-grain.png").write_bytes(b"not the texture")
    (target / "fonts" / "IBMPlexMono-Regular.woff2").unlink()
    found = export_web_assets.problems()
    assert "textures/paper-grain.png: not the file recorded" in found
    assert "fonts/IBMPlexMono-Regular.woff2: missing" in found
