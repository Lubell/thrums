#!/usr/bin/env bash
# The single gate for "done" (SPEC 14.1): ruff, mypy, pytest (headless).
# Extra arguments are passed to both pytest steps.
#
# The tests run in two steps (DECISIONS 2026-12-14): behavior first, with a branch
# coverage report for core, io and app (information, not a gate), then the
# performance budgets on their own, so other tests are not running alongside them.
# Hypothesis gets a seed that is printed; set THRUMS_HYPOTHESIS_SEED to repeat a run.
set -euo pipefail
cd "$(dirname "$0")/.."

export QT_QPA_PLATFORM=offscreen

seed="${THRUMS_HYPOTHESIS_SEED:-$(( (RANDOM << 15) | RANDOM ))}"

echo "==> uv sync --locked"
uv sync --locked --quiet

echo "==> ruff check"
uv run --locked ruff check .

echo "==> ruff format --check"
uv run --locked ruff format --check .

echo "==> mypy"
uv run --locked mypy

echo "==> pytest: behavior, with branch coverage (Hypothesis seed $seed)"
echo "    to repeat this run: THRUMS_HYPOTHESIS_SEED=$seed scripts/check.sh"
uv run --locked pytest -m "not perf" --hypothesis-seed="$seed" \
    --cov --cov-report=term:skip-covered "$@"

echo "==> pytest: performance budgets"
# Exit status 5 means no perf tests were selected (for example, a single test file).
uv run --locked pytest -m perf -p no:cov "$@" || [ $? -eq 5 ]

echo "==> all checks passed"
