# Thrums

A desktop editor for handweaving drafts: threading, tie-up, treadling or liftplan, and the resulting drawdown, constrained by your actual loom.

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

To open `.thrums` files from your file manager, install Thrums as a tool and add the launcher:

```
uv tool install .
scripts/install-desktop.sh
```

License: GPL-3.0-or-later (see `LICENSE`).
