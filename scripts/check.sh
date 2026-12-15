#!/usr/bin/env bash
# The single gate for "done" (SPEC 14.1): ruff, mypy, the web app's checks
# (scripts/check-web.sh), pytest (headless). The tests also build the user guide website
# strictly and check the guide against the menus.
# Extra arguments are passed to both pytest steps.
#
#   scripts/check.sh            the full check: the gate for "done"
#   scripts/check.sh --quick    for day-to-day work: no coverage report and no
#                               performance budgets; never enough to call a task done
#
# The tests run in two steps (DECISIONS 2026-12-14): behavior first, with a branch
# coverage report for core, io and app (information, not a gate), then the
# performance budgets on their own, so other tests are not running alongside them.
# Hypothesis gets a seed that is printed; set THRUMS_HYPOTHESIS_SEED to repeat a run.
set -euo pipefail
cd "$(dirname "$0")/.."

quick=false
if [[ "${1:-}" == "--quick" ]]; then
    quick=true
    shift
fi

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

# The web app's gate, once web/ exists (MOBILE-SPEC section 9).
if [[ -d web ]]; then
    if $quick; then scripts/check-web.sh --quick; else scripts/check-web.sh; fi
fi

if $quick; then
    echo "==> pytest: behavior, quick (Hypothesis seed $seed)"
    echo "    to repeat this run: THRUMS_HYPOTHESIS_SEED=$seed scripts/check.sh --quick"
    uv run --locked pytest -m "not perf" --hypothesis-seed="$seed" -p no:cov "$@"
    echo "==> quick checks passed (not the gate: run scripts/check.sh before calling work done)"
    exit 0
fi

echo "==> pytest: behavior, with branch coverage (Hypothesis seed $seed)"
echo "    to repeat this run: THRUMS_HYPOTHESIS_SEED=$seed scripts/check.sh"
uv run --locked pytest -m "not perf" --hypothesis-seed="$seed" \
    --cov --cov-report=term:skip-covered "$@"

echo "==> pytest: performance budgets"
# Exit status 5 means no perf tests were selected (for example, a single test file).
uv run --locked pytest -m perf -p no:cov "$@" || [ $? -eq 5 ]

echo "==> all checks passed"
