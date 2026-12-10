"""Bundled data files: loom presets, JSON Schemas, fonts, icons, textures, licenses."""

from __future__ import annotations

from pathlib import Path

RESOURCES_DIR = Path(__file__).parent
SCHEMAS_DIR = RESOURCES_DIR / "schemas"
LOOM_PRESETS_DIR = RESOURCES_DIR / "presets" / "looms"
YARNS_DIR = RESOURCES_DIR / "yarns"
BUILTIN_YARNS = YARNS_DIR / "builtin.json"
FONTS_DIR = RESOURCES_DIR / "fonts"
ICONS_DIR = RESOURCES_DIR / "icons"
TEXTURES_DIR = RESOURCES_DIR / "textures"
LICENSES_DIR = RESOURCES_DIR / "licenses"
DESKTOP_DIR = RESOURCES_DIR / "desktop"
