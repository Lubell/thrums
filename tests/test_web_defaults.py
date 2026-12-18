"""Values the web app mirrors from the shared Python code, kept the same."""

from __future__ import annotations

import re
from pathlib import Path

from thrums.core.model import default_palette

ROOT = Path(__file__).resolve().parents[1]


def test_web_knows_the_starting_colors() -> None:
    """A draft in the starting colors opens in the web app's Black and white drawdown;
    one with colors noted, in Color (DECISIONS 2026-12-17)."""
    source = (ROOT / "web" / "src" / "render" / "paint.ts").read_text(encoding="utf-8")
    found = re.search(r"DEFAULT_PALETTE_HEX = \[([^\]]*)\]", source)
    assert found is not None
    web = re.findall(r'"(#[0-9a-f]{6})"', found.group(1))
    desktop = [f"#{e.color.r:02x}{e.color.g:02x}{e.color.b:02x}" for e in default_palette()]
    assert web == desktop
