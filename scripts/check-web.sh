#!/usr/bin/env bash
# The web app's gate (MOBILE-SPEC section 9): the app's Python files, lint, format, type
# check, unit tests (with the Pyodide bridge contract), build, end-to-end tests in
# Chromium on a phone and a laptop, and the performance budgets on the reference profile
# (MOBILE-SPEC section 10; web/perf.config.json).
# scripts/check.sh runs it whenever web/ exists, so "done" is still one green gate.
#
#   scripts/check-web.sh            everything
#   scripts/check-web.sh --quick    the same without the performance budgets (for
#                                   iterating; check.sh passes it along)
#
# Needs Node.js 20.19 or newer. Packages come from web/package-lock.json (npm ci);
# Playwright's Chromium is downloaded once, into ~/.cache/ms-playwright.
set -euo pipefail
cd "$(dirname "$0")/../web"

if ! command -v node >/dev/null 2>&1; then
    echo "check-web: Node.js 20.19 or newer is needed (see docs/SYSTEM-DEPENDENCIES.md)" >&2
    exit 1
fi

echo "==> web: npm ci"
npm ci --prefer-offline --no-audit --no-fund --loglevel=error

echo "==> web: Python files for the app (Pyodide, its packages, the thrums wheel)"
node scripts/prepare-python.mjs

echo "==> web: eslint"
npx eslint .

echo "==> web: prettier --check"
npx prettier --check . --log-level warn

echo "==> web: tsc"
npx tsc --noEmit

echo "==> web: vitest"
npx vitest run --reporter=verbose

echo "==> web: vite build"
npx vite build --logLevel warn

echo "==> web: playwright"
npx playwright install chromium >/dev/null
npx playwright test

if [[ "${1:-}" != "--quick" ]]; then
    echo "==> web: performance budgets (reference profile: 4x CPU, Fast 4G, 412 x 915)"
    npx playwright test -c playwright.perf.config.ts
fi

echo "==> web checks passed"
