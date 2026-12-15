"""The user guide website (scripts/build_site.py, zensical.toml; DECISIONS 2026-12-15):
it builds with no broken links or missing pictures, in the agreed order, in the app's
colors and fonts, and its text meets the same contrast rule as the app."""

from __future__ import annotations

import importlib.util
import re
import shutil
import sys
from pathlib import Path
from types import ModuleType

import pytest

from thrums.ui.theme import EVENING, LIGHT, TEXT, contrast_ratio

ROOT = Path(__file__).resolve().parents[1]


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("build_site", ROOT / "scripts" / "build_site.py")
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["build_site"] = module
    spec.loader.exec_module(module)
    return module


build_site = _load()

NAV = [
    "Start here",
    "Install",
    "Your first draft",
    "A tour of the window",
    "Your loom",
    "Colors",
    "Saving, opening and sharing",
    "Loom cards",
    "When something goes wrong",
    "Glossary",
]


@pytest.fixture(scope="module")
def site(tmp_path_factory: pytest.TempPathFactory) -> Path:
    work = tmp_path_factory.mktemp("site")
    out = work / "site"
    assert build_site.build(out, work) == 0
    return out


def test_every_page_is_built(site: Path) -> None:
    for page in ("install", "first-draft", "the-screen", "your-loom", "colors", "files"):
        assert (site / page / "index.html").is_file(), page
    for page in ("loom-cards", "help", "glossary"):
        assert (site / page / "index.html").is_file(), page
    assert (site / "index.html").is_file()  # README.md is the start page
    assert (site / "search.json").is_file()  # search is on
    assert (site / "images" / "tour.png").is_file()


def test_the_navigation_is_in_the_agreed_order(site: Path) -> None:
    html = (site / "index.html").read_text(encoding="utf-8")
    nav = html[html.index('class="md-nav md-nav--primary"') :]
    titles = [
        re.sub(r"\s+", " ", t).strip()
        for t in re.findall(r'<span class="md-ellipsis">\s*(.*?)\s*</span>', nav, re.S)
    ]
    seen = list(dict.fromkeys(t for t in titles if t in NAV))  # the current page shows twice
    assert seen == NAV


def test_the_site_uses_the_thrums_fonts_and_no_font_service(site: Path) -> None:
    html = (site / "index.html").read_text(encoding="utf-8")
    assert "fonts.googleapis.com" not in html
    assert "stylesheets/thrums.css" in html
    css = (site / "stylesheets" / "thrums.css").read_text(encoding="utf-8")
    for name in (LIGHT.fonts.ui, LIGHT.fonts.heading, LIGHT.fonts.numerals):
        assert f'"{name}"' in css
    for file, *_ in build_site.FONT_FACES:
        assert (site / "fonts" / file).is_file()
    assert (site / "fonts" / "IBM-Plex-OFL.txt").is_file()  # the fonts' license travels too


def test_the_colors_come_from_the_app_theme() -> None:
    css = build_site.site_css()
    for scheme, theme in (("default", LIGHT), ("slate", EVENING)):
        block = css[css.index(f'[data-md-color-scheme="{scheme}"]') :]
        block = block[: block.index("}")]
        assert f"--md-default-bg-color: {theme.colors.paper};" in block
        assert f"--md-default-fg-color: {theme.colors.ink};" in block
        assert f"--md-code-bg-color: {theme.colors.paper_shade};" in block


def test_the_body_text_is_large() -> None:
    assert build_site.BODY_REM * 20 >= 18  # px, at Zensical's 20 px root size
    assert f".md-typeset {{ font-size: {build_site.BODY_REM}rem;" in build_site.site_css()


def test_site_text_meets_aa_in_both_themes() -> None:
    assert build_site.low_contrast() == []
    for scheme in ("default", "slate"):
        v = build_site.variables(build_site.SCHEMES[scheme])
        assert contrast_ratio(v["--md-typeset-a-color"], v["--md-default-bg-color"]) >= TEXT


def test_readable_moves_a_color_only_as_far_as_needed() -> None:
    c = LIGHT.colors
    assert contrast_ratio(c.accent_warm, c.paper) < TEXT  # madder alone is too light
    fixed = build_site.readable(c.accent_warm, c.paper, c.ink)
    assert contrast_ratio(fixed, c.paper) >= TEXT
    assert build_site.readable(c.ink, c.paper, c.ink) == c.ink


def _guide_copy(tmp_path: Path) -> Path:
    guide = tmp_path / "guide"
    shutil.copytree(build_site.GUIDE, guide, ignore=shutil.ignore_patterns("tools"))
    return guide


@pytest.mark.parametrize(
    "broken",
    [
        "See [nowhere](no-such-page.md).",
        "![A picture](images/no-such-picture.png)",
        "See [a part](install.md#no-such-part).",
    ],
    ids=["page", "picture", "anchor"],
)
def test_a_broken_link_or_missing_picture_fails_the_build(broken: str, tmp_path: Path) -> None:
    guide = _guide_copy(tmp_path)
    page = guide / "colors.md"
    page.write_text(page.read_text(encoding="utf-8") + "\n" + broken + "\n", encoding="utf-8")
    assert build_site.build(tmp_path / "site", tmp_path, guide=guide) != 0
