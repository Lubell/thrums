# Thrums

A desktop editor for handweaving drafts: threading, tie-up, treadling or liftplan, and the resulting drawdown, constrained by your actual loom.

Status: early development. See `SPEC.md` for the plan and `CHANGELOG.md` for progress.

## Development

```
uv sync
scripts/check.sh
uv run thrums --help
uv run thrums render DRAFT.thrums -o draft.png --theme dark
```

License: GPL-3.0-or-later (see `LICENSE`).
