# Decisions

Dated log of settled questions and approved deviations from `SPEC.md`. Entries are binding; newest at the bottom. Format:

```
## YYYY-MM-DD: Short title
Decision: what was decided.
Reason: why (one or two sentences).
Affects: spec sections or stages.
```

---

## 2026-12-08: Stack
Decision: Python 3.12+, PySide6 (Qt Widgets) with a custom-painted canvas, NumPy for draft grids.
Reason: Linux-first desktop app; Qt gives full control over the grid's look; NumPy makes drawdown and analysis fast and simple.
Affects: SPEC sections 2, 3.

## 2026-12-08: Visual direction
Decision: Warm, craft-like design (linen paper, warm ink, indigo/madder/ochre accents, serif headings). Must not resemble a spreadsheet or paint program.
Reason: Aesthetics is a priority for this project.
Affects: SPEC section 10, stage 5 review.

## 2026-12-08: Loom constraints
Decision: Users define their loom (type and characteristics, up to 64 shafts). The loom sets treadling vs liftplan and constrains the draft. HARD violations are refused; SOFT violations warn.
Reason: Drafts should be weavable on the user's actual loom.
Affects: SPEC section 6.

## 2026-12-08: Import/export deferred
Decision: WIF import/export is not part of v1, but the `DraftFormat` interface must support adding it later. Native JSON format is built in stage 4.
Reason: Not needed now; keep the door open.
Affects: SPEC sections 1, 9.

## 2026-12-08: Units
Decision: Store metric internally; display metric or imperial by user setting, default metric.
Reason: Weavers use both systems; one internal unit avoids conversion bugs.
Affects: SPEC sections 4, 7.

## 2026-12-08: Project name
Decision: The project is named Thrums (the leftover warp ends on a loom). Python package, CLI command, file extension (`.thrums`), and config/state folder names all use `thrums`.
Reason: A craft term weavers know; short, typeable, and free on PyPI as of 2026-12-08.
Affects: All files and paths.
