# Changelog

One entry per completed stage (see `SPEC.md` section 12).

## Stage 1: Core model and drawdown

- `core/model.py`: `Draft` (boolean grids, palette, warp and weft colors, value equality, deep copy, shape checks), `DraftMeta`, `Color`, `PaletteEntry`, `ShedType`, `ControlMode`, `Quadrant`; `Draft.new` and `resize` (ends, picks, shafts, treadles; keeps what fits).
- `core/drawdown.py`: `selected_shafts`, `lifted_shafts`, `compute_drawdown`, `color_drawdown`. Uses float32 BLAS matrix products: about 3.4 ms for 64 shafts, 2000 x 2000 (budget 50 ms).
- `core/units.py`: cm/in, m/yd, per cm/per inch, m/kg and yd/lb, kg/lb, with exact definitions; metric is the default.
- `core/loom.py` (minimal): `LoomType`, `LoomProfile` with the SPEC 6.1 default modes and range checks.
- `core/convert.py`: `to_liftplan` (lossless).
- `io/native.py` (read only): version 1 loader with plain-language errors that name the file, row, and index.
- `thrums show FILE [--mode ascii|ink]`: header, threading, tie-up, drawdown, treadling or liftplan.
- Fixtures in `tests/fixtures/`: plain weave, 2/2 twill, point twill, 2/2 twill in liftplan mode, 2/2 twill on a sinking shed.
- Property tests: liftplan derived from treadling gives the same drawdown; drawdown matches a naive definition; copy and resize round trips; unit round trips. Perf test for the drawdown budget (`tests/budgets.py` holds all budgets).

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
