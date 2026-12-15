"""Build the Thrums User Guide website from docs/user/ with Zensical (DECISIONS 2026-12-15).

Run from anywhere:

    uv run python scripts/build_site.py            # the site, in build/site
    uv run python scripts/build_site.py --serve    # a preview at http://localhost:8000

The guide's pages and pictures are copied as they are into build/site-src, together
with a stylesheet generated from thrums/ui/theme.py (the app's colors and fonts) and
the font files themselves. Zensical then builds the site in strict mode, so a link to a
missing page, a missing anchor or a missing picture stops the build.
"""

from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from thrums.ui.theme import EVENING, LIGHT, TEXT, Theme, contrast_ratio, mix  # noqa: E402

GUIDE = ROOT / "docs" / "user"
FONTS = ROOT / "thrums" / "resources" / "fonts"
LICENSES = ROOT / "thrums" / "resources" / "licenses"
CONFIG = ROOT / "zensical.toml"
STAGE = ROOT / "build" / "site-src"
SITE = ROOT / "build" / "site"

# Font files served with the site: (file, CSS family, weights, style).
FONT_FACES = [
    ("IBMPlexSans-Regular.ttf", "ui", "400", "normal"),
    ("IBMPlexSans-Italic.ttf", "ui", "400", "italic"),
    ("IBMPlexSans-Medium.ttf", "ui", "500", "normal"),
    ("IBMPlexSans-SemiBold.ttf", "ui", "600 700", "normal"),
    ("IBMPlexMono-Regular.ttf", "numerals", "400", "normal"),
    ("IBMPlexMono-Medium.ttf", "numerals", "500 700", "normal"),
    ("Fraunces72ptSoft-SemiBold.ttf", "heading", "400 700", "normal"),
]
FONT_LICENSES = ["IBM-Plex-OFL.txt", "Fraunces-OFL.txt"]

# Zensical's two color schemes take the app's two themes.
SCHEMES = {"default": LIGHT, "slate": EVENING}

BODY_REM = 0.9  # body text: 18 px at Zensical's 20 px root size (its own is 16 px)


def readable(color: str, background: str, toward: str, minimum: float = TEXT) -> str:
    """``color``, moved toward ``toward`` just far enough to be read on ``background``."""
    for step in range(101):
        candidate = mix(color, toward, step / 100)
        if contrast_ratio(candidate, background) >= minimum:
            return candidate
    raise ValueError(f"{color} cannot be made readable on {background}")


def variables(theme: Theme) -> dict[str, str]:
    """Zensical's color variables, from the app's theme."""
    c = theme.colors
    return {
        "--md-default-bg-color": c.paper,
        "--md-default-bg-color--light": c.paper_shade,
        "--md-default-bg-color--lighter": c.paper_shade,
        "--md-default-bg-color--lightest": c.paper_shade,
        "--md-default-fg-color": c.ink,
        "--md-default-fg-color--light": c.ink_soft,
        "--md-default-fg-color--lighter": c.rule_strong,
        "--md-default-fg-color--lightest": c.rule_fine,
        # The header and tabs: the sidebar's panel color, with ink text.
        "--md-primary-fg-color": c.paper_shade,
        "--md-primary-fg-color--light": c.paper_shade,
        "--md-primary-fg-color--dark": c.paper_shade,
        "--md-primary-bg-color": c.ink,
        "--md-primary-bg-color--light": c.ink_soft,
        # Links (indigo) and their hover color (madder, darkened or lightened to read).
        "--md-typeset-a-color": readable(c.accent, c.paper, c.ink),
        "--md-accent-fg-color": readable(c.accent_warm, c.paper, c.ink),
        "--md-accent-fg-color--transparent": c.paper_shade,
        "--md-accent-bg-color": c.paper,
        "--md-accent-bg-color--light": c.paper_shade,
        "--md-code-bg-color": c.paper_shade,
        "--md-code-fg-color": c.ink,
        "--md-typeset-color": c.ink,
        "--md-typeset-table-color": c.rule_strong,
        "--md-typeset-mark-color": mix(c.warn, c.paper, 0.6),
        "--md-footer-bg-color": c.paper_shade,
        "--md-footer-bg-color--dark": c.paper_shade,
        "--md-footer-fg-color": c.ink,
        "--md-footer-fg-color--light": c.ink_soft,
        "--md-footer-fg-color--lighter": c.ink_soft,
    }


# Text on a background, as the site draws it: every pair must reach WCAG AA (4.5:1),
# the same rule as the app (thrums/ui/theme.py REQUIRED_CONTRAST).
TEXT_PAIRS = [
    ("--md-default-fg-color", "--md-default-bg-color"),
    ("--md-default-fg-color--light", "--md-default-bg-color"),
    ("--md-default-fg-color", "--md-default-bg-color--light"),
    ("--md-default-fg-color--light", "--md-default-bg-color--light"),
    ("--md-typeset-color", "--md-default-bg-color"),
    ("--md-typeset-a-color", "--md-default-bg-color"),
    ("--md-accent-fg-color", "--md-default-bg-color"),
    ("--md-primary-bg-color", "--md-primary-fg-color"),
    ("--md-primary-bg-color--light", "--md-primary-fg-color"),
    ("--md-code-fg-color", "--md-code-bg-color"),
    ("--md-default-fg-color", "--md-typeset-mark-color"),
    ("--md-footer-fg-color", "--md-footer-bg-color"),
    ("--md-footer-fg-color--light", "--md-footer-bg-color"),
    ("--md-footer-fg-color--lighter", "--md-footer-bg-color"),
]


