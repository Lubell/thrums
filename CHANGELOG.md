# Changelog

One entry per completed stage (see `SPEC.md` section 12).

## Stage 0: Skeleton

- `pyproject.toml` (uv, hatchling build), Python pinned to 3.12 (`.python-version`, `requires-python >=3.12,<3.15`), `uv.lock` committed.
- Runtime dependencies: NumPy 2.x, PySide6-Essentials 6.12.x. Dev: pytest, pytest-qt, hypothesis, ruff, mypy.
- Package layout from SPEC section 3: `thrums/{core,io,app,ui/panels,ui/dialogs}`, `tests/{core,io,app,ui,fixtures}`.
- `thrums` CLI entry point (`--help`, `--version`; no subcommands yet).
- `scripts/check.sh`: `uv sync --locked`, ruff check, ruff format check, mypy, pytest with `QT_QPA_PLATFORM=offscreen`.
- mypy `--strict` on `core`, `app`, `io`, and `cli`; ruff lint and format; pytest `perf` marker registered.
- Hypothesis profiles `default` (50 examples) and `thorough` (2000), selectable with `--hypothesis-profile`.
- Smoke tests: package import, CLI help, Hypothesis wiring, headless Qt, and a guard that `thrums/core` never imports Qt.
- License: GPL-3.0-or-later (`LICENSE`).
- Docs: `README.md`, `docs/SYSTEM-DEPENDENCIES.md`; optional `.pre-commit-config.yaml` for ruff.
