# Thrums

A desktop editor for handweaving drafts: threading, tie-up, treadling or liftplan, and the resulting drawdown, constrained by your actual loom.

**New to Thrums? Read the [Thrums User Guide](https://lubell.github.io/thrums/)** ([also in this repository](docs/user/README.md)). It starts with installing and walks you through your first draft.

To install on Linux, open the Terminal, paste this line and press Enter:

```
curl -LsSf https://raw.githubusercontent.com/Lubell/thrums/main/install.sh | bash
```

Status: early development. See `SPEC.md` for the plan and `CHANGELOG.md` for progress.

## Development

```
uv sync
scripts/check.sh
uv run thrums --help
uv run thrums render DRAFT.thrums -o draft.png --theme dark
uv run thrums render DRAFT.thrums -o draft.pdf --paper letter
uv run thrums render DRAFT.thrums -o cloth.png --drawdown fabric --cloth-only
uv run thrums blocks PROFILE.thrums --structure summer-and-winter -o full.thrums
uv run thrums cards DRAFT.thrums -o cards.pdf
uv run thrums quantities DRAFT.thrums
uv run thrums gui [DRAFT.thrums]
```

The phone and tablet app is in `web/` (see `MOBILE-SPEC.md`; not published before stage M4). `scripts/check.sh` runs its checks too, through `scripts/check-web.sh`:

```
cd web && npm ci && npm run dev
```

The user guide lives in `docs/user/`. To refresh its screenshots and preview its website:

```
uv run python docs/user/tools/make_screenshots.py
uv run python scripts/build_site.py --serve
```

To open `.thrums` files from your file manager, install Thrums as a tool and add the launcher:

```
uv tool install ".[gui]"
scripts/install-desktop.sh
```

The window is the optional `gui` extra (PySide6). Without it, `thrums` installs no Qt and offers the text commands only, as in the browser (see `MOBILE-SPEC.md`). `uv sync` installs the window for development.

License: GPL-3.0-or-later (see `LICENSE`).