def low_contrast() -> list[str]:
    out = []
    for scheme, theme in SCHEMES.items():
        v = variables(theme)
        for fg, bg in TEXT_PAIRS:
            ratio = contrast_ratio(v[fg], v[bg])
            if ratio < TEXT:
                out.append(f"{scheme}: {fg} on {bg} is {ratio:.2f}:1")
    return out


def site_css() -> str:
    """The stylesheet: the app's fonts and both themes' colors."""
    fonts = LIGHT.fonts
    family = {"ui": fonts.ui, "numerals": fonts.numerals, "heading": fonts.heading}
    lines = [
        "/* Generated by scripts/build_site.py from thrums/ui/theme.py. Do not edit. */",
        "",
    ]
    for file, role, weight, style in FONT_FACES:
        lines += [
            "@font-face {",
            f'  font-family: "{family[role]}";',
            f'  src: url("../fonts/{file}") format("truetype");',
            f"  font-weight: {weight};",
            f"  font-style: {style};",
            "  font-display: swap;",
            "}",
        ]
    lines += [
        ":root {",
        f'  --md-text-font: "{fonts.ui}";',
        f'  --md-code-font: "{fonts.numerals}";',
        "}",
    ]
    for scheme, theme in SCHEMES.items():
        lines.append(f'[data-md-color-scheme="{scheme}"] {{')
        lines += [f"  {name}: {value};" for name, value in variables(theme).items()]
        lines.append("}")
    lines += [
        "/* Large, readable body text. */",
        f".md-typeset {{ font-size: {BODY_REM}rem; line-height: 1.65; }}",
        ".md-nav { font-size: 0.8rem; }",
        ".md-typeset h1, .md-typeset h2, .md-typeset h3, .md-header__topic {",
        f'  font-family: "{fonts.heading}", "{fonts.ui}", serif;',
        "  font-weight: 600;",
        "  color: var(--md-default-fg-color);",
        "}",
        ".md-typeset img { border-radius: 7px; }",
        ".md-typeset code, .md-typeset kbd { font-size: 0.9em; }",
        "",
    ]
    return "\n".join(lines)


def stage(dest: Path = STAGE, guide: Path = GUIDE) -> Path:
    """The pages and pictures as they are, plus the stylesheet and fonts."""
    if dest.exists():
        shutil.rmtree(dest)
    dest.mkdir(parents=True)
    for page in sorted(guide.glob("*.md")):
        shutil.copy2(page, dest / page.name)
    shutil.copytree(guide / "images", dest / "images")
    (dest / "stylesheets").mkdir()
    (dest / "stylesheets" / "thrums.css").write_text(site_css(), encoding="utf-8")
    (dest / "fonts").mkdir()
    for file, *_ in FONT_FACES:
        shutil.copy2(FONTS / file, dest / "fonts" / file)
    for file in FONT_LICENSES:
        shutil.copy2(LICENSES / file, dest / "fonts" / file)
    return dest


def config_for(source: Path, site: Path, where: Path) -> Path:
    """zensical.toml in ``where``, reading ``source`` and writing ``site`` (Zensical wants
    both relative to the config file)."""
    text = CONFIG.read_text(encoding="utf-8")
    docs = Path(os.path.relpath(source, where)).as_posix()
    out = Path(os.path.relpath(site, where)).as_posix()
    text = re.sub(r'(?m)^docs_dir = ".*"$', f'docs_dir = "{docs}"', text)
    text = re.sub(r'(?m)^site_dir = ".*"$', f'site_dir = "{out}"', text)
    path = where / "zensical.toml"
    path.write_text(text, encoding="utf-8")
    return path


def build(
    site: Path = SITE, work: Path | None = None, *, guide: Path = GUIDE, serve: bool = False
) -> int:
    """Stage and build; returns Zensical's exit status (0 when the site is complete)."""
    problems = low_contrast()
    if problems:
        print("Text in the site would be hard to read:", *problems, sep="\n  ", file=sys.stderr)
        return 1
    work = work or STAGE.parent
    source = stage(work / "site-src", guide)
    config = config_for(source, site, work)
    command = [sys.executable, "-m", "zensical", "serve" if serve else "build", "-f", str(config)]
    if not serve:
        command += ["--strict", "--clean"]
    return subprocess.run(command, cwd=work, check=False).returncode


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--serve", action="store_true", help="preview the site while editing")
    args = parser.parse_args()
    return build(serve=args.serve)


if __name__ == "__main__":
    sys.exit(main())
