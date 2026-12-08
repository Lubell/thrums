#!/usr/bin/env bash
# The single gate for "done" (SPEC 14.1): ruff, mypy, pytest (headless).
# Extra arguments are passed to pytest.
set -euo pipefail
cd "$(dirname "$0")/.."

export QT_QPA_PLATFORM=offscreen

echo "==> uv sync --locked"
uv sync --locked --quiet

echo "==> ruff check"
uv run --locked ruff check .

echo "==> ruff format --check"
uv run --locked ruff format --check .

echo "==> mypy"
uv run --locked mypy

echo "==> pytest"
uv run --locked pytest "$@"

echo "==> all checks passed"
