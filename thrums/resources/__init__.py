"""Bundled data files: loom presets, JSON Schemas, and (later) fonts, icons, yarns."""

from __future__ import annotations

from pathlib import Path

RESOURCES_DIR = Path(__file__).parent
SCHEMAS_DIR = RESOURCES_DIR / "schemas"
LOOM_PRESETS_DIR = RESOURCES_DIR / "presets" / "looms"
