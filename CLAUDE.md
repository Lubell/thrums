# CLAUDE.md

Standing instructions for Claude Code in this repository. Read this file and the files it points to at the start of every session.

## Source of truth

1. `SPEC.md`: what to build, how, and in which stages. Read it fully before starting work.
2. `DECISIONS.md`: dated decisions and approved deviations from the spec. Entries here are binding and override `SPEC.md` where they conflict. Do not reverse a decision without asking.
3. `CHANGELOG.md`: what each completed stage delivered.

## Current stage

Current stage: **18** (update this line when a stage is approved and the next one starts)

## Workflow

- Work on one stage at a time, on its own branch (`stage-N-short-name`). Never start the next stage without explicit approval.
- Before declaring any task or stage done, run `scripts/check.sh` from a clean state and confirm it passes. Report the result. `scripts/check.sh --quick` is for iterating only; it never counts as done.
- Commit at each green checkpoint with a descriptive message. Do not rewrite history on `main`.
- At the end of a stage: update `CHANGELOG.md`, summarize what was built, list any changed snapshots and any deviations from the spec, then stop and wait.
- Stages 5, 6, and 9 are human review checkpoints. Stop and wait for approval even if everything passes.

## Rules

- `thrums/core/` never imports Qt. All draft mutations go through `Command` objects.
- Never invent reference data (loom specs, yarn WPI, supplier setts). Compute from definitions or cite a source; otherwise leave the field `null`.
- Do not add dependencies beyond SPEC.md section 2 without asking.
- Snapshot images are updated only with `pytest --update-snapshots`, never automatically to make a failing test pass.
- Do not weaken, skip, or delete a test to make it pass. If a test seems wrong, explain why and ask.
- If the spec is ambiguous or seems wrong, stop and ask. When the question is settled, record it in `DECISIONS.md`.
- User-facing text: American English, 1-based numbering ("End 1", "Shaft 4"), no em dashes.

## Commands

```
uv sync                       # install environment
scripts/check.sh              # ruff + mypy + pytest (headless) + coverage report + perf; the gate for "done"
scripts/check.sh --quick      # ruff + mypy + pytest without coverage or perf; for iterating, not the gate
uv run pytest -m "not perf"   # quick test run without performance budgets
uv run thrums --help          # CLI
```

GUI tests run headless with `QT_QPA_PLATFORM=offscreen`. System packages needed for the GUI are listed in `docs/SYSTEM-DEPENDENCIES.md`.
