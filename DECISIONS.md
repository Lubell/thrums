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

## 2026-12-08: License
Decision: Thrums is licensed GPL-3.0-or-later.
Reason: Keeps the app and community-contributed loom and yarn data open; compatible with PySide6 (LGPL).
Affects: SPEC sections 14.3, 15; `LICENSE`, `pyproject.toml`.

## 2026-12-08: Depend on PySide6-Essentials, not the PySide6 meta-package
Decision: The runtime Qt dependency is `PySide6-Essentials` (pinned `>=6.12,<6.13`), which contains QtCore, QtGui, QtWidgets, and QtSvg.
Reason: The full `PySide6` package also pulls in Addons, WebEngine, and PDF (over 150 MB) that Thrums does not use. If a later stage needs an Addons module, revisit this.
Affects: SPEC section 2, 14.1.

## 2026-12-08: Ruff checks Python files only
Decision: Ruff excludes `*.md`, so the pseudocode blocks in `SPEC.md` are not linted or reformatted.
Reason: Current ruff versions format Python code blocks in Markdown, and the spec's pseudocode is intentionally not valid Python.
Affects: `pyproject.toml`, `scripts/check.sh`.

## 2026-12-08: Resources live inside the package
Decision: Bundled resources (fonts, icons, textures, loom presets, yarn library, JSON Schemas, license files) go in `thrums/resources/`, not a top-level `resources/`. Code finds them with `importlib.resources`.
Reason: `uv tool install` and wheels only ship files inside the package, so a top-level folder would be missing after install.
Affects: SPEC sections 3, 6.2, 7.3, 10, 14.3 (every `resources/...` path means `thrums/resources/...`).

## 2026-12-08: JSON Schema validation uses the jsonschema library
Decision: Add `jsonschema` (Draft 2020-12 validator) as a runtime dependency, starting in stage 2. Schemas are standard JSON Schema files in `thrums/resources/schemas/`.
Reason: Presets and yarn files come from outside contributors, who can check them with any standard JSON Schema tool. A well-tested validator gives clear error paths, and a hand-written checker would drift from the schema files. The cost is a small dependency tree (attrs, referencing, rpds-py).
Affects: SPEC sections 2, 6.2, 7.3, 14.2.

## 2026-12-08: Stage 1 pulls in small pieces of later stages
Decision: Stage 1 includes (a) a minimal `LoomProfile`/`LoomType` in `core/loom.py` (no presets or loader), (b) `convert.to_liftplan`, and (c) a read-only version 1 loader in `io/native.py`. Stage 2 completes `loom.py` and `convert.py`; stage 4 adds saving, atomic writes, migration, and `DraftFormat`.
Reason: `Draft` needs a loom, the stage 1 property test needs a TREADLE-to-LIFTPLAN conversion, and `thrums show FILE` needs to read a file.
Affects: SPEC section 12 (stages 1, 2, 4).

## 2026-12-08: Liftplan stores selected shafts; shed type applies on top
Decision: `liftplan` (and the liftplan derived from tie-up and treadling) records which shafts are selected on each pick. On a SINKING shed the selected shafts go down. `to_liftplan` keeps the shed type, so the drawdown is unchanged.
Reason: This is what the SPEC section 5 formula does for both control modes.
Affects: SPEC sections 5, 6.4.

## 2026-12-08: Draft.yarns waits for stage 9
Decision: `Draft` has `sett_epcm` and `ppcm` (default `None`) now; the `yarns` field is added in stage 9 with the `Yarn` type.
Reason: `Yarn` does not exist before stage 9, and an untyped placeholder would weaken type checking.
Affects: SPEC section 4.

## 2026-12-08: Text and fixture orientation
Decision: In fixtures and `thrums show`, end 1 is the leftmost column, pick 1 is the top row, and the threading shows the highest shaft on top (shaft 1 next to the drawdown). Fixture files store the draft in the section 9 layout plus an `expected_drawdown`.
Reason: Matches the SPEC section 5 reference drawdowns ("pick 1: X.X." for threading 1,2,1,2 lifting shaft 1).
Affects: SPEC sections 5, 11; GUI orientation settings come in stage 5 and 6.

## 2026-12-08: Loom type sets the control mode; CUSTOM is the untyped default
Decision: A loom with a specific type must use that type's control mode (SPEC 6.1 table); creating a mismatched profile is an error. Shed type is not forced. CUSTOM means "type not set": any control mode and shed type are allowed, and it is the default when a user does not pick a type. A CUSTOM loom gets a gentle, informational reminder to set its type (an informational rule in stage 2, shown in the loom panel in stage 7), never a blocking warning. `to_liftplan` on a typed treadle loom changes the loom type to CUSTOM.
Reason: Drafts should match the real loom, but first-time users should not have to classify their loom before they can start.
Affects: SPEC sections 6.1, 6.3, 6.4; stages 2 and 7.

## 2026-12-08: American and European drafting conventions are a user option
Decision: Draft orientation and notation are a user setting with "American" and "European" presets. Exact definitions are pending confirmation (see the next entry once settled). The setting affects display only (`thrums show`, canvas, renders), never the stored data.
Reason: Weavers learn one convention and read drafts in it.
Affects: SPEC sections 10 (quadrant orientation), 11 (`thrums show`); stages 5 and 6.

## 2026-12-08: Drafting convention is a switch with presets plus Custom
Decision: The convention setting is a switch, American | European, plus Custom. Custom exposes the individual choices: threading above or below the drawdown, end 1 left or right, treadling read top-down or bottom-up, filled tie-up cell means rising or sinking. It is a user preference stored in settings, not in draft files, and it changes display only. Editing in a sinking-notation tie-up writes the complement to the stored (rising) tie-up. Notation is kept separate from the loom's shed type, which is a physical property that changes the cloth. Not a slider: the conventions are bundles of independent choices with no meaningful in-between. Exact European preset details are still to be confirmed (comparison page shared 2026-12-08).
Reason: Weavers read drafts in the convention they learned; files must stay neutral so they can be shared across conventions.
Affects: SPEC sections 10 and 11 (`thrums show --convention`); stages 5 and 6; settings file.

## 2026-12-08: Dobby bars count the picks in the repeat
Decision: `dobby_bars_exceeded` compares `max_dobby_bars` with the length of the shortest repeating cycle of the lift sequence (all picks if it never repeats), not with the number of distinct lift rows.
Reason: A dobby chain advances one bar per pick, so every pick of the repeat needs its own bar even when rows recur.
Affects: SPEC section 6.3.

## 2026-12-08: Stage 2 ships generic loom presets only
Decision: Stage 2 bundles the seven generic presets from SPEC 6.2. Named manufacturer models are added later in a separate pass, each with a cited source and human verification.
Reason: Never invent loom specs; sourcing and checking named models is its own task.
Affects: SPEC section 6.2, stage 2.

## 2026-12-08: Generic floor looms allow two treadles per pick
Decision: The generic jack, counterbalance, and countermarch presets set `max_treadles_per_pick` to 2. The `LoomProfile` default stays 1.
Reason: Two feet is normal practice, and many drafts (skeleton tie-ups) rely on it.
Affects: generic presets.

## 2026-12-08: Stage 2 implementation choices
Decision:
- Conversions (`to_treadling`, `change_loom`) refuse rather than drop: any mark on a shaft or treadle the target loom lacks (threading, tie-up, liftplan, or treadling) is a HARD violation, and the draft comes back unchanged. Removing content first, after the user confirms, is the caller's job (SPEC 14.2, stage 7). On success the returned violation list is empty; callers run `validate` for warnings.
- Changing shed type (or converting liftplan to treadling) re-derives the tie-up from the lifted shafts, so the drawdown is preserved even when picks combine treadles.
- Variant ids are `<base id>-<slug of suffix>`; variant display names default to `<base display name> (<suffix>)` and may be overridden with a `display_name` in the variant.
- Informational rules (`unused_shaft`, `unused_treadle`, `loom_type_custom`) stay SOFT, listed in `INFORMATIONAL_RULES`; the CLI prints them as "note".
- `unbalanced_shed` default tolerance: a pick is flagged when its raised-shaft count is more than a quarter of the shafts away from half (4 shafts: only 0 or 4 up; 8 shafts: 0, 1, 7, or 8). Configurable in `ValidationConfig`.
- `thrums convert` needs a writer, so `io/native.py` gains `draft_to_dict`, `dumps`, and an atomic `save` now (temp file, fsync, replace). Stage 4 adds `.bak` copies, newer-version protection, migration, and `DraftFormat`. `convert` and `loom export` refuse to overwrite an existing output without `--force`.
- `jsonschema` has no type information; it is used only through `thrums/core/schema.py`, with mypy told to skip its import (no stubs dependency added).
Reason: Keep data safe by default and keep the core API predictable.
Affects: SPEC sections 6.2 to 6.4, 9, 11, 14.2.

## 2026-12-08: European convention preset confirmed
Decision: The European preset is: threading below the drawdown (tie-up bottom right), end 1 at the right, treadling read bottom-up (pick 1 at the bottom), filled tie-up cell means the shaft sinks. The American preset is: threading above (tie-up top right), end 1 at the right, treadling read top-down, filled tie-up cell means the shaft rises. Still unconfirmed: which threading row is shaft 1 in the European layout (working assumption: the row next to the drawdown).
Reason: Confirmed by the user and a colleague, 2026-12-08.
Affects: Drafting convention switch; stages 5 and 6.

## 2026-12-08: Stage 3 implementation choices
Decision:
- `Document.execute` applies the command, then checks the HARD rules; on a HARD violation it reverts and returns the violations (nothing recorded, no change notification). A command that cannot run at all raises `CommandRejectedError` from `apply` (draft untouched), reported as a `command_rejected` violation. On success `execute` returns []; warnings come from `Document.violations()` (cached).
- Drag merging: `PaintCells` carries a `stroke` id. Consecutive paints with the same stroke, quadrant, and value merge into one undo step until `end_merge()` (mouse release), undo, redo, or save.
- `EditPalette` replaces the whole palette and refuses if a color in use would disappear; `add` and `replace` helpers build the common cases.
- `ResizeDraft` and `ChangeLoom` snapshot the draft for revert. `ResizeDraft` removes what no longer fits (the stage 7 UI confirms first); `ChangeLoom` refuses instead, as `change_loom` does.
- Change notification uses a `Region` set (quadrant, drawdown, colors, palette, meta, structure) so views can redraw only what changed. The undo history is capped at 1000 steps.
- The lint rule for exception names requires an `Error` suffix, so SPEC's "rejected" exception is `CommandRejectedError`.
Reason: Predictable editing with exact undo, and cheap incremental redraws later.
Affects: SPEC section 8, stages 6 and 7.

## 2026-12-08: Stage 4 implementation choices
Decision:
- `io/base.py` holds the `DraftFormat` protocol (`name`, `extensions`, `load`, `save`) and the errors: `DraftFormatError`, `NewerVersionError` (a subclass carrying the file's version), and `SaveRefusedError`. `thrums.io.format_for_path` picks a format by extension (case-insensitive).
- Saving: the text is built first, then a newer-version check, then the previous file is copied atomically to `NAME.thrums.bak` (replacing any older backup), then the atomic write and a folder fsync. Any existing file is backed up, even one that is not a Thrums draft. Saved files keep the existing file's permissions (a new file gets the normal umask default, not mkstemp's 0600), and saving through a symlink replaces the file it points to.
- Saving over a file whose `version` is newer is always refused; there is no override in `save`. The GUI offers Save As to a new file instead (SPEC 14.2). The CLI reports it as an error, even with `--force`.
- Migration: `MIGRATIONS[n]` upgrades a version n document to n + 1. `migrate` runs the chain on a copy, checks each step set the new version, and is used by every load. A test requires a migration for every version below the current one, so `migrate_1_to_2` must exist when version 2 does.
- The reader no longer converts wrong types quietly: text fields, numbers, and heddle counts of the wrong JSON type are reported, not coerced.
- Format version 1 does not store `sett_epcm` or `ppcm`; nothing sets them before stage 9, and version 2 adds `cloth`.
- The open-to-first-paint budget (1 s) is checked against loading alone until stage 5 adds painting. Loading 64 shafts, 2000 x 2000 takes about 30 ms.
Reason: SPEC 14.2 and the stage 4 acceptance criteria; no silent loss of a user's file, permissions, or links.
Affects: SPEC sections 9 and 14.2; the GUI save flow in stages 5 to 7; stage 9 (version 2).

## 2026-12-08: Bundled fonts and icons
Decision: Fonts are static TTFs: IBM Plex Sans (Regular, Italic, Medium, SemiBold) from the IBM Plex release `@ibm/plex-sans@1.3.6`, IBM Plex Mono (Regular, Medium) from `@ibm/plex-mono@2.5.0`, and Fraunces "72pt Soft" (Regular, Italic, SemiBold) from github.com/undercasetype/Fraunces, all under the SIL OFL 1.1. For the serif, SPEC offers Fraunces or Source Serif 4; Fraunces was chosen for its warmth, in the soft cut to fit the craft look. Icons are 22 Phosphor "regular" SVGs from github.com/phosphor-icons/core (MIT), recolored at runtime by replacing `currentColor`. License texts are in `thrums/resources/licenses/`. The paper texture is generated by `scripts/make_paper_texture.py` (fixed seed) and committed.
Reason: SPEC sections 2, 10, and 14.3 (licenses bundled with the app).
Affects: `thrums/resources/`, rendering, stage 6 chrome.

## 2026-12-08: Stage 5 rendering choices
Decision:
- Layout lives in `ui/layout.py` without Qt, so the stage 6 canvas maps clicks with the same geometry used to draw. In every convention the tie-up and treadling (or liftplan) sit right of the drawdown, shaft 1 is the threading row next to the drawdown, and treadle 1 is the tie-up column next to the drawdown.
- Renders default to the American convention (SPEC: tie-up top right by default). The user setting arrives in stage 6, and `thrums show --convention` moves to stage 6 with it.
- The filled-cell notation (rising or sinking) applies to the liftplan as well as the tie-up. Confirmed at the stage 5 review (2026-12-09).
- Stronger rules every 4 cells by default (SPEC 15 leaves 4 or 8 open; `RenderOptions.strong_every` changes it), counted from end 1, pick 1, shaft 1, and treadle 1 whichever side they are drawn on. End and pick numbers appear at 1 and every 4th. No outer box: grid edges use the fine rule.
- Ink drawdown: cells fill the whole square so floats read as solid bars; rules show only on the paper cells. (Revised 2026-12-09: faint rules across ink too, see below.) Color drawdown: cells abut with hairlines only at 12 px or more.
- Warp and weft colors are drawn as small rounded strands with soft shading and a faint outline, so pale yarns stay visible on paper.
- The dark theme is the SPEC's "evening" theme, named `dark` in the CLI (SPEC section 11). Its colors are starting values, and both themes pass the contrast test (text 4.5:1, accents and error 3:1, on paper and panels).
- The global QSS stylesheet waits for stage 6, where the chrome is built.
- Snapshots: references in `tests/ui/snapshots/`, rendered at 1x and 2x. A pixel differs if any channel differs by more than 24, and at most 0.2% of pixels may differ. Failures write the actual image and a difference mask to `tests/ui/snapshots/_failed/`.
- `thrums render` refuses to replace an existing file without `--force`, like `convert` and `loom export`.
- mypy strict now also covers `thrums.ui` and `thrums.convention`.
Reason: SPEC section 10 and the stage 5 acceptance criteria.
Affects: Stages 6 to 8.

## 2026-12-09: Stage 5 review answers

- The look (linen paper, iron-gall ink, Fraunces and Plex) is approved.
- Stronger rules stay every 4 cells.
- Ink drawdown: faint rules run across the ink cells as well, so the grid reads as lying behind the cloth. They are the ink color moved 16% (fine) and 26% (strong) toward the paper (`Theme.ink_rule_mix`), composited so paper cells keep their own rules unchanged.
- The filled-cell notation applies to the liftplan as well as the tie-up.
- In the European layout, shaft 1 is the threading row next to the drawdown.

## 2026-12-09: Draw cloth mode (planned as stage 11, after analysis and transforms)

Decision: Thrums will offer, in a separate stage 11 after stage 10, a "draw cloth" mode in which the user draws the drawdown and Thrums derives the threading, tie-up, and treadling (or liftplan). The fewest shafts is the number of distinct warp columns and the treadle count is the number of distinct lifts (one treadle per pick at first). Shafts and treadles are numbered in order of first appearance so the result stays stable while drawing. If the drawing needs more shafts or treadles than the loom has, Thrums says how many it needs.
- A draft started in draw cloth mode keeps the drawing as the source of truth: edits to the threading, tie-up, or treadling do not override it.
- The user can switch to the thread editor, which turns drawing mode off; from then on the drawdown is computed from the threading as usual. Undo reverses the switch like any other edit.
- Image import (turning a picture into a drawing, reduced to what a given loom can weave) is a later idea, not planned for v1.

## 2026-12-09: Stage 6 implementation choices

Decision:
- Tools: the left rail has Draw (D) and Erase (E). Select, fill, and eyedropper arrive with the stages that give them something to act on (transforms in stage 10, colors in stage 8). Draw toggles the first cell and paints that value along the drag; in the threading it sets the end's shaft (or clears the end when you start on a filled cell). A drag is one undo step, and a fast drag fills in the cells it skipped.
- In a convention whose notation differs from the loom's shed (European on a rising loom), the canvas edits what is shown: the stored tie-up or liftplan gets the complement, as decided on 2026-12-08.
- Clicking the drawdown changes nothing yet and says that the drawdown follows from the threading and treadling (draw cloth mode is stage 11).
- New Draft opens a 24 by 24 draft on the generic 4-shaft jack loom until stage 7 adds the new-draft dialog. One window per draft; opening a file replaces a new, untouched window.
- Keyboard: arrows move a cell cursor, Tab and Shift+Tab move between grids, Space or Enter applies the tool, Delete erases, ? or F1 shows every shortcut. Close Window is Ctrl+W and Quit is Ctrl+Q on every platform (Qt's standard Quit key is empty on some Linux setups). Space is not used for panning, since SPEC 14.3 gives it to toggling; panning is middle-drag and the scroll wheel.
- The sidebar shows Draft (editable title, size, control) and Loom (read-only) sections; loom editing comes in stage 7, palette in stage 8, yarns in stage 9, warnings in stage 7.
- Settings (`settings.json`, version 1): theme, convention, drawdown mode, paper texture, zoom, stronger-rule interval, sidebar, recent files. Each bad value falls back to its default with a log warning.
- Autosave writes `ID.thrums` plus `ID.json` (original path, process id) to the recovery folder. At startup only copies from processes that are no longer running are offered, so two running copies of Thrums never take each other's work.
- The crash handler logs the traceback, writes recovery copies of unsaved drafts, and offers Keep Working or Quit. Quitting after a crash keeps the recovery copies.
- Performance: the document patches its cached drawdown for the ends and picks an edit touches (on a copy, so arrays handed out never change), the renderer draws only cells inside the clip, and the canvas paints paper from a tile with the grain already blended in. An edit plus repaint on the 2000 x 2000, 64-shaft draft measures 4 to 7 ms (budget 16 ms).
- `thrums show --convention american|european` arranges the text the way the canvas does; without the option the output is unchanged (end 1 on the left, pick 1 at the top), so existing fixtures and tests keep their meaning.
- Desktop integration: `thrums.desktop`, the `application/x-thrums` MIME type (glob `*.thrums` plus a content match on `"format": "thrums"`), an original icon, and `scripts/install-desktop.sh` (per user, under `$XDG_DATA_HOME`).
- Real-draft validation (SPEC 14.3) is for after this stage, with drafts from the user.

Affects: SPEC sections 8, 10, 11, 14; stages 7, 8, 10, 11.

## 2026-12-09: Stage 6 review answers

- The window is approved ("feels great").
- Threading clicks set the end's shaft, and a click on a filled cell clears it: confirmed.
- Treadling clicks toggle the cell (so looms allowing two treadles per pick work). Left undecided by the review; kept as is and open to change.
- Draw and erase only, until later stages: confirmed. New Draft stays 24 by 24 until the stage 7 dialog: confirmed.
- Real-draft validation (SPEC 14.3) will use published drafts found online, each cited with its source, instead of the user's own drafts.
- Fix from the review: in a color drawdown, cloth the same color as the paper (a new draft's light weft on the light theme) vanished. The cloth now has a fine edge in `rule_strong` at every zoom, and when zoomed in the grid rules also show on cloth close to the paper color (composited so contrasting cells are untouched). The two color reference snapshots were updated for this.

## 2026-12-09: Real-draft validation done

- Five published drawdowns (Estes, 1958, copyright expired; University of Arizona archive) were recreated and compared cell by cell. All match; no bugs found, so no fixtures were added (SPEC 14.3). Method, sources and transcriptions are in `docs/REAL-DRAFTS.md`.

## 2026-12-09: Stage 7 design answers

- **Changing to a smaller loom:** marks on shafts and treadles the new loom lacks are listed exactly, then removed once the user confirms; the removal and the loom change are one undo step. Structural misfits (more distinct lifts than the new loom has treadles, or more treadles per pick than it allows) block the change and list the picks involved; Thrums does not guess how to fix them.
- **Loom editor:** edits change the current draft's loom. "Save to My Looms" also stores the loom as a user preset in `$XDG_CONFIG_HOME/thrums/looms/`, so it appears in the preset browser and the New Draft dialog.
- **New Draft dialog:** loom (preset browser filtered by maker, type and shafts, or a custom loom through the editor), ends and picks (default 24 by 24), optional title. The last chosen preset is remembered in settings.
- **Soft warning highlights:** affected rows and columns get a faint `warn` wash plus fine diagonal hatching, and a small marker by the row or column number, so color is never the only signal. Clicking a warning in the panel scrolls to it and flashes the cells. View > Show Warnings turns the highlights off.

## 2026-12-09: Stage 7 implementation choices

- Highlights skip informational notes (unused shaft or treadle, custom loom type), whole-draft issues, unthreaded ends, and picks that select nothing; ends are only marked once some pick is drafted. The panel still lists everything. Without this, every new draft would be fully hatched.
- Warnings are recomputed 150 ms after edits stop rather than on every cell, keeping the edit-and-repaint budget.
- Resize Draft changes ends and picks only. Shafts and treadles are changed through the loom (editor or Change Loom), so the loom profile always describes the loom.
- In the loom editor, control mode and shed follow the loom type (SPEC 6.1); only a Custom loom chooses them freely. Changing anything but the name detaches the loom from its preset (`preset_id` cleared).
- My Looms files are named from the loom name with accents folded (`my-looms/my-glimakra`); saving over an existing name asks first.
- Spin boxes have no arrow buttons (typed, or stepped with arrow keys and the wheel); the stylesheet could not draw them cleanly.

## 2026-12-09: Stage 8 design answers

- **Adding colors:** about 12 named starter swatches in a natural-dye spirit, plus a full color picker. The swatch values are design choices (not dye standards) and are tested to stay distinguishable under simulated protanopia, deuteranopia and tritanopia.
- **Color orders:** paint the warp and weft color bands with the current palette color (one undo step per drag); a Color Sequence dialog ("4 Indigo, 2 Madder", repeated across all ends or picks or a range) with "Weft as Warp"; and an eyedropper tool (I) that picks the color of any band cell or visible thread.
- **Removing a color in use:** Thrums lists the ends and picks using it and asks which color replaces it; removal and recoloring are one undo step.

## 2026-12-09: Stage 8 implementation choices

- **Color-blind check (SPEC 14.4):** simulation uses the Machado, Oliveira and Fernandes (2009) matrices at severity 1.0 (Table 1, https://www.inf.ufrgs.br/~oliveira/pubs_files/CVD_Simulation/CVD_Simulation.html), applied in linear RGB; differences are CIE76 ΔE in Lab (D65). "Distinct" means ΔE of at least 10. Tests cover the swatches, the default palette, and the warning wash, warning marker, revealed outline and refused-edit flash in both themes. Current smallest swatch difference: 19.6 normal, 10.8 protanopia, 13.7 deuteranopia, 12.7 tritanopia.
- The current color in the palette panel is shown by a ring and a check mark, not by color alone.
- Erasing does not apply to the color bands (every thread has a color); the eraser on a band explains this in the status bar.
- Color sequences accept color names (case and spacing ignored) or 1-based palette numbers, with an optional count ("4 Indigo", "2x 3"); parts are separated by commas or semicolons.
- "Weft Colors as Warp" (Draft menu) copies the warp's color order to the picks, repeating it if there are more picks than ends.
- Thread drawdown: each cell is a thread segment shaded across its width, with the crossing thread darkened in the gap. Below 4 device pixels per cell it falls back to flat cloth, where segments would be invisible. View > Thread Drawdown (Ctrl+Shift+K); also `thrums render --drawdown thread`.
- `tests/app/test_settings.py` used `drawdown="thread"` as its example of an invalid value; "thread" is now valid, so the example became "plaid". The test still checks that an unknown drawdown falls back to "ink".
- After review: wrapped text uses `WrappedLabel`, which sets its minimum height from its width, because Qt's scroll area and dialogs do not pass height-for-width up their layouts. Color names in sequences are matched exactly (ignoring case and spacing); general color words such as "blue" are not mapped to palette colors, since that would mean guessing. Instead the dialog shows the palette's names and lists them in the error.

## 2026-12-09: Stage 9 design answers

- **Sett estimates for other structures:** only plain weave (WPI / 2) and twill (WPI x 2/3) get a WPI estimate. Satin, lace, basket and other structures show no estimate and say why; factors can be added later once sourced (SPEC 15 stays open).
- **Built-in yarns:** grist only, computed from the count. WPI and suggested setts stay empty. Instead, Thrums supports building a personal yarn library that could later become a shared, community resource: "Save to My Yarns" (one schema-valid JSON file per yarn, with a `source` for every measured or quoted figure), `thrums yarn export`, `thrums yarn validate`, `thrums yarn import`, and `CONTRIBUTING-YARNS.md` describing how to contribute sourced entries.
- **`sett_far_from_estimate`:** warns when the draft's sett differs from the estimate by more than 20%. The margin is a setting.
- **Units:** a Metric / Imperial choice in the View menu (default metric) controls how sett, picks per unit and width are shown. Grist is always shown in both m/kg and yd/lb.

## 2026-12-09: Stage 9 implementation choices

- **Count notation:** cotton, linen and metric counts are read count/ply ("8/2", "Nm 20/2"); worsted counts are read ply/count ("2/18 worsted"), following each system's usual convention. A count with no system ("8/2") is refused with a request to choose the system; Thrums never guesses. The yarn editor shows the reading ("read as Nm 34/2") and live grist in both m/kg and yd/lb.
- **Built-in yarns:** the 12 examples from SPEC 7.3, ids `generic/...`, counts only. "20/2 silk" is stored as spun silk in the metric system (Nm 20/2), with a note to change it if the label says otherwise. Pearl cotton is marked mercerized (it is by definition); other yarns leave mercerization unknown unless the name says so.
- **Integrity:** a yarn with WPI or suggested setts must have a `source`, checked when loading any yarn file, in drafts, and in the yarn editor. Adding figures to a yarn that had none (for example a built-in yarn) requires a new source; the old one cannot vouch for them.
- **Supplier setts** (open, balanced, dense) apply whatever the structure; the balanced value is the estimate and the range is shown.
- **Yarns in drafts** are copies (SPEC 4). Editing a yarn in a draft changes only the draft's copy; "Save to My Yarns" stores it in `$XDG_CONFIG_HOME/thrums/yarns/`. A saved built-in yarn keeps its id, so the saved copy replaces the built-in one locally.
- **Yarn fields:** `contributed_by` was added to the SPEC 7.1 fields, for credit in shared files (like loom presets).
- **File format v2:** `migrate_1_to_2` adds empty `yarns` and `cloth`, and clears palette `yarn_id` links (version 1 had no yarns for them to point to). In version 2, a link to a yarn the file does not include is an error.
- **Sidebar:** new Cloth (structure, sett, picks, width in reed, estimate with "Use Estimate") and Yarns sections. The palette's color dialog links a color to a draft yarn and offers that yarn's colors.
- **Numbers in spin boxes** follow American English ("9.5") whatever the system locale, so they match the rest of the interface.
- `tests/io/test_native_stage4.py`: three migration scaffolding tests built their "version 1 file" by saving a draft, which now writes version 2. They now read a real version 1 fixture; their assertions are unchanged.
- The Hypothesis draft strategy now generates yarns, links, sett, picks and structure, and the random command sequences include the stage 9 commands, so the save/load and undo/redo property tests cover them.

## 2026-12-10: Stage 9 review fixes

- The sett and picks boxes accept typing wherever the cursor is: over "Not set", after the last decimal, or in an emptied box (which means "Not set"). Letters are dropped as you type, a comma counts as a decimal point, and values keep up to two decimals ("7.25 per cm").
- Linking palette colors to a yarn was only possible from the palette's color dialog, which was hard to find. The Yarns section now has a Colors button: a checklist of palette colors for the selected yarn. A color linked to another yarn says so ("(now B)"), and ticking it moves it to the selected yarn. Rows say "not linked to a color yet" until a color is linked.
- When the Draft section is collapsed, its heading shows the draft title ("Draft - Bob"). The other sections keep plain headings.
- **Blank ends and picks are a note, not a warning** (user's choice, over hiding them, a save report, or dropping the rules). A new or half-drafted draft listed "Ends 1-40 never interlace" and "Picks 1-40 raise no shafts" as warnings. Now:
  - New informational rule `not_drafted`: one note, "Not drafted yet: ends 2-40 and picks 2-40." An end is blank when it is on no shaft; a pick is blank when it presses no treadle (or has an empty liftplan row). It sits with the other notes and is never highlighted on the canvas.
  - `end_never_interlaces` (SPEC 6.3) checks threaded ends only, judged on drafted picks only, once at least two picks are drafted.
  - `pick_no_interlace` checks drafted picks only. A pick that presses a treadle tied to nothing, or lifts every shaft, is still a warning.
  - On a sinking-shed liftplan loom, an empty liftplan row physically raises every shaft, but it is treated as blank like any other empty row.
  - Tests: five tests used a blank end or pick as their example of the two rules. Each now uses a real mistake (an end threaded on a shaft no treadle lifts; a pick pressing a treadle tied to nothing; all shafts sinking), keeping its purpose; `test_violations_are_cached_and_refreshed` now expects `not_drafted` after unthreading an end. New tests cover the note and the two-pick threshold.

## 2026-12-10: Stage 10 design answers

Decision (user's choices):
- **Selecting:** a Select tool (S) on the left rail. Dragging across the threading, warp colors or end numbers selects ends; across the treadling (or liftplan), weft colors or pick numbers selects picks. Each transform's dialog is filled in from the selection ("Ends 5-12") and the range can be edited there. With nothing selected, the dialog starts with all ends or picks.
- **Mirror** is two commands: **Point** adds the reverse after the range without repeating the turning thread (1 2 3 4 becomes 1 2 3 4 3 2; the draft grows), and **Reverse** flips the range in place (4 3 2 1).
- **Repeat** is two commands: **Repeat N times** inserts copies right after the range (the draft grows), and **Fill** copies the range over the ends or picks after it to the edge of the draft (size unchanged; overwriting content asks first).
- **Floats:** a sidebar Analysis section shows the longest warp and weft floats (in threads, and in cm or inches once sett and picks are set) and the repeat size, with a wraparound checkbox. The user can set a longest-float limit, off until set: floats over it become a warning and are marked on the drawdown. Thrums suggests no limit of its own (no cited source for one).

## 2026-12-10: Stage 10 implementation choices

- **What analysis looks at:** threaded ends and drafted picks only (the woven part, as for `not_drafted`). A blank end or pick neither ends a float nor breaks a repeat.
- **Floats** count the threads crossed (a warp float over 3 picks is 3), on both sides of the cloth. The Analysis section shows the longest warp and weft float with where it starts; among floats of the same length it shows one on the face. With wraparound, floats continue from the last thread to the first.
- **`long_float`** (SOFT, a warning): floats longer than the user's limit. Warp floats mark their ends, weft floats their picks. A thread that never interlaces is left to `end_never_interlaces` / `pick_no_interlace`, not repeated here. The limit and wraparound are app settings, not saved in drafts (no file format change).
- **Repeat** is the cloth's repeat: the shortest cycle of the drawdown's columns and rows (a trailing partial repeat counts, as for dobby bars). Threading and treadling repeats are computed too, for later use.
- **What moves with a thread:** an end carries its threading and warp color; a pick carries its treadling (or liftplan row) and weft color. The tie-up, palette, yarns and cloth settings stay. Inserted blank threads take the color of the thread before them (after them at the start).
- **Fill** asks first only for threads that would lose threading, treadling or color. **Delete** keeps at least one end or pick. **Point** needs at least 3 threads.
- **Invert Tie-up** swaps tied and untied. In liftplan mode the menu item is Invert Liftplan and inverts the drafted rows (blank picks stay blank).
- **Treadle as Drawn In** ("tromp as writ"): pick i presses the treadles numbered like end i's shafts, with the current tie-up; the draft gets one pick per end and keeps its weft colors. It needs as many treadles as the highest shaft used, and is not available in liftplan mode. It asks first when it replaces treadling or removes picks.
- **Select tool (S):** a drag starting in the threading, warp colors or end numbers selects ends; in the treadling or liftplan, weft colors or pick numbers, picks. The drag continues through the drawdown; Shift-click extends; Escape clears; Delete (with the Select tool) deletes the selected threads after the usual confirmation. After a transform the selection follows the result (the inserted threads, the whole point, and so on).
- **Transform menu:** Insert Ends or Picks (Ctrl+Shift+I), Delete Ends or Picks, Repeat, Fill to Edge, Point, Reverse, Invert Tie-up, Treadle as Drawn In. One dialog serves the range transforms and says what will happen before OK.
- **Analysis cost:** the Analysis section updates at once for drafts up to 200 x 200 and shortly after edits pause for larger ones (up to about half a second at 2000 x 2000), and does no work while collapsed.
- `repeat_length` moved from `core/validate.py` to `core/analysis.py` (still importable from validate).
- Fixed in passing: the Units choice (stage 9) is now saved right away; before, it was only saved if another setting changed later.

## 2026-12-10: Switching tools clears the selection

Decision (user's choice): choosing Draw, Erase or Pick Color clears the selection, so no stale band is left over the grid while drawing. The Transform menu still works with any tool; without a selection its dialog starts with all ends or picks. A transform run while another tool is active leaves no selection behind; with the Select tool on, the selection follows the result as before.

## 2026-12-10: Stage 11 design answers

Decision (user's choices), adding to the 2026-12-09 draw cloth decision:
- **Too many shafts or treadles:** a stroke that makes the drawing need more shafts (distinct end patterns) or treadles (distinct pick patterns) than the loom has is kept. A warning says how many it needs ("This drawing needs 6 shafts; the loom has 4."), and the threading, tie-up and treadling keep showing the last drawing that fit until the drawing is simplified or the loom changed.
- **Where draw mode starts:** from New Draft ("Start by drawing the cloth"), and from Draft > Draw Cloth for an open draft, whose current drawdown becomes the drawing. Its threading, tie-up and treadling are then rebuilt in first-appearance order, so Thrums asks first when that would change them. Draft > Edit Threads switches back.

## 2026-12-10: Stage 11 implementation choices

- **Storage:** `Draft.drawing` (picks x ends, True where the warp is on top), `None` outside draw cloth mode. File format version 3 adds `"drawing"`: per pick, the 1-based ends where the warp is up, or `null`. `migrate_2_to_3` sets it to `null`. While drawing, the drawdown shown, rendered and analyzed is the drawing itself.
- **Derivation** (`core/drawcloth.py`): each distinct end column gets a shaft and each distinct pick row gets a treadle, numbered in order of first appearance. An end that is never up is left unthreaded, and a pick with nothing up gets no treadle. On a liftplan loom each pick lifts the shafts of the ends it raises. On a sinking shed the tie-up (or liftplan) stores what sinks. Treadle looms get one treadle per pick.
- **Editing grids while drawing** is refused with a message pointing to Draft > Edit Threads. Color bands can still be painted. A click on the drawdown outside draw mode now also mentions Draft > Draw Cloth.
- **Loom changes while drawing** are never blocked by the old grids, because the drawing decides: the grids are rebuilt for the new loom. If the drawing does not fit the new loom, the grids keep what fits from the last drawing that fit (or start empty), and the warning appears.
- **Transforms while drawing:** range transforms (insert, delete, repeat, fill, point, reverse) move the drawing's ends or picks with the threads and rebuild the grids. Invert Tie-up and Treadle as Drawn In change the grids, and the drawing becomes what they weave. They need the drawing to fit the loom; otherwise they explain why they can't run.
- **Edit Threads** asks first only when the drawing does not fit, because then the drawdown changes to what the last fitting grids weave. Otherwise the cloth stays the same.
- **Shortcuts:** Draw Cloth Ctrl+Shift+D, Edit Threads Ctrl+Shift+T. The Draft section of the sidebar shows "Editing: Threads" or "Editing: Drawing the cloth".
- **Undo:** a drag on the drawdown is one undo step, as in the grids. Starting and stopping draw mode are undoable.

## 2026-12-10: Stage 12 is WIF import and export

Decision: with every numbered stage done, the user left the choice of the next "Later" item to Claude. Stage 12 is WIF import and export (SPEC 2 and 9 already plan for it). Source: "Weaving Information File (WIF) Specification, Version 1.1, April 20, 1997" (Ravi Nielsen), read from http://www.tantradharma.com/maplehill/wif/wif1-1.txt (linked from http://www.tantradharma.com/maplehill/wif/wif.html, given by the user; the original mhsoft.com host is down). Its copyright allows using the format in a program that writes the required [WIF] header, but not redistributing the document, so the spec text is not kept in this repository.

User's choices:
- **Open and Export:** File > Open reads .wif files; the draft opens unsaved, so Save asks for a .thrums name. File > Export WIF writes a copy, and the window stays on its .thrums file.
- **Private sections:** exports add [PRIVATE THRUMS ...] sections with what WIF cannot hold (loom details, yarns, structure, the draw cloth drawing), which other programs skip and Thrums reads back.
- **Spacing:** on open, sett and picks per cm come from WIF spacing in inches or centimeters when all threads share one spacing; otherwise they stay unset and Thrums says why. Decipoints are not defined in the spec, so they are not converted. On export, spacing is written in centimeters from the sett and picks per cm.

## 2026-12-10: Stage 12 implementation choices

- **Reading:** Thrums has its own INI reader, as the spec requires. Section and key names are case insensitive and order never matters. Lines starting with ';' are comments. Numeric and boolean values may end in a ';' comment; text values (title, author, notes) are kept whole. A section counts only if [CONTENTS] lists it as true (true, on, yes, 1). Sections that are present but not listed are skipped with a note. For a duplicated key, the first one counts, with a note.
- **Defaults:** a missing Rising Shed means a sinking shed, because the spec says optional booleans are false. The file then opens with a note saying so. *(Replaced 2026-12-14: a missing Rising Shed now means a rising shed.)* Missing data lines mean unthreaded ends and blank picks, and shaft or treadle 0 means unused. Threads take the [WARP] or [WEFT] Color until a data line says otherwise, and only the first number of a color line counts (the R,G,B form is obsolete in 1.1).
- **Loom:** WIF has no loom type, so an opened file gets a Custom loom with the file's shafts and treadles, named "N-shaft loom from a WIF file". A file with a treadling uses treadles (and the most treadles any pick uses becomes the loom's treadles-per-pick limit); one with only a liftplan uses a liftplan. If both are listed, the treadling is used, with a note. Draft > Change Loom picks the real loom afterward.
- **Colors** are scaled from the file's palette range to 0-255. A file without a color table but with R,G,B in the warp and weft Color lines (two-color drafts) gets those two colors; otherwise the default palette.
- **Errors** name the file and the line: a shaft, treadle, end or pick outside the counts, text where a number belongs, no [WIF] or [CONTENTS] section, or more shafts than Thrums handles (2 to 64).
- **Writing:** the required [WIF] lines with the spec's constants (Version=1.1, Date=April 20, 1997, Developers=wif@mhsoft.com), Source Program=Thrums, and CRLF line ends. Every color and every thread's color is written (no sparse colors, for older readers); unthreaded ends and blank picks are left out, as the spec allows. A liftplan draft writes Treadles equal to its shaft count, because the spec requires a number above 0, and lists no tie-up or treadling. Title and author are written on one line. Text is UTF-8.
- **Private section:** [PRIVATE THRUMS DRAFT] holds the whole Thrums draft as compact JSON in numbered lines that never start with '['. On reading, it is used only if the threading, tie-up, treadling or liftplan, sizes, shed and thread colors still match the standard sections. If another program edited the file, it is ignored with a note. The title, author and notes from the standard sections always win when they differ.
- **Opening a WIF file** gives a new, unsaved draft titled after the file when the file has no title, and shows a message with any notes. File > Export WIF writes a copy, and in draw cloth mode with a drawing that doesn't fit the loom the status bar says the copy has the last grids that fit.
- **CLI:** `thrums wif export FILE -o OUT.wif` and `thrums wif import FILE.wif -o OUT.thrums`. `show`, `validate`, `convert` and `render` also read .wif files, printing notes to stderr.
- Fixed in passing: resizing a draft that had no ends or picks could fill the new ones with palette color 1 or 2 even when the palette had fewer colors. It now falls back to the palette's last color.

## 2026-12-10: Stage 13 is PNG, SVG and PDF export

Decision: the user asked Claude to pick the next "Later" item again. Stage 13 is image export (PNG, SVG, PDF); it reuses the renderer the window and the snapshot tests share and needs no new dependencies (Qt writes all three formats).

User's choices:
- **Images now, loom cards next:** stage 13 exports pictures of the draft. Printable loom cards become their own stage.
- **Export dialog that starts like the window:** File > Export Image asks for the format, what to show (the whole draft or the cloth only) and the cell size, starting from the window's drawdown mode, convention and rule spacing. Exports always use the light theme, so they print well.
- **Plain paper:** exports have a flat paper color, without the grain texture, so SVG and PDF stay vector.

## 2026-12-10: Stage 13 implementation choices

- **No blend modes in SVG and PDF:** the window draws grid rules over the cloth with Darken and Lighten blending, which Qt's SVG and PDF writers ignore (and its SVG writer drops clip paths). For SVG and PDF, the cloth is drawn as one shape per color, and each piece of rule gets the blended color of the cell it lies on, worked out in advance. A test checks that this paints the same pixels as the window.
- **Rule widths** in SVG and PDF: fine rules are half a logical pixel (about 0.4 point), strong rules one logical pixel (0.75 point); a logical pixel is 1/96 inch, as in CSS and SVG.
- **Thread drawdowns** stay pictures: in SVG and PDF that part is an embedded image at 2 device pixels per logical pixel.
- **PDF pages:** one page. On Letter or A4 the page turns to match the picture, with half-inch margins, and the picture is centered across the page, shrunk if needed and never enlarged. "Size of the picture" makes a page exactly as big as the picture, except past 200 inches (the largest page PDF readers accept), where it is shrunk. Splitting a large draft over several pages is left for the loom cards stage.
- **Paper default:** A4 when the units are metric, Letter when imperial.
- **PNG:** 1x to 4x scale, 2x by default. Pictures over 32767 pixels on a side or 200 million pixels in all are refused with a suggestion (a smaller cell or scale, or SVG or PDF).
- **The dialog is not remembered** between exports: it starts from the window's view each time.
- **`thrums render`** keeps its stage 5 PNG output (the theme chosen with `--theme`, paper grain included), since stage 5's reference renders came from it; SVG and PDF from the command have plain paper.
- **Fonts in SVG:** text names the fonts Thrums uses, which a viewer that lacks them replaces with its own. PDF embeds the fonts.
- **Large drafts:** a 2000 by 2000 draft takes about 15 seconds as SVG (about 200 MB) and 20 as PDF; the window shows a busy cursor meanwhile.

## 2026-12-10: Stage 14 is printable loom cards

Decision: after stage 13 the user approved going on with loom cards, the next item on the "Later" list.

User's choices:
- **Threading and treadling cards:** a threading card (the shafts for each end), a treadling card (the treadles for each pick, or the shafts on a liftplan loom) and the tie-up, in one document with as many pages as needed.
- **Every thread, repeats marked:** one numbered line per pick and per group of ends, so the weaver can tick them off; where the sequence repeats, the start of each repeat is marked.
- **PDF and plain text:** the window writes a PDF; the CLI command `thrums cards` writes PDF or plain text.

## 2026-12-10: Stage 14 implementation choices

- **Order:** ends and picks are listed from 1, whatever the drafting convention, because that is the order of threading and weaving by number.
- **Repeats** are the shortest cycle of each sequence, counting a partial last repeat (as the Analysis section does). Each card states it once ("Repeats every 6 picks, 50 times."). Repeat starts are marked in the list only for repeats of 4 or more, so plain weave and other short repeats do not double the length of the card. A blank pick or end that breaks the cycle means no repeat is shown.
- **Threading lines** hold 8 ends and also break where a repeat starts.
- **Tie-up wording:** "the shafts each treadle raises" (rising shed) or "lowers" (sinking shed). On a countermarch loom each treadle line lists both: "raises 1, 2; lowers 3, 4" (the other way round on a sinking shed). Computed from the tie-up, not from loom references.
- **Paper:** Letter or A4 portrait, half-inch margins; A4 when the units are metric, Letter when imperial. The window does not ask; the CLI takes `--paper`.
- **Not included:** the draft picture tiled across pages (stage 13 left it for this stage, but the user chose threading and treadling cards only), and a print dialog (the user chose PDF and text).

## 2026-12-10: Stage 15 is the warp and weft quantity calculator

Decision: after stage 14 the user approved Claude's pick of the next "Later" item, the quantity calculator.

User's choices:
- **Inputs:** finished length per piece, number of pieces, fringe or hems per piece, loom waste, a warp take-up and shrinkage percentage and a weft take-up percentage. The percentages and loom waste start from cited figures (below), so the weaver can finish a piece and compare.
- **Sidebar, saved:** a Quantities section in the sidebar that updates as the draft changes; its inputs are saved in the .thrums file (format version 4). CLI: `thrums quantities`.
- **How much to buy:** for each yarn the weaver enters how much a cone or skein holds (grams or meters), and Thrums says how many to buy, rounded up.
- **The draft is the whole warp:** its ends are all the warp ends, as the width in reed already assumes.
- **Measure and compare:** optional lengths measured on the loom, off the loom and after finishing give the actual take-up and shrinkage beside the planned figure, and a button copies the actual figure into the plan.

Starting values (approved by the user after checking the sources): all from "Ask Madelyn" columns by Madelyn van der Hoogt, Handwoven magazine.
- **Warp take-up and shrinkage: 10%** of the on-loom length. "How Much Yarn Do I Need to Weave a Project?" (https://handwovenmagazine.com/calculating-yarn/): "I usually allow 10 percent for cottons and other spun yarns that do not shrink very much when woven in plain weave or similar structures", more for yarns or structures that shrink a lot. "How Do I Figure Out a New Warp Length?" (https://handwovenmagazine.com/determining-warp-length/) gives the base: "around ten percent of the on-loom length, depending on the weave structure."
- **Weft take-up: 10%.** calculating-yarn: "We also need to add 10 percent to the weft calculation to account for weft take-up."
- **Loom waste: 27 inches (68.6 cm).** calculating-yarn: "In Handwoven magazine projects, we allow at least 27" for total loom waste" (15 to 30 inches depending on the loom).
- No source gave a separate wet-finishing shrinkage figure, so warp take-up and shrinkage are one percentage; the measured comparison still shows them apart. The app labels these values as starting points from Handwoven magazine, to adjust from the weaver's own samples.

## 2026-12-10: Stage 15 implementation choices

- **Formulas:** on-loom length per piece = (finished length + fringe or hems) / (1 - warp take-up and shrinkage), because the source gives that percentage as a share of the on-loom length. Warp length = on-loom length x pieces + loom waste. Each pick uses the width in reed x (1 + weft take-up). Picks woven = picks per cm x on-loom length x pieces, shared among weft colors as in the draft's weft. Weight = length / the yarn's meters per kg.
- **Yarn lines:** palette colors linked to the same yarn are added together, since that is what is bought. A color with no yarn gets lengths but no weight, with a note saying to link a yarn.
- **How many to buy** is rounded up; a total that is exactly a whole number of cones is not rounded past it. A put-up in grams needs the yarn's count; without one Thrums says so.
- **Measured comparison:** take-up is on the loom to off the loom, shrinkage off the loom to finished, and both together on the loom to finished, each as a percentage of the earlier length. "Use for Next Piece" copies the combined figure, rounded to 0.1%, into the warp take-up and shrinkage.
- **Limits:** warp take-up and shrinkage from 0 to under 100% (the formula divides by what is left); weft take-up 0 to under 1000%; lengths and put-ups above 0; at least 1 piece.
- **Units:** the plan is stored in cm, grams and meters. The sidebar shows inches, ounces and yards with imperial units.
- **Undo:** each field is one undoable step when its editing finishes, like sett and picks.

## 2026-12-10: The user hands the rest of the "Later" list to Claude

Decision: the user asked Claude to finish the remaining "Later" items without waiting for input: take the recommended choice at each decision, find sources online, and skip anything that has no source until the user can help. Online yarn lookup (Ravelry) waits until the user can join. Each item is still its own stage and branch, and is merged into main once `scripts/check.sh` passes in a clean clone; choices are recorded here.

## 2026-12-10: Stage 16 is sett estimates from grist

Source: Thomas R. Ashenhurst, "A Treatise on Textile Calculations and the Structure of Fabrics" (1884), full text at https://archive.org/details/treatiseontextil00ashe (public domain), Appendix A and pp. 157-158.
- Diameter: "the square root of the yards per lb. is equal to the number of threads which, laid side by side, would cover one inch", "subject to a compression of ten per cent". His worked figures: 40's worsted 135, 30's worsted 117, 80's cotton 233 (table 234); his linen table agrees (40's linen 98).
- Structure: ends per inch = diameter x ends in the pattern / (ends + intersections in the pattern) (rules 44 and 45; e.g. 30's worsted, 4-end twill with 2 intersections: "As 6:4::117:78").

Choices (Claude, under the hand-over above):
- **Supersedes** the stage 9 rule that Thrums never estimates from grist alone; that decision expected sourced factors to be added later. The order is now: supplier setts, then measured WPI, then the count.
- **Yarns covered:** cotton, linen, and wool in the worsted count. Ashenhurst covers spun silk "as cotton", but Thrums cannot tell spun from reeled silk, so silk gets no estimate from the count. His woollen tables do not follow a stated rule, so woollens (and every other fiber) get none either. Plied yarns use their own yards per pound.
- **Closest sett:** Ashenhurst's figure is the sett at which threads lie side by side, a firm cloth. Estimates from the count say so ("the closest sett for the yarn"), and the sett warning fires only when the sett is denser than it, never when it is more open.
- **Other structures:** satin, lace, basket and other weaves now get an estimate (from WPI or the count) using the ends and intersections of the draft's own cloth repeat: intersections are the changes between over and under along each pick, counted around the repeat and averaged over its picks. Without a woven repeat, or without a draft (the CLI), there is still no estimate for them. Plain weave and twill keep their fixed factors (1/2 and 2/3), which are Ashenhurst's for 2 ends with 2 intersections and 4 ends with 2.

## 2026-12-10: Stage 17 is fabric simulation

Choices (Claude, under the hand-over above):
- **A fourth drawdown mode, "Fabric Simulation"** (View > Drawdown, Ctrl+Alt+K; also the export dialog and `thrums render --drawdown fabric`). It draws like the thread drawdown, but each end and pick is as wide as its yarn fills its space: cover = yarn diameter x threads per cm (the sett for the warp, picks per cm for the weft), capped at 1 (threads touching) and floored at 0.15 so a thread never vanishes. Where neither thread covers, the paper shows through as a hole. The thread drawdown is unchanged.
- **Yarn diameter:** 1 / WPI when measured, else Ashenhurst's threads per inch from the count (stage 16, same source and same yarns covered). No other diameter rule is used, so nothing is invented.
- **Unknowns:** threads without a sizable yarn, or a side with no sett or picks per cm, are drawn at the thread drawdown's usual width (0.84), and the status bar says what is guessed when the mode is chosen.
- **Not simulated:** cells stay square (a sett that differs from the picks per cm does not stretch the picture), and yarn take-up, beat, fulling and thread deflection are not modeled. Simulating those would need sourced models; left for the user.

## 2026-12-10: Stage 18 is block drafting (block substitution)

Sources:
- Summer and winter: Schacht Spindle Co., "Summer and Winter", https://schachtspindle.com/blogs/archives/summer-and-winter. Block A 1-3-2-3, block B 1-4-2-4; tie-up tabby A 1-2, tabby B 3-4, pattern A1 1-3, A2 2-3, B1 1-4, B2 2-4; a block is woven tabby A, pattern 1, tabby B, pattern 2.
- Twill blocks: Handwoven, "Turned Twills Defined" (Madelyn van der Hoogt), https://handwovenmagazine.com/turned-twills-defined/: pattern 1/3 twill, background 3/1, four shafts for each block.

Choices (Claude, under the hand-over above):
- **The draft being edited is the profile** (Draft > Substitute Blocks..., `thrums blocks`): each shaft is a block, each end and pick one block square, and a filled tie-up (or liftplan) square weaves that block as pattern on that pick, whatever the profile's shed type. The full draft opens in a new window, so the profile is not changed and there is nothing to undo.
- **One square = one unit** of 4 ends and 4 picks, for both structures (the Schacht page treats a summer and winter block as 4 ends by 4 picks). Larger blocks are made by repeating squares in the profile.
- **Summer and winter** generalizes the source's two blocks to n blocks on 2 + n shafts: tabby B raises every pattern shaft, and pattern treadle 1 (2) raises shaft 1 (2) with the pattern shafts of the blocks filled in the profile tie-up row.
- **Twill blocks:** each block threaded straight on its own 4 shafts; pattern raises one shaft a pick, background three, both stepping one shaft a pick.
- **Treadles or liftplan:** a treadled profile using one treadle a pick gives a treadled draft (summer and winter: 2 tabby treadles plus 2 per profile treadle; twill blocks: 4 per profile treadle); otherwise a liftplan. The loom is a custom rising-shed loom with exactly the shafts and treadles needed; use Change Loom to move it to a real loom.
- **Colors:** each unit takes its profile end's and pick's colors, tabby picks included.
- **Left out for lack of a full source:** M's and O's, huck, crackle, Bronson, overshot and other block weaves. The pages found give only their threadings (and M's and O's has restrictions), not tie-ups and treadlings. They can be added when the user supplies or approves a source.

## 2026-12-11: Sidebar sections at start

Decision (user request): only the Draft and Loom sections start expanded in a new window. Cloth, Yarns, Quantities, Palette, Analysis and Warnings start collapsed; their headings, and the counts in them ("Yarns (1)", "Warnings (2)"), still show. Each window starts this way; the open or closed state is not saved between sessions.

## 2026-12-14: Test infrastructure

Decisions (user request: a reference corpus, fixtures for every past file format, steadier performance tests, a coverage report, reproducible Hypothesis failures):
- **New dev dependency `pytest-cov`** (beyond SPEC section 2; the user asked for it). It only reports: `scripts/check.sh` prints branch coverage for `thrums.core`, `thrums.io` and `thrums.app` after the behavior tests, with no threshold. The UI and CLI are left out of the report, as asked.
- **Reference corpus** (`tests/corpus/`): 24 drafts, within the requested 20 to 30. 13 are real WIF files written by other programs: WIFViewer samples (MIT), WeaveDreamer test files (GPL-2.0-or-later) and the WIFStandard 1.1 example (CC BY 4.0). All three licenses are compatible with GPL-3.0-or-later, and their texts are kept in `tests/corpus/licenses/`. The other 11 are constructed from structure definitions to reach 12 to 32 shafts and cover yarns, draw cloth, skeleton tie-ups, and unthreaded and doubled ends. `corpus.json` records each file's source URL at a fixed commit and its license.
- **Left out of the corpus:** drafts from handweaving.net, books and magazines, because their terms don't allow redistribution. That includes WeaveDreamer's test files that came from handweaving.net. WeaveCue's sample was also left out because it has no [WARP] section.
- **Expected drawdowns** are worked out by `tests/corpus/build.py`, using its own WIF reader and weaver that share no code with Thrums. The convention check reads the rendered cells back and places them using the convention's rules, not the layout code.
- **Rising Shed disagreement:** `weavedreamer-dummy.wif` has no Rising Shed line. Its expected drawdown follows the stage 12 decision (a missing line means a sinking shed), even though WeaveDreamer probably meant a rising shed. The decision is unchanged.
- **Format fixtures** (`tests/fixtures/formats/`): one file for each draft format version (1 to 4), plus settings, the loom preset schema, the yarn schema and a Thrums-written WIF. Each was written by the tagged stage that first wrote that version (`generate.py`). A test fails when a version has no fixture, so a future version bump must add one.
- **Performance budgets** are checked against the best of 7 timed runs after one untimed warm-up, all through `tests/budgets.best_time`. Before this, a test took the best of 3 or 7 runs. Setting `THRUMS_PERF_RUNS` takes more runs. `scripts/check.sh` now runs them as a separate step after the behavior tests, and the thresholds are unchanged.
- **Hypothesis:** `scripts/check.sh` picks a seed, prints it, and passes `--hypothesis-seed`. `THRUMS_HYPOTHESIS_SEED=<seed> scripts/check.sh` repeats the run. Each run uses a new seed, so the gate keeps exploring new examples. Every profile prints `@reproduce_failure` for a failing case. The default profile keeps no example database, so a run depends only on its seed. The pytest header shows the seed.

## 2026-12-14: WIF shed default, Flip Shed, recovery safeguards, quick check

Decisions (user request):
- **A missing Rising Shed line in a WIF file now means a rising shed.** This replaces the stage 12 default (sinking, from the WIF 1.1 text's "optional booleans are false"). The evidence is `tests/corpus/drafts/weavedreamer-dummy.wif`, written by WeaveDreamer with no Rising Shed line. Under the old default its whole drawdown came out inverted. Most drafting software assumes a rising shed, and a wrong guess inverts the whole cloth. A value Thrums can't read (for example "maybe") counts as missing. The note shown on opening reads: "This file doesn't say whether shafts rise or sink. Thrums assumed they rise. If the cloth looks inverted, use Draft > Flip Shed."
- **Draft > Flip Shed** (one undoable step; CLI `thrums flip-shed FILE -o OUT`) switches the loom between a rising and a sinking shed. It keeps the tie-up and treadling (or liftplan), so the cloth turns over. That is unlike Change Loom, which keeps the cloth. It works on any loom type, because the loom types fix only the control mode. In draw cloth mode the drawing turns over too. The status bar says "Shafts now rise." or "Shafts now sink." and adds "Undo to go back."
- **WIF export** always writes Rising Shed=true or false, already the case since stage 12; a test now holds it for both sheds and for every fixture.
- **Crash recovery never hides a draft.** If a recovery copy's metadata file is missing or damaged (cut off, not an object, wrong types), the copy is still offered as an untitled draft from an unknown file. Before this, damaged metadata made Thrums skip the copy forever, so a good draft could not be recovered or discarded. A copy that is itself damaged is never deleted. The warning now says in plain words that the copy was kept, and where: "The saved copy of NAME is damaged and could not be opened. It has been kept, in case it can be rescued, at: PATH". The technical reason goes only to the log.
- **`scripts/check.sh --quick`** runs ruff, mypy and pytest without the coverage report or the performance budgets, for day-to-day work. Only the full `scripts/check.sh` counts as done; CLAUDE.md says so.
- **`scripts/render_corpus_compare.py OUT_DIR`** writes side-by-side PNGs of corpus drafts: the full draft, the cloth in color, and the cloth as threads. You can compare them by eye with other programs. It is not part of `check.sh`.

## 2026-12-14: Usability safeguards

Decisions (user request: novice-behavior scenario tests, a text and interface check, click budgets, and a persona walkthrough script):
- **Novice scenarios** (`tests/ui/test_novice_scenarios.py`, in `check.sh`) drive the real window with real mouse and key events through `tests/ui/novice.py`. Only the system file chooser and question boxes are replaced, with answers from a queue. An empty queue means the user presses Cancel or Escape. The core tasks are: open a draft, edit the threading, change a thread color, save, make a loom card. Each is run with double-clicks, clicks 1 px inside a cell's corners and edges and on its border line, repeated clicks and commands, a drag that never lets go, Cancel or Escape at every question of every menu command, undo and redo past both ends, closing and quitting with unsaved changes (Cancel, Save, Discard, and Cancel at the file name), a crash mid-task, saving before naming, exporting cards before saving, changing the loom halfway, opening a damaged file, the keyboard alone, and 200% scale.
- **What passing means:** the saved file always matches what the user chose; no exception; every change made without a question is undone in one step; and afterwards no menu, dialog or half-finished stroke is left (`User.assert_normal`).
- **200% scale** runs the core-task, imprecise-hand and interface-rule tests a second time in a separate pytest process with `QT_SCALE_FACTOR=2`, because Qt reads the scale once at startup. That process checks that the device pixel ratio really is 2.
- **Double-clicks:** the canvas already ignores the second click of a double-click, because QAbstractScrollArea drops the double-click event. That is the right behavior: the second click can't undo the first, or land on the cell next door when the hand moves. The tests now hold it.
- **Keyboard:** Tab now also visits the warp and weft color bands, after the editable grids, so thread colors can be painted without a mouse. New **Tools > Next Color (])** and **Previous Color ([)** choose the color to paint, with a status message naming it. All menus and items have unique access keys: Close &Window, Weft Colors &as Warp, T&ools, &Custom, Treadling Read Bottom &Up and &Paper Texture changed to remove clashes.
- **Default cell size is now 24 px** (`DEFAULT_CELL`; was 16). "Actual Size" and "Zoom 100%" mean 24 px. Each draft cell is a click target, and 24 px is the WCAG 2.2 minimum target size (2.5.8); at 16 px the grid numbers were 10.6 px. A zoom setting the user has already saved is kept.
- **Text checks** (`tests/user_text.py`, `tests/ui/test_interface_rules.py`): user-facing text is found by reading the source, not by running it. That covers `tr()` and `translate()` strings, raised error messages (except internal ones: `NotImplementedError`, `AssertionError`, `KeyError`, `RuntimeError`), notes and warnings, `message=` values and CLI output. Log calls are skipped. The jargon list is: exception, None, null, index, indices, JSON, schema, traceback, stack trace, NaN, boolean, integer, string, parse, parsed, parser, enum, dict, UUID, stderr, stdout, errno, regex, serialize, payload, argv, the internal names num_ends, num_picks, num_shafts and num_treadles, "invalid literal", and Python's TypeError, ValueError and KeyError. "None", "NaN", "JSON", "UUID" and "Errno" match only when capitalized, so "none of the shafts" is fine. The single exception is "JSON" in the CLI's `--json` option help.
- **Readability:** every error and warning message must be at most grade 8 by the Flesch-Kincaid grade formula. Placeholders count as one short word, and syllables are counted by a simple vowel-group rule. Before the fixes the mean was grade 1.7 and 6 messages were above 8.
- **Messages rewritten** so they pass, keeping their meaning. For example "damaged JSON at line 3" became "the file is damaged and cannot be read (line 3, column 5)"; "negative size" became "the number of ends and picks cannot be negative"; "unsupported format version 9" became "Thrums cannot open drafts saved in file version 9". A liftplan loom's treadle count now shows "0 (liftplan)" instead of "None".
- **Interface rules:**
  - Every action is in a menu (no shortcut-only actions).
  - Every canvas key has a menu or mouse equivalent.
  - No custom right-click menus.
  - Every tool button has a tooltip.
  - Text is at least 14 px (the interface's body size): widgets in the main window with every sidebar section open, widgets in 13 dialogs, and the shortcuts sheet (its headings and keys went from 13 to 14 px). Grid numbers are at least 14 px at the default zoom.
  - Buttons, combo boxes, spin boxes and text fields are at least 24 x 24 px, in the window and in the same 13 dialogs.
- **Loom cards** print no text smaller than 10 pt; they are read at the loom, often at arm's length. Notes, labels and marks went from 9 to 9.5 pt to 10 pt, and the footer from 8 to 10 pt. The sizes live in `cards_pdf.CARD_FONT_SIZES`, which the test reads.
- **Click budgets** (`tests/ui/click_budgets.py`) count clicks, key presses and answers in file choosers. Mouse budgets: open a draft 4, edit the threading 1, change a thread color 3, save 2, save a new draft 4, make a loom card 3. Keyboard budgets: open 3, edit the threading 3, change a thread color 5, save 1, make a loom card 3. A task that takes more fails. Lower a budget when a task gets shorter, and raise one only with the user's agreement.
- **Opening a file that can't be read** now shows its warning through `ThrumsApp.show_warning` (which takes an optional parent window), so tests can answer it. Help > About goes through `show_notes`, for the same reason.
- **Persona walkthrough** (`scripts/persona_walkthrough.py`, not in `check.sh`): an agent drives offscreen Thrums from screenshots as a persona, and the run ends in a findings report.
  - Three personas, defined by needs rather than age: a weaver new to drafting software; a weaver with weaker eyesight, whose screenshots are blurred by shrinking them 2.2 times and enlarging them again; and a weaver with less precise hand control, whose clicks land up to 6 px off and come out as double-clicks 15% of the time.
  - Two drivers. The stepwise driver writes a screenshot and waits for an action file, so any agent or a person can drive it. The api driver calls Claude through the `anthropic` package, which is not a Thrums dependency (`uv run --with anthropic ...`), and costs money.
  - The outcome is checked from the files, not from the agent's word.
  - The first run (2026-12-14) used the stepwise driver, driven by the coding agent in this session; see CHANGELOG.

## 2026-12-14: Persona fixes

Decisions (user request: fix the six persona walkthrough findings, plus Ctrl+S after Save As and mypy over `scripts/`):
- **Print Loom Cards** (File > Print Loom Cards..., Ctrl+P) uses the system print dialog and prints the same pages as Export Loom Cards (`cards_pdf.paint_cards`, at 72 dots per inch so one unit is one point). Letter or A4 follows the paper chosen in the print dialog. When it is done, a note says how many pages went to which printer.
- **After every export** (WIF, image, loom cards) a note names the full path, with Open (the system's program for the file), Show in Folder and Close. The note does not block, so a task takes no extra clicks and the click budgets are unchanged; a new export replaces the old note. If the system can't open the file, the note says so in plain words. The status bar message stays as well.
- **Saving** is shown in the sidebar's Draft section, in a new File row ("Not saved yet", "Saved as twill.thrums", "twill.thrums, with unsaved changes"), and in the window title. There is no dialog on each save: that would cost a click on every Ctrl+S.
- **Failures:** a menu command the draft refuses now explains itself in a dialog titled "Nothing Was Changed" (and the status bar). A refused click on the grid keeps the red flash on the cell, where the weaver is looking, plus the status bar message: a dialog on every refused click would get in the way.
- **Interface rule:** a function that puts a save, export, print or failure in the status bar must also report it another way (a dialog, a note, the sidebar). The check reads the source of the main window and application.
- **Resize Draft** asks "What goes in the new ends and picks?" when the draft grows: "Continue the pattern" (the default) or "Leave them empty". The choice is greyed out until a number goes up. Continuing repeats the shortest repeat of the existing ends (threading and color) or picks (treadling or liftplan, and color); if they don't repeat, all of them are repeated. Resizing and filling are one undo step (`ResizeDraft(continue_pattern=True)`).
- **Fill to Edge** without a selection opens with the repeat it finds: the shortest repeat of the threads before the first empty one. The labels are "First end" and "Last end" (or picks) in all the range dialogs, instead of "From" and "To". The line under the fields reads, for example, "Repeats ends 1 to 4 across the rest of the draft, so ends 5 to 12 become copies of them." When there is nothing to fill it says why: the range is the whole draft, the range has no threading yet, or the rest already repeats it.
- **View > Text Size:** Normal (100%), Large (125%), Larger (150%), remembered in settings (`text_size`). It scales the interface font and the padding around text in menus, the sidebar, dialogs, the status bar and the shortcuts sheet. The sidebar gets wider with it. The draft's zoom, exported images and loom cards are separate.
- **Shortcuts sheet:** it uses more columns when the window is wide enough, and scrolls with the arrow, Page, Home and End keys or the wheel when it is still taller than the window (any other key closes it). Before this it ran off the bottom of an 1100 x 760 window even at Normal size.
- **Contrast (WCAG 2.2 AA, 4.5:1)**, checked two ways in both themes:
  - By color: ink, grey secondary text, accent and error on the paper and panel colors, and ink on the hover, pressed, checked and menu-selection tints.
  - As drawn: the text color of every enabled label, button and field, against the color most of the widget is actually painted, in the main window with every section open and in 15 dialogs (disabled controls are exempt, as WCAG allows).
  - One token failed: the Evening theme's error color on panels was 4.21:1. It changed from #D9705F to #E07B69 (4.71:1). The error color now counts as text in the theme's contrast table (it was checked as a graphic at 3:1).
- **Sidebar at small windows:** at Normal size every section heading shows without scrolling in 1100 x 760 and 1024 x 700 windows; at Large and Larger the sidebar scrolls. At every size each heading can be scrolled into view whole, and none is squeezed or shortened. To make room, a closed section keeps no space below its heading, the gap between sections went from 12 to 6 px, and the heading padding is slightly smaller. At 1024 x 700 the sections take 641 px of a 643 px sidebar, so any new sidebar row will need room found elsewhere (the check will say).
- **Button spacing:** at least 16 px between neighboring buttons in a dialog's button row, including message boxes. A small proxy style (`ThrumsStyle`, Fusion underneath) sets the button box spacing; the check measures it in 15 dialogs and a message box.
- **Ctrl+S after Save As:** a test opens Qt's own file chooser, picks a name, then presses Ctrl+S. Without a fix the keystroke went nowhere, because the window did not get the keyboard back when the chooser closed (offscreen, at least). Now every file chooser hands the keyboard back to its window (`MainWindow._after_chooser`).
- **mypy covers `scripts/`** (pyproject `files`). `make_paper_texture.py` passes `b"PNG"` as the format. `persona_walkthrough.py` has two narrow ignores: the optional `anthropic` package, and a missing `__getitem__` in PySide6's QKeySequence stubs.

## 2026-12-15: Persona fixes, review

Decisions (user review of the persona fixes):
- **Approved as built:** saves shown in the sidebar File row and the window title (no dialog); refused grid clicks keep the red flash and the status message; the sidebar spacing at 1024 x 700; the Evening error color #E07B69.
- **Rule for the sidebar's room:** when the sidebar runs out of room, collapse rarely used sections by default. Do not reduce its spacing or padding any further.
- **Button spacing, any two buttons side by side:** the 16 px rule now covers every pair of buttons in a row, not only a dialog's main button and Cancel. `style.button_row()` makes such rows; the check measures the main window with every sidebar section open (at Normal and Larger text) and 15 dialogs. Widened: Change... and Edit... (Loom), Library... and New..., Colors and Edit... (Yarns), Add and Edit... (Palette), and the color buttons in Color Sequence. The palette's color swatches are a grid of chips, not buttons with words, and are not covered.

## 2026-12-15: User guide, website, and three usability items

Decisions (user request: parts A to C on `user-docs-and-extras`):
- **Tie-up notation label:** when the drafting layout's filled-cell meaning differs from the loom's shed (for example the American layout on a sinking-shed loom, or the European layout on a rising-shed loom), the canvas shows "Filled = shaft rises" (or "sinks") by the tie-up's treadle numbers, or the liftplan's shaft numbers, on the side away from the grids, so it never covers a cell. It uses the interface font at the current Text Size, ink on the panel color. It is on screen only: loom cards already say "raises" or "lowers" in words, and exported images are unchanged.
- **Draft size opens Resize Draft:** the Size value in the sidebar's Draft section is now a button showing the size ("36 ends, 30 picks") that opens Resize Draft. The button is taller than the label it replaced, which put the Warnings heading off the bottom at 1024 x 700. Following the sidebar room rule (2026-12-15, review), the **Loom section now starts closed** (it is set once per draft, and the status bar names the loom); its heading shows a summary, "Loom - 4 shafts, rising shed". This replaces "Draft and Loom start open" (2026-12-11); `test_only_draft_and_loom_start_expanded` became `test_only_draft_starts_expanded` and also checks the summary.
- **Shortcuts confirm like menus:** a test saves, saves as and prints once from the menu command and once with its shortcut (Ctrl+S, Ctrl+Shift+S, Ctrl+P), and compares everything the weaver is told: notes, dialogs, the status bar, the sidebar File row and the window title. They were already the same (a shortcut triggers the same action); the test keeps it so. Export WIF, Export Image and Export Loom Cards have no shortcuts.
- **Help > User Guide** opens the published guide in the web browser; if the browser cannot be opened, a message gives the address. install.sh's help line points to the guide's install page, and its last line names the guide.
- **User guide (docs/user/):** committed as it was, then brought up to date. Screenshots were regenerated, and the tutorial crops now keep the end and pick numbers whole. Every menu path, label, section name and shortcut was checked against the app: Notes became Warnings (Notes only when there is nothing but advice), Show Warnings marks the squares (it does not open the section), and the guide gained Text Size (first, on the start page, the tour and in When something goes wrong), Print Loom Cards, the export notes, the File row, Resize's question, Fill to Edge, Flip Shed and the notation label. The repo README now starts with the guide's link and the install line.
- **Menu-path check:** `tests/ui/test_user_guide.py` finds every bold menu path in docs/user/*.md and README.md (**View > Text Size > Large**) and fails if the app has no such command, or if a shortcut written right after it is not that command's shortcut.
- **install.sh test:** `tests/test_install_script.py` runs the installer in a temporary home folder with THRUMS_SKIP_SYSTEM=1: install, run again (update), then --uninstall. It checks that the menu entry starts the installed program by its full path (Exec and TryExec), and that the entry, file type and icon are removed again. To install from the working tree, install.sh accepts THRUMS_SOURCE (default: the GitHub repository). Packages come from uv's existing cache; uv may check its package index over the network, because offline it can only resolve when that index is already cached.
- **Dev dependencies added:** Pillow (the screenshot script draws callouts with it) and Zensical, pinned at 0.1.6 (the latest release, 2026-12-08), for the website. Zensical rather than Material for MkDocs, which is in maintenance mode.
- **Website:** `scripts/build_site.py` copies docs/user/*.md and images/ unchanged into build/site-src (so the pages keep their layout, and docs/user/tools/ is not published), adds a stylesheet generated from thrums/ui/theme.py and the app's font files with their licenses, then runs `zensical build --strict --clean` with `zensical.toml`. Strict mode fails on a link to a missing page or anchor, or a missing picture. External links are not checked.
  - Navigation: Start here, Install, Your first draft, A tour of the window, Your loom, Colors, Saving, opening and sharing, Loom cards, When something goes wrong, Glossary. Search is on.
  - Style: Zensical's light and dark schemes take the Light and Evening themes (paper, ink, panel color for the header and footer, indigo links, madder for the current page). Fonts: IBM Plex Sans, Fraunces headings, IBM Plex Mono; Zensical's Google Fonts link is turned off, so the site makes no font requests elsewhere. Body text is 18 px (Zensical's is 16 px).
  - Contrast: every text color the site draws on a background is held to 4.5:1 in both schemes (`build_site.low_contrast`, also run by the tests and before every build). Madder on light paper is 3.7:1, so for text it is darkened toward ink just until it passes.
  - `tests/test_site.py` builds the site (about a second) and checks the pages, the order, the fonts, the colors, the contrast, and that a broken page link, anchor or picture fails the build. So check.sh covers the site too.
- **Publishing:** `.github/workflows/user-guide.yml` builds the site on every push to main (and by hand) with only the dev tools (no Qt), and deploys it with GitHub Pages' own actions. The guide's address is https://lubell.github.io/thrums/.

## 2026-12-15: User guide branch, review

Decisions (user review of `user-docs-and-extras`):
- **Loom starts open again** (the 2026-12-11 decision stands; the "Loom starts closed" part of the entry above is reversed). Its heading summary is gone too, so only Draft shows a summary when closed, as before. To keep every heading visible at 1024 x 700 without less spacing, the draft size is a **link-style button**: underlined indigo text, no frame, at least 24 px tall (the click target minimum), instead of a framed button 33 px tall. It still opens Resize Draft, shows a pointing hand, and has a focus frame.
- **Installer test is a network test:** marked `network` (a new pytest marker). Before running, it checks that pypi.org can be reached; if not, it is skipped with the reason "no network: install.sh needs uv to reach pypi.org", which pytest lists at the end of every run (`-ra`), so check.sh never passes it silently. A test checks the offline skip itself.
- **Loom details said once:** `describe_loom` leaves out the shaft and treadle counts when the loom's name already has them ("Generic jack loom, 4 shafts, 6 treadles"), so loom cards, image headers, text views and CLI messages no longer repeat them. A count is matched as a whole number ("4 shafts" is not found in "24 shafts").
- **Notation line in exported images:** when the layout and the shed disagree, exported images (PNG, SVG, PDF, and `thrums render`) get a line below the drawing: "Filled tie-up squares: shafts that rise" (or "liftplan squares", "sink"). It is below rather than in the header so it shows even without the title and loom line, and so the drawing keeps its place. It is a render option (`RenderOptions.notation`), off for the canvas, which has its own label; not for the cloth alone.
- **Weekly check of outside links:** `.github/workflows/guide-links.yml` runs lychee every Monday (and by hand) over docs/user/*.md and README.md, web addresses only, including the install line in code blocks. Problems go into the run's summary and a new issue. It is separate from the publishing workflow, so it never blocks a deploy. The guide's issues address became a real link, so the site and the check both see it.

## 2026-12-15: Phase 2 (phone and tablet app) starts; desktop releases

Decisions (user request: start phase 2 with `MOBILE-SPEC.md`):
- **MOBILE-SPEC.md is part of the source of truth** for mobile work, alongside SPEC.md and this file. Its section 13 rules are in CLAUDE.md.
- **One repository, one main (MOBILE-SPEC section 0):** the desktop app stays in `thrums/`, the web app goes in `web/`. There is no long-lived mobile branch: every piece of work, desktop or mobile, gets a short-lived branch from main (mobile stages: `mobile-mN-name`) and merges back after approval. Once `web/` exists, `scripts/check.sh` runs both the desktop and the web gate. Desktop fixes and mobile stages can be in progress at the same time.
- **Users receive releases, not main.** Developers get the repository; desktop users get a wheel of `thrums/` from a tagged release, which changes only when a `desktop-v*` tag is pushed (with approval); phone and tablet users get the web app from its published address, from stage M4. Nothing of the web app is published before M4.
- **Release workflow:** `.github/workflows/desktop-release.yml` runs when a `desktop-v*` tag is pushed. It builds the wheel with `uv build`, runs `scripts/check_wheel.py` on it, and creates a GitHub Release with the wheel attached (`gh release create --verify-tag`), named "Thrums VERSION for Linux desktops". Below 1.0 it is named "Thrums VERSION (beta) for Linux desktops" and marked as a pre-release. It does not run the test suite: the tag goes on a main commit that passed `scripts/check.sh` in a clean clone.
- **What the wheel may hold:** `scripts/check_wheel.py` fails if any file is outside `thrums/` and its `.dist-info` (so never `web/`, tests or docs), if compiled caches are inside, if a required file is missing (the packages, and `resources/desktop`, which install.sh reads), if the `thrums` command is not declared, or if the version is not the tag's. `tests/test_wheel.py` runs it on a wheel built from the working tree (a `network` test, because uv fetches the build backend) and checks its rules on made-up wheels.
- **One version number:** `__version__` in `thrums/__init__.py`; pyproject reads it (`dynamic = ["version"]`, hatchling's `[tool.hatch.version]`, no new dependency). It is now **0.9.0**, released as `desktop-v0.9.0`: beta testing runs for the next months, so versions below 1.0 are the beta. The tag `desktop-vX` must name the same version, or the release fails. The WIF header test now expects the current version rather than "0.0.0" (WIF files record the version that wrote them; the stage 12 fixture keeps its "0.0.0").
- **install.sh installs the newest desktop release:** it reads GitHub's list of releases (newest first) and installs the first wheel attached to a `desktop-v*` release, whether or not it is marked as a pre-release (GitHub's "latest release" would skip pre-releases, so it is not used), with `uv tool install` (`--reinstall` when updating). Users no longer need git; the git check became a curl check (the install line itself uses curl). `THRUMS_SOURCE` still overrides what is installed; `THRUMS_RELEASES` overrides where releases are listed (for tests). If no desktop release is found, nothing is installed and it says to check the internet connection. The list comes from GitHub's API without signing in, which allows 60 requests an hour from one address, plenty for an installer.
- **Installer test:** builds a wheel from the working tree and serves a made-up release list as a file:// address, newest first: another kind of release (`mobile-v0.1`), then the desktop release with that wheel, then an older desktop release. Install must pick the newest desktop wheel, a beta marked as a pre-release; the update must pick the newest, a full release, over an older beta that no longer exists. A `git` that records any call is first on PATH, and must never be called. New tests also cover a list with no desktop release and an unreachable list.
- **User guide:** the install page's "Thrums needs a program called git" help became "curl: command not found"; Updating says it installs the newest release.

## 2026-12-15: Beta version and installer compatibility

Decisions (user review of `desktop-releases`):
- **0.9.0, not 1.0:** desktop releases below 1.0 are the beta, titled "(beta)" and marked as pre-releases on GitHub. install.sh installs the newest desktop release whether or not it is marked as a pre-release; the installer test covers both.
- **install.sh and releases stay compatible:** install.sh is downloaded from main, but the app comes from the latest release. Rule in CLAUDE.md: install.sh on main must work with the latest published desktop release; never merge an install.sh change that needs a newer release than the one published. `test_this_install_sh_works_with_the_published_release` (a `network` test) runs this install.sh against GitHub's real list of releases in a temporary home folder and checks that the installed version is the newest desktop release's and that PySide6 imports. Offline it is skipped with "no network: install.sh needs to reach api.github.com for the releases" (or the pypi.org message).
- **M0 (approved plan):** install.sh will install `thrums[gui]` from the release wheel's address. It must keep working with 0.9.0, which has no gui extra: uv only warns about the missing extra, and the window still opens. The M0 installer test checks both.

## 2026-12-15: Stage M0, groundwork (mobile-m0-groundwork)

Decisions (MOBILE-SPEC stage M0, the user's M0 request and its follow-ups):
- **PySide6 is the optional `gui` extra** (MOBILE-SPEC section 3). Without extras, thrums installs numpy, jsonschema and platformdirs only (`tests/test_gui_extra.py` reads uv.lock). For development, a `gui` dependency group (`thrums[gui]`) is in uv's default groups, so `uv sync` and check.sh still have the window, and the website build (`--only-dev`) still has no Qt. `thrums gui`, `thrums render` and `thrums cards -o FILE.pdf` stop with a plain message when PySide6 is missing ("... needs PySide6, which is not installed; install Thrums with its window: uv tool install "thrums[gui]", or use the install line at ..."), exit status 2, no traceback.
- **install.sh installs `thrums[gui] @ <wheel address>`**, in the same commit as the extra (the approved M0 plan; MOBILE-SPEC section 3 still says `@ git+https://...`, superseded by section 0). With `THRUMS_SOURCE` it installs `thrums[gui] @ <that source>`. **0.9.0 has no gui extra:** uv prints only a warning ("does not have an extra named `gui`", hidden by install.sh's --quiet), installs, and the window opens; `test_asking_for_the_gui_extra_of_0_9_0_only_warns` checks this, and the live test runs this install.sh against the published release (0.9.0) and opens the window.
- **Update from 0.9.0:** `test_updating_a_0_9_0_install_keeps_the_window` downloads 0.9.0's own install.sh, installs 0.9.0 with it (no extras recorded), then updates with this install.sh to a wheel built from the working tree: uv records the gui extra, PySide6 is there, and the window opens. The window check starts the installed app as the menu does (`thrums gui`, offscreen) and requires its main window to be showing.
- **Python: the computer's own when it is new enough.** install.sh sets `UV_PYTHON_PREFERENCE=system` and asks uv for `--python ">=3.12,<3.15"`, Thrums's own range (a test keeps it equal to pyproject's requires-python; `UV_PYTHON` overrides it, for tests).
  - Measured on a clean setup (empty home folder, no uv, no package cache), installing 0.9.0, bytes received: with the computer's own Python 3.12, 0.9.0's installer 128 MB and the new one 127 MB, neither downloading Python. **uv's default already used the computer's own Python** when it had none of its own, so the setting makes the choice explicit rather than smaller. With no Python 3.12 or newer, both about 163 MB (Python included).
  - The measurement found a real problem, also in 0.9.0's installer: with no suitable Python, uv downloaded the newest, **Python 3.15.3**, although Thrums declares `<3.15` (uv ignores a package's upper bound when choosing a Python). The window did open on 3.15, but Thrums is not tested there. Asking for the range fixes it: uv now downloads 3.14.
  - Tests (network): with only a Python 3.12 on PATH, nothing is downloaded and the tool runs on it; with no Python on PATH, uv downloads one into the home folder, within Thrums's range, and the window opens. Each uses a PATH holding only the commands install.sh needs.
  - The install page's wording ("about five minutes", "a few minutes") still fits and is unchanged.
- **Live installer test waits for GitHub:** `published_release` compares GitHub's release list with the newest pushed desktop-v* tag (from `git ls-remote`, which is never cached). While the list does not show it yet (cached up to 60 seconds, and the release workflow needs a little while), it asks again every 10 seconds for up to 90 seconds, then fails saying which release the list shows and which tag it expected. Tested offline with made-up lists. Tags are ordered by version (0.10.0 after 0.9.0).
- **Qt-blocked import test** (`tests/test_no_qt.py`): in a fresh Python with `sys.modules["PySide6"] = None`, every module of thrums.core, thrums.io and thrums.app, and thrums.convention, imports, and neither PySide6 nor thrums.ui ends up loaded. The module count is checked exactly. thrums.bridge joins the list automatically when it exists (stage M1).
- **Web stack** (`web/`, versions pinned exactly, `save-exact`, `engine-strict`): Vite 8.4.3, TypeScript 6.0.3, ESLint 10.17.0 with typescript-eslint 8.76.0 (strict, type-checked) and eslint-config-prettier, Prettier 3.10.3, Vitest 4.1.12, Playwright 1.66.0 (Chromium; a phone profile, Pixel 7, and a laptop profile). Constraints: this computer has Node.js 20.20; Vitest 5 and jsdom need Node 22, so Vitest 4 (the latest for Node 20) and no jsdom yet; typescript-eslint supports TypeScript below 6.1, so not TypeScript 7. The CI job uses Node 22.
- **UI library: Preact** (11.3.0; confirmed by the user), through the automatic JSX runtime (no Vite plugin). The screens ahead (library, settings, dialogs, the companion's readout) are state-driven, and Preact gives components and testable rendering for about 6 KB, while the canvas renderer stays plain TypeScript. The M0 build is 13 KB (6 KB compressed).
- **Pyodide 314.0.8** (Python 3.14, inside Thrums's range), pinned exactly in package.json. **jsonschema works there:** jsonschema 4.26.0 with its compiled rpds-py 0.30.0 (and numpy 2.4.6) load, so no ajv fallback is needed. `web/tests/pyodide/jsonschema.test.ts` copies the shared Python (not ui/, not fonts or textures) into Pyodide, loads the bundled loom presets and yarns through core/loom.py and core/yarn.py (each checked against its schema by core/schema.py) and checks a broken preset; the results must equal the same code run on the desktop. Pyodide fetches its packages from cdn.jsdelivr.net, so offline the test is skipped and its name says "skipped: no network". Pyodide also ships platformdirs (4.9.4), which the shared code now uses.
- **theme.json:** `scripts/export_theme.py` writes `web/src/theme.json` from thrums/ui/theme.py: both themes (colors, fonts, grain, warning alpha, rule mix) and the contrast rules, with the Python field names. `tests/test_export_theme.py` fails when it is out of date. Prettier leaves it alone (it is generated). `web/src/theme.ts` turns it into CSS variables and follows the system's dark mode.
- **check-web.sh:** npm ci (preferring the npm cache), eslint, prettier, tsc, vitest (verbose, so a skip shows its reason), vite build, Playwright. `scripts/check.sh` runs it after mypy whenever web/ exists, in quick runs too. Offline it still passes, with the Pyodide test skipped.
- **The wheel holds thrums/ only:** web/ is outside the package (`packages = ["thrums"]`), and `scripts/check_wheel.py` and `tests/test_wheel.py` fail on any file outside thrums/.
- **platformdirs for per-user folders** (`thrums/paths.py`; a new runtime dependency, `platformdirs>=4.3,<5`, at the user's request). On Linux the folders are exactly as before, `$XDG_CONFIG_HOME/thrums` (default ~/.config/thrums) and `$XDG_STATE_HOME/thrums` (default ~/.local/state/thrums), with empty, blank or relative XDG values ignored; `tests/test_paths.py` holds them. On Windows and macOS the folder name is "Thrums"; in the browser it stays "thrums".
  - **An absolute XDG variable is followed on every system**, with the folder named "thrums", as XDG folders are. The first CI run showed why: the tests keep their files in a temporary folder by setting XDG_CONFIG_HOME and XDG_STATE_HOME, and platformdirs reads those only on Linux, so on Windows and macOS the tests wrote to the real user folders. Otherwise platformdirs decides.
  - **Windows:** settings, looms and yarns in the roaming %APPDATA%\Thrums (they follow the user between computers), logs and recovery files in %LOCALAPPDATA%\Thrums. platformdirs' non-roaming defaults put both in one folder. **macOS:** both in ~/Library/Application Support/Thrums; what each keeps there (settings.json, looms/, yarns/, logs/, recovery/) never clashes, which a test checks on every system.
- **GITHUB_TOKEN for GitHub's API:** in the first CI run the live installer test failed on Linux with "rate limit exceeded": without signing in, GitHub allows 60 API requests an hour per address, and CI runners share addresses. When GITHUB_TOKEN is set (the Tests workflow sets it), install.sh and the test send it with the release list request. Users never need one.
- **Tests on Windows and macOS:** `.github/workflows/tests.yml` runs the Python tests (without the performance budgets) on Linux, Windows and macOS, and the web checks on Linux, on every push to a branch and on pull requests. It is information for now: it does not block releases or the website, and failures that happen only on Windows or macOS are reported, not fixed, in M0. When tests fail, the short list of failed tests becomes an annotation on the run, which GitHub's API shows without signing in (the logs need a signed-in account).

## 2026-12-15: Stage M0, review

Decisions (user review of `mobile-m0-groundwork`):
- **Preact confirmed** as the web app's UI library.
- **Windows and macOS jobs are non-blocking:** they still run on every push and post their failed tests as annotations, but they are named "not yet supported" and marked `continue-on-error`, so the workflow passes when only they fail (and GitHub no longer emails a failure for every run). A Linux or web failure still fails it.
- **docs/PORTABILITY.md** lists the current Windows and macOS failures, one line per test, as the checklist for when Windows and Mac support starts.
- Merged into main right away so the install.sh fix (Thrums's Python range instead of the newest Python, 3.15) reaches users, since the one-line installer reads install.sh from main.

## 2026-12-15: Stage M1, core in the browser (mobile-m1-core)

Decisions (MOBILE-SPEC section 4 and stage M1):
- **`thrums/bridge.py`** follows section 4's API: `open_bytes`, `new_draft`, `view`, `execute`, `undo`, `redo`, `save_bytes`, `validate`, `presets`, `yarns`, plus `close` (forget a draft) and `summary`. Every answer is `{"ok": true, ...}` or `{"ok": false, "error": {"code", "message"}}`; any unexpected exception becomes code `internal`, "Something went wrong inside Thrums. Nothing was changed.", and is logged, never sent as a traceback. Drafts are `app.Document`s held by id ("d1", "d2", ...). It imports no Qt (`tests/test_no_qt.py` now counts it) and is type-checked strictly.
  - **Where the spec's sketch was loose:** `open_bytes` and `new_draft` give `{doc_id, summary}`; `save_bytes` gives `{data, extension, summary}` (bytes inside the envelope, so failures look like every other); `execute` gives `{applied, refused, changed_region, violations, summary}`; `undo` and `redo` give `{done, changed_region, summary}`. `changed_region` is the desktop's own report (`Document.on_changed` and `last_touched`): the regions, and the 0-based ends and picks touched, or null for all.
  - **A refused change is not a failure:** a change that breaks a HARD rule returns `ok: true, applied: false` with the reasons in `refused`, exactly as `Document.execute` refuses it on the desktop; the draft and its undo history are unchanged.
  - **Commands in M1:** `set_cell`, `paint_cells`, `set_threading_shaft`, `set_warp_color`, `set_weft_color` (one palette index, or one per thread) and `end_stroke`, which ends a drag so the next change is its own undo step (the `stroke` id groups a drag's changes, as on the desktop). Indices are the stored 0-based ones. More commands join in the stages that need them.
  - **`view`** lays the grids out with `Convention.layout()`, which is new in `thrums/convention.py`: the ordering that `thrums/textview.py` used, moved there so the text view and the web app share it. It also returns `layout` (which stored shaft, end and pick each displayed row and column shows) so the app can map a tap back to a cell, and `shape`. The tie-up and liftplan show the layout's notation (the complement when it speaks of the other shed), as the desktop does. Grids are `{rows, cols, cells}`, with `cells` one byte per cell, row after row. A drafting layout is "american", "european" or the four settings.
  - **In-memory reading:** `thrums/io/native.py` gained `loads(text)` and `thrums/io/wif.py` `loads_wif(bytes)`, which `load` and `load_wif` now use; errors name no file, and the bridge adds the file's name. `MAX_THREADS = 4000` (the New Draft and Resize limit) moved from the dialog into `thrums/core/model.py`, so `new_draft` refuses the same sizes.
- **The wheel in the browser:** `web/scripts/prepare-python.mjs` (run by check-web.sh, `npm run dev` and `npm run build`) builds the thrums wheel from the checkout with `uv build` and puts it in `web/public/python/` with `manifest.json`, and copies Pyodide's runtime from the pinned npm package, with the wheels of Thrums's runtime dependencies and theirs (10 packages, resolved from pyproject.toml and Pyodide's lock file), into `web/public/pyodide/`. **The app serves all of it itself, never from a CDN**, as offline use needs (section 8); package wheels are downloaded from Pyodide's CDN once, checked against the lock file's sha256, and kept in `web/.pyodide-cache/` (npm ci empties node_modules). All three folders are generated and ignored by git. About 17 MB; the built app is 18 MB.
  - **Offline with nothing downloaded yet:** it writes `public/python/offline.json` instead, and the Pyodide contract test and the browser test are skipped with "no network" in their names, so the gate still passes offline as in M0.
- **Web Worker and typed client:** `web/src/bridge/worker.ts` loads Pyodide's own `pyodide.mjs` from `public/pyodide/` (not bundled by Vite), the packages and the wheel, and answers calls; `web/src/bridge/python.ts` holds the start-up and the call (Python's None becomes null, byte buffers are transferred, not copied), shared by the worker and the Node tests so the tests load what the app loads. `web/src/bridge/client.ts` is the typed client (`BridgeClient`, one method per bridge function, types in `web/src/bridge/types.ts`); it never throws, and if Python cannot start every call answers `not_ready`, "Thrums could not start its drafting engine. Reload the page to try again." Python starts loading as soon as the page does.
- **The placeholder page** (until M2) says when the drafting engine is ready and can open a .thrums or .wif file and show its size, so a browser test can prove the whole path.
- **Contract tests:** `tests/bridge_contract.py` is one script, standard library and thrums only, run by pytest on the desktop and inside Pyodide by `web/tests/pyodide/bridge.test.ts`, with the shipped files. On all 12 draft fixtures (the drawdown fixtures, the format fixtures and the WIF fixtures) it records every view in three layouts (each grid's hash, so the drawdowns), colors, violations, the saved .thrums and .wif bytes and a save-and-open round trip; for every loom preset, a series of edits, refusals, undos and redos; and the error answers. **The web and desktop results must be equal.** Save and open both ways: each side saves every fixture as .thrums and .wif, the other side opens them, and the drafts must be the same (the saved bytes are also identical). `tests/test_bridge.py` checks the bridge against the core directly (views against `compute_drawdown` and the reference drawdowns in every layout, the notation, edits, strokes, undo, refusals, errors, plain data).
- **Browser test:** `web/tests/e2e/bridge.spec.ts`, on the phone and laptop profiles, blocks every address but the app's own, waits for the engine, opens a .thrums, a .wif and a file of another type, and requires no errors.
- **Start-up time, reported, not budgeted yet:** about 5.2 s from page load to ready in headless Chromium on this computer (section 10's budget is under 5 s on the reference phone). In Node the steps take: Pyodide 1.5 s, the 10 packages 0.4 s, importing numpy 0.4 s, the rest of thrums.bridge (mostly jsonschema) 0.5 s. To look at when the budgets are measured.
- **Noted for later:** the draw cloth refusal message names a desktop menu ("Choose Draft > Edit Threads to edit them."), which the web app will need its own words for when it offers editing.
- **Reference Android device:** not yet recorded; it is the user's choice.

## 2026-12-15: Reference device and startup (after the M1 review)

Decisions (the user's, at the M1 review):
- **M1 approved** and merged. The bridge's result shapes recorded under stage M1 (for example `applied: false` for a refused change) are accepted.
- **Binding budgets run against an emulated mid-range Android phone** in Playwright's Chromium: 412 x 915 viewport, 4 times CPU slowdown, Chrome DevTools' "Fast 4G" network (1,012,500 bytes per second down, 168,750 up, 165 ms latency, from `Fast4GConditions` in devtools-frontend's NetworkManager.ts). It stands for a 3 to 4 year old mid-range phone such as a Samsung Galaxy A-series or a Pixel 6a. Enforced in CI on every change (MOBILE-SPEC section 10).
- **Real-device check:** the user tests every [review] stage on their own Pixel 6a with CalyxOS (no Google services, microG). Each review comes with short instructions for opening that stage on the phone and what to try, and the summary includes the user's results. That phone is not the budget reference.
- **Startup is the main risk for the loom companion.** Before the M2 review: cache each draft's computed view on the device, keyed by its content hash, so reopening it (and the companion screen) does not wait for Python, which loads in the background and is required only for editing; measure Python's startup on the emulated profile, then try loading only the packages each screen needs, then Pyodide memory snapshots, reporting what each saves; and a new budget, reopening a recently opened draft in under 1.5 s on the emulated profile, without Python. In M2 that is the viewer; from M3 the companion screen.

## 2026-12-15: Stage M2, viewer (mobile-m2-viewer)

Decisions (made while building M2; for the user's review):
- **Startup, measured on the reference profile** (4x CPU, Fast 4G, 412 x 915; medians of 5):
  - Before any change, Python was ready 5.6 to 6.6 s after the page started. The steps at 4x: fetching Pyodide 0.5 s, `loadPyodide` 2.85 s, loading the packages 0.9 s, importing numpy 0.9 s, importing jsonschema 0.7 s, the rest 0.34 s.
  - **Loading only the packages each screen needs: tried, not adopted.** Starting without jsonschema saves 0.7 to 0.8 s, but opening any draft needs it (`open_bytes` validates yarns through `thrums/core/yarn.py`), so a screen that opens drafts gains nothing, and the viewer never waits for Python anyway (cached views). The shared Python change was reverted. platformdirs is not imported by the bridge at all.
  - **Pyodide memory snapshots: adopted, in the one form that works.** A snapshot of the bare interpreter, made right after `loadPyodide`, is stored on the device (IndexedDB "thrums-python", as a Blob, keyed by the Pyodide version; 31.5 MB, 6.2 MB compressed) and restored on later starts; the packages are then loaded as usual. Python ready: 5.63 s without, 3.27 s with (2.4 s saved). Snapshots taken later fail: after `loadPackage` Pyodide refuses ("Unexpected hiwire entry"), and one taken after importing numpy does not restore ("offset is out of bounds"; the heap and the dynamic libraries are not restored). The snapshot API (`_makeSnapshot`, `_loadSnapshot`) is private to Pyodide: the version is pinned, `web/tests/pyodide/snapshot.test.ts` checks a restored interpreter gives the same bridge answers, and any failure falls back to a normal start (and drops the snapshot).
  - The manifest, the wheel, the loader and the snapshot are now fetched in parallel.
- **Where things are kept:** draft files in OPFS, with IndexedDB as the fallback (MOBILE-SPEC section 7); the library list, each draft's cached view (keyed by content hash and drafting layout) and the Python snapshot in IndexedDB. Deleting a draft removes its file and its cached views.
- **Budgets run in check-web.sh** (not with `--quick`) through `playwright.perf.config.ts`. Chrome's network throttling does not reach a Web Worker's requests, so a small test server (`web/tests/perf/serve.mjs`) throttles every request to the Fast 4G figures itself, over one shared link, with ETags and long caching for hashed file names, like a real host. The cold start from cache uses a persistent browser profile: Playwright's private profile does not keep the 9.6 MB `pyodide.asm.wasm` in its cache, which made "from cache" 17.9 s. The repaint budget (50 ms) is measured on panning until editing exists (M4).
- **Rendering matches the desktop:** `web/src/render/` ports `thrums/ui/render.py` and `layout.py`. A test compares the web layout with `thrums.ui.layout.compute_layout` (Qt-free) on every fixture in all 8 drafting layouts. Colors use a port of Qt 6's `QColor.darker` and `lighter` (16-bit HSV, float arithmetic), checked against PySide6 on a table of colors. A visual comparison page (`web/scripts/compare-desktop.mjs`) puts `thrums render` and the web canvas side by side, for the human review.
- **Snapshots:** Playwright snapshots of every screen in Light and Evening at phone (Pixel 7) and tablet (Galaxy Tab S9) sizes, of drafts made from the test fixtures (`web/tests/e2e/make_drafts.py`). They change only with `--update-snapshots`. They are compared as the desktop's are (2026-12-08, stage 5): at most 0.2% of pixels may differ. CI's runner drew 1 pixel of the library's text differently from the computer that made the images; a real change, such as the one-line button labels (949 pixels on a phone screen, 0.27%), still fails.
- **Interface rules for the web app** (MOBILE-SPEC 5.1) are checked on every screen, both themes, Normal and Larger text: 48 px targets, 16 px between buttons side by side, 4.5:1 contrast for text (faded and disabled controls included, disabled exempt as in WCAG), button labels on one line, and plain language graded with the desktop's word list (`tests/user_text.py`). Draft and file names in messages are replaced with "{}" before grading, since the weaver chose them.
- **Text size** follows both Settings, Text size and the phone's own text size: the root font size is 100% of the browser's default times the setting, not a fixed 16 px. The numbers beside the grids grow with Large and Larger as well (the desktop's size at Normal), but never past what fits in a cell.
- **Tap budgets** (`web/tests/e2e/taps.spec.ts`; choosing a file counts 2): add a draft and see it 2, open a draft 1, see the threading 1, change the drawdown style 1, see the whole draft 1, back to the library 1, Evening colors 2, delete a draft 2.
- **Phone portrait shows one part at a time** (Cloth, Threading, Tie-up, Treadling), with an overview strip to move around. A part too long for the screen starts at its thread 1 (end 1 at the right in the American layout). A part button shows as chosen only while that part is in focus: Whole draft, the overview, dragging and pinching clear it.
- **Back button:** each screen is a history entry with its depth, so the phone's back gesture goes from the viewer or settings to the library, and a double tap on Library cannot step out of the app.
- **The fonts are woff2 files** converted from the desktop's own font files with fontTools, run through `uvx` (not a project dependency); their licenses ship beside them.
- **Moved test:** the browser end-to-end test no longer calls `presets()`, because no M2 screen does; the Node Pyodide tests still cover it.
- **Persona walkthroughs on a phone:** `scripts/persona_walkthrough.py --target phone` runs the same three personas against the web app as a Pixel 7 (`web/scripts/phone_device.mjs`), with touch actions. The first run used the stepwise driver, driven by the coding agent; findings in CHANGELOG.

## 2026-12-16: Stage M2, the user's decisions on the walkthrough findings (mobile-m2-viewer)

Decided by the user before the M2 review; built on the same branch:
1. **The numbers beside the grids are frozen headers.** End, shaft, pick and treadle numbers stay in their own places while those are on the canvas, drawn as on the desktop; where the draft runs past an edge, they are pinned to that edge on a band of paper just wide enough for them (a thin rule where it covers the grid), and they move with the draft without a jump. Pinned rows and columns meet at a blank corner. Below 9 px per cell the numbers are still not drawn, as on the desktop (too small to read); at every zoom where they are drawn, they stay in sight. `placeNumbers` in `web/src/render/paint.ts`, tested in `web/tests/unit/numbers.test.ts`.
2. **"Ink" is now "Black and white"** for the drawdown, wherever a person reads it: the web app's drawdown buttons, the desktop's View > Drawdown > Black and White Drawdown (title case, as the other menu items), the Export Image dialog, the user guide's text and its regenerated drawdown-modes picture. Names in the code, the settings files and `thrums render --drawdown ink` keep "ink" (the CLI value is for scripts; it is not interface text). "ink" is on the shared word list (`tests/user_text.py`, `TERMS_TO_AVOID`) as a term to avoid in user-facing text only, so the desktop and web checks both catch it.
3. **The zoom buttons (and the + and - keys) keep the top-left corner of what is on screen in place**: the cell at the canvas's top-left corner, or the draft's own corner when it is inside the canvas. Pinch still zooms about the fingers.
4. **In portrait the draft keeps at least 60% of the screen height at every text size**, checked automatically at Normal, Large and Larger on a Pixel 7 (`web/tests/e2e/viewer.spec.ts`), with an ordinary draft and with one that shows the notation label. "The draft" is the main view only; the overview strip does not count. To make room:
   - **More** (top right) holds the less-used things: the draft's size, Zoom out and Zoom in. It stays open until closed, so zooming can be repeated. On wider screens the draft's size also stays under the title.
   - **Whole draft** sits beside the overview strip in portrait (in the bottom bar on wider screens).
   - **The bottom bar holds the drawdown choice only** (Black and white, Color, Thread), on one row at Normal and Large and two at Larger.
   - The notation label goes under the title in portrait.
   - The tap budgets are unchanged: changing the drawdown style and seeing the whole draft still take one tap each. That is why the drawdown buttons stayed out of More.
   - Measured on the Pixel 7 profile (839 px high): the draft has 71% at Normal and Large and 63% at Larger.
5. **First visit:** while Python's files download on a device where Python has never been ready (remembered in localStorage, "thrums.python-downloaded", not inferred from the snapshot: under heavy load a later start can fail to read the snapshot and set Python up again from the cached files, and that is not a first visit), the library, and a draft waiting for Python, show "Getting Thrums ready to work offline. This happens once and takes about half a minute." with a progress bar. The worker counts the bytes of its own fetches as they arrive, against the total that `prepare-python.mjs` writes into the manifest (`downloadBytes`), so nothing is fetched twice. Before any script runs, the page shows "Thrums is starting." on the theme's paper and ink, injected into index.html from theme.json at build time. Note: working offline needs the service worker, which comes in M4; until then the message's "offline" is ahead of the app.
6. **`scripts/phone-preview.sh`** checks adb and the phone (with plain messages for no adb, no phone, a phone that has not allowed the computer, one not answering, or more than one), builds the web app, copies two sample drafts to the phone's Download folder (`Point twill.thrums` from `web/tests/e2e/make_drafts.py`, and `tests/fixtures/wif/handwritten_liftplan.wif`), runs `adb reverse`, prints the address and serves the app until Ctrl+C, removing the reverse at the end. `--check` stops after the phone check. Tested with a made-up adb, npm and npx (`tests/test_phone_preview.py`).

## 2026-12-17: Stage M2, the user's phone test (mobile-m2-viewer)

From the user's test on their Pixel 6a with `scripts/phone-preview.sh`, decided by the user and built on the same branch:
1. **A draft with colors noted opens in the Color drawdown.** "Colors noted" means a warp or weft thread in any color other than the two every new draft starts with (thrums/core/model.py `default_palette`, Dark #2F2A26 for the warp and Light #F4EDE1 for the weft; `tests/test_web_defaults.py` keeps the web app's copy the same). A draft in those two colors (a new draft, or a WIF file without colors) opens in the drawdown last chosen. Choosing a drawdown is still remembered for those. The overview strip stays in color in every mode.
2. **The Thread drawdown is fast to pinch, pan and zoom.** It used to draw one small image per cell on every frame and made a new set of cell images at every zoom step, kept for good (thousands while pinching; the likely cause of the slow pinch, the slow switch back to Color and the dark screen the user saw). Now the cloth is made in blocks at one of ten fixed sizes (about 1.4 times apart, the next size up from the zoom, scaled down to it), kept within about 48 MB (the least recently used go first, never those on screen), and each frame draws a handful of blocks. While zooming, a block not yet made at the new size shows the nearest size already made (or the plain color cloth) for a frame or two, and is made over the next frames, about 6 ms of work each. The first time the Thread drawdown shows, it is all made at once. On the reference profile, a zoom sweep in the Thread drawdown now repaints in at most 25 ms (the repaint budget is 50 ms); a new perf test, "repaint while zooming, in each drawdown style", keeps it there.
3. **The part buttons (Cloth, Threading, Tie-up, Treadling) fit across the phone and have no scroll bar over them.** The user asked for the space between them to shrink if needed. MOBILE-SPEC section 5.1 asks for at least 16 px between buttons side by side, and the interface rules check it, so the 16 px stays; the buttons' own padding and the row's margins shrank instead, which is enough for all four on a 412 px wide phone at Normal text. At Large and Larger they scroll sideways, still without a scroll bar. The row sits 4 px under the top bar (was 8 px).
4. **The title is centered between Library and More**, which sit the same distance (16 px) from the screen's edges. A long title takes the room there is and ends in "...".
5. **A part button centers its part on the screen**, across and down separately, wherever it fits with room for its numbers: the tie-up in the middle, the treadling's column in the middle across. Where a part is longer than the screen, it starts from its thread 1, as before.
6. **More has Settings**, the same screen as the library's; the back button (the app's or the phone's) comes back to the draft.
7. **A phone on its side** (landscape and at most 500 px high) has one bar, at the bottom: Library, the title (with the notation label under it), Whole draft, the drawdown choices and More, which opens upward and also holds the draft's size. The choices scroll sideways when they do not all fit, the title keeps room for a few letters. The draft keeps at least 60% of the screen height at Normal, Large and Larger, checked automatically. Tablets and laptops keep the bar at the top.

After the user's second look at the phone (screenshots in Evening and on its side at Larger text):
8. **The Black and white cloth shows raised warp dark in Evening too.** It used to take the theme's ink, which in Evening is cream, so raised warp was light and the cloth looked turned over beside Color (a draft in the starting colors shows dark warp there). In Evening the cloth is now drawn in the Light theme's ink, paper and rules, from theme.json; the threading, tie-up and treadling keep Evening's cream marks. This is the web app only: the desktop's Evening drawdown (SPEC section 10, ui/render.py) is unchanged, so the M2 comparison with desktop renders differs there on purpose. A test in `web/tests/e2e/viewer.spec.ts` checks that light and dark cells match between Black and white and Color in Evening; it fails with the old colors.
9. **On its side, the drawdown choices become one button only when the three do not fit** (at Larger text on a phone, for example). The button shows the current choice ("Color") and opens a menu upward with Black and white, Color and Thread, so a change of drawdown takes 2 taps there; where the three fit, they stay as they are, 1 tap. Whether they fit is measured, not set by text size, so a wider phone keeps the three buttons. Nothing in the bar is cut off at the edges any more (the sideways scrolling of item 7 is left only as a last resort).

Before the merge (the user approved M2 after two checks):
10. **Python's start path is logged and checked.** The cold-start budget prints which path ran ("from the saved snapshot", or "without the snapshot: setup") and how much of the time was spent in the worker, and fails when Python started without the snapshot, even within the budget. Every measured start so far came from the snapshot: the 5 local gates, and 9 runs at 75c2043, 2c03e72 and c36802d. The rise from 2,444 ms to 4,384 ms was not a code change. The same three commits measured 2,169 to 3,001 ms in a row, with single runs at 6,891 and 7,722 ms, and nearly all of the time is in the worker, which is CPU-bound; Chrome's slowdown multiplies this computer's speed, so other programs (a browser, in the later runs) slow it too. CI measured 2,059 to 3,099 ms. The two repaint budgets that failed on CI for c36802d (67 and 69 ms; 14 and 21 ms on the run before) are the same kind of outlier: a local run of c36802d had a 64 ms repaint and a 7,722 ms Python start at the same time, and the other runs of the same commit measured 15 to 26 ms. The change in c36802d affects only a phone on its side and the Evening theme, which the budgets do not use.

## 2026-12-18: Ravelry yarn data

- **Ravelry's permission:** Ravelry (Cass) confirmed by email to the user that Thrums may use Ravelry yarn metadata however it likes, as long as Ravelry's yarn photos are never shown to people who have not authenticated with Ravelry.
- **Thrums's rule:** Thrums does not display Ravelry photos at all, signed in or not. Only yarn metadata is used (SPEC section 7.6).
- **Before the lookup is built:** a short proposal for how Thrums gets API access without exposing credentials in open-source code (each person signing in with their own Ravelry account, a small proxy, or other options), with pros and cons, goes to the user for a decision. Nothing for the lookup is built until then.

## 2026-12-18: The desktop's Black and white cloth in Evening (desktop-ink-evening)

Decided by the user with the M2 approval: the desktop's Black and white drawdown matches the web app's (2026-12-17, item 8), dark where the warp is raised, in every theme. `thrums/ui/render.py` draws the cloth in the Light theme's ink, paper and rules when the theme's ink is light (`_Painter.ink_cloth`), in the raster and the vector (SVG, PDF) paths alike; the grids keep the theme's own colors. This replaces "the desktop's Evening drawdown is unchanged" in that item; the desktop-and-web comparison no longer differs there.

## 2026-12-18: Stage M3, loom companion (mobile-m3-companion)

1. **Where it starts:** "Weave at the loom" in the viewer's More menu, and a Weave button beside Delete on each library entry (one tap from the library). "Draft" at the top left goes back to the viewer.
2. **Reopening:** a draft left in the companion (closed at the loom, or the page reloaded) opens there again from the library, at the same place. Leaving through "Draft" means the next open goes to the viewer. The place itself is kept either way and Weave returns to it.
3. **The place** is kept per draft in `localStorage` under the content hash and file name (MOBILE-SPEC section 6), for the 200 most recently used drafts, and removed when the draft is deleted. Weaving and threading each keep their own place. "Start over" asks first and has Cancel.
4. **Steps** wrap around: Next on the last pick goes to pick 1, and Previous on pick 1 to the last pick, since a weaver repeating the draft goes round again.
5. **Threading in groups:** "Ends per step" (One end, 4 ends, 8 ends) is in More while threading. Groups count from end 1 (1 to 4, 5 to 8, ...), and switching to groups moves to the start of the group the current end is in. The last group may be shorter.
6. **Keys:** Next is Right arrow, Down arrow, Page Down, Space and Enter; Previous is Left arrow, Up arrow, Page Up and Backspace (the keys page-turner pedals send). Settings, "At the loom", adds a key by pressing it (taking it away from the other direction if it was there) and resets them. Space and Enter on a focused button press that button instead, so the keyboard stays usable.
7. **End of a repeat:** the signal comes when Next steps from the last pick of a repeat onto the first pick of the next. Sound (a short 880 Hz tone) and vibration (200 ms, Android only) are each off by default and turned on in Settings. Drafts with no shorter repeat than the whole draft have no "in the repeat" line and no signal.
8. **The readout** names the treadle(s) in large type with the shafts they move below ("Lift shafts 1 and 2", or "Lower" for a sinking shed); a liftplan names only the shafts. The highlight is an accent outline with a thin paper line inside, across the drawdown, treadling or liftplan and weft colors (or the warp colors, threading and drawdown), so the cells under it stay readable.
9. **The 60% rule for the draft (MOBILE-SPEC 5.1) does not apply to the companion:** the readout and the big step buttons are the point of the screen at the loom. The draft gets the rest, and on a phone on its side the readout and buttons move to the right so the draft keeps the full height. There is no overview strip: the draft follows the place on its own.
10. **Wake lock:** asked for when the companion opens, asked for again when the page comes back into view (browsers drop it when hidden), and released when leaving. More says whether the screen stays on. Headless Chromium refuses wake locks, so the e2e test stands in for the browser's `navigator.wakeLock` and checks what the app asks for.
11. **Budgets:** step one pick or end, the paint's own work, < 16 ms (MOBILE-SPEC section 10; key to screen, which waits for the next frame, is reported); reopening a draft at the loom without Python uses the existing 1.5 s budget.
12. **Focus:** when the companion opens, Next has the keyboard focus, so Space and Enter step forward even before anything is tapped, and no button of the screen before keeps the focus. The place is saved in the same task as the step (a layout effect), so a tab closed straight after a step keeps it. Settings starts listening for a new key before it says "Press the key or pedal now.".
13. **Persona walkthroughs** (phone, stepwise driver, task: add the point twill, follow along while weaving, go to pick 5 and say the treadle). All three succeeded. Fixed on the branch:
    - low vision: "Previous pick" was cut off at Larger text. The step buttons now say Previous and Next at every size; their accessible names say what they step ("Next pick", "Previous end", "Next ends"). The interface rules now check that every button label fits inside its button;
    - low vision: the pick or end number is larger, as it is what's checked from the bench;
    - low vision: "The screen may turn off" now says to turn up the phone's screen timeout;
    - low vision: Settings' back button says "Draft" when opened from a draft (it always went back there, but said "Library");
    - unsteady hands: Weave and Delete on a library entry are 16 px apart, as buttons side by side.
    Open for the user's review: "Weave at the loom" is found only by trying More (two personas hesitated there; the library's Weave button is one tap, but adding a draft opens the viewer), and a shaky tap that comes out double steps two picks (noticed and fixed with Previous; ignoring a second tap within about 0.4 s is possible).
14. **The user's decisions on the walkthrough findings (2026-12-18):**
    - **Weave in the viewer:** a "Weave" button (named "Weave at the loom") sits in the top bar where there is room (tablets, laptops). On a phone standing up the top bar has no room beside the title (the title would get about 98 px), so, as the user chose, it floats over the draft's bottom right corner above the overview row, on the paper color at 85% so the draft shows through. On a phone on its side it stays in More, as the bar there is full.
    - **Accidental double steps:** a tap or click on Previous or Next in the same direction within 0.4 s of the last counted one is ignored. Keys and pedals (including Space and Enter on the buttons, whose clicks have a `detail` of 0) step every time. Previous straight after Next counts, so a slip can be put right at once.
    - Snapshot note: the plain `--update-snapshots` rewrites only failing images, and a button this size on the tablet images is under the 0.2% pixel tolerance, so the viewer images were regenerated with `--update-snapshots=all` to show the button.
15. **The user's notes after the review (2026-12-18):**
    - **Bouncing pedals:** keys and pedals (Space and Enter on the buttons included) now have their own window, as the user asked: a second press in the same direction within 0.25 s of the last one that counted is ignored, because cheap pedals bounce. Taps keep 0.4 s. Previous straight after Next still counts. Tests press step keys at a weaver's pace (`pacedPress`: 300 ms after the last press was handled), and the companion tests have 60 s each instead of 30 for it.
    - **The see-through Weave button, measured over the draft:** the interface rule measures text against CSS backgrounds, which for this button is plain paper, so a new test measures the pixels really behind its label: a screenshot with the label hidden, read in the page, at Light and Evening, Normal, Large and Larger text, in Black and white, Color and Thread, zoomed in so the cloth is behind it. Worst found 9.26:1 in Light and 7.68:1 in Evening (rule 4.5:1), over pure dark and pure light cloth, which is the worst a draft can put behind it; so the button stays see-through. Made 30% opaque instead of 85%, the test fails (2.46:1), as it should. The label-fit check runs there too, at all three text sizes.
    - **Speed budgets on shared machines:** for the repaint budgets (after a move, while zooming) and the loom step budget, a step over budget is undone and tried again, up to 5 tries, and the best counts, as in the desktop's speed tests (`tests/budgets.best_time`). The budgets themselves are unchanged (50 ms, 16 ms). A step under budget at once is not tried again, which gives the same pass or fail as timing every step 5 times, in less time. The loom step was added to the user's request because the bounce window makes the test pause 300 ms before each step, as a weaver does, and a step after a pause measured 11 to 48 ms on this loaded machine, against 4 to 6 ms back to back. Since every try comes after a pause, a step that is always slow after a pause still fails.

## 2026-12-18: Ravelry groundwork, desktop (ravelry-groundwork)

While Ravelry decides how Thrums may get API access, the parts that need no access are built. Nothing contacts Ravelry and there are no credentials anywhere.

1. **New yarn fields (the user's choice): yarn schema 2 and `.thrums` format 5.** Each yarn may have `link` (a web address), `put_up` (grams and length per ball, skein or cone, in m or yd as given) and `weight_class` (a named weight such as "Fingering"). All three are optional and written only when set, so a yarn without them is saved exactly as before. `migrate_4_to_5` only raises the version. Yarn files of schema 1 still load. New permanent fixtures `draft-v5.thrums` and `yarn-v2.json`, written by this branch (tests/fixtures/formats/README.md). Thrums 0.9.0 refuses version 5 files with its existing "made by a newer Thrums" message.
2. **Grist from the put-up:** a yarn with no count gets its grist from its put-up, exactly (length over weight). A count, when there is one, comes first.
3. **The yarn editor** has "Ball or skein" (grams, length, yards or meters), "Weight name", and "Ravelry link" with a **Look up on Ravelry** button. The button opens Ravelry's own yarn search (`https://www.ravelry.com/yarns/search#query=<brand and name>`) in the system browser; the weaver copies the yarn's page address into the link field. A link must start with `http://` or `https://`.
4. **`YarnSource`** (`thrums/app/yarn_sources.py`, SPEC 7.6): `search(text) -> list[YarnFacts]`, raising `YarnSourceError` with a message for the weaver. `YarnFacts` holds only the approved facts: name, company, grams, length, WPI, weight class, fiber text and link (and the source's own key). `yarn_from_facts` makes a My Yarns yarn with id `<source>/<company and name>`, `source` set to the source's name ("Ravelry"), and the fiber read from the source's text (one known fiber, or a blend, or other; the text is kept in fiber detail). `SOURCES` is empty: no real source exists until Ravelry confirms access. Tests use `tests/fake_yarn_source.py`, whose yarns are plainly made up.
5. **Finding a yarn:** the Yarn Library shows a "Find on <source>..." button for each source in `SOURCES` (so none for now). It opens a search-and-pick dialog: results and details are text only, never photos; "Add to My Yarns" saves the chosen yarn and selects it in the library. The search runs in the window's thread; a real source that waits on the network should move it to a worker when it is added.

## 2026-12-18: File formats: additive changes must not lock out older versions

The user's rule, binding for every Thrums file format from now on:

1. **Additive changes (new optional fields) must not lock out older versions.** They raise the **minor** version. A reader opens a file with a newer minor version of its major version, leaves out the fields it does not know, and says so in a short note. Only **breaking** changes (anything an older reader cannot follow: a field that changes meaning, a new required field, a new value for an existing field such as a new loom type, a changed layout) raise the **major** version, and a reader refuses a newer major version in plain words.
2. **In `.thrums` drafts** (`thrums/io/native.py`): `version` is the major version. A new optional top-level `minor_version` (an integer, 0 or more; absent means 0) counts additive changes. `CURRENT_MINOR_VERSION` is 0 and is written only when above 0, so format 5 stays exactly as it is for 0.9.1 (the user's instruction), and its fixture is unchanged.
3. **Reading a newer minor version:** the reader already ignored unknown fields everywhere except inside yarns, which the yarn schema checks strictly. For a newer minor version, yarn fields the schema does not know are left out first (`thrums/core/schema.py` `known_only`, driven by the schema itself), then the usual checks run on the rest. Files of the current minor version are checked as strictly as before. The note, in the window ("Opened Draft"), on the command line (`note: ...`) and in the bridge's `notes`: "This draft was saved by a newer version of Thrums. It opened, but some details this version does not know about were left out. If you save over the file, they are lost. Update Thrums to keep them." Saving over such a file is allowed (the note warned); it writes this version's format. The web app does not show open notes yet (it shows none, WIF notes included), and as a viewer it never saves over a file.
4. **A newer major version:** "this draft was written by a newer version of Thrums, and this version cannot open it. Update Thrums to open it." (after the file name). The old wording ("unsupported file version 6: ... reads file versions 1 to 5 ...") was rewritten; two tests' expected text changed with it.
5. **Thrums 0.9.0** cannot follow this rule, because it was released before it. Shown under "Could Not Open", its message for a format 5 draft is: "PATH: unsupported file version 5: it was written by a newer version of Thrums, and this version reads file versions 1 to 4. Update Thrums to open it." It ends plainly, but released code cannot be changed, so the 0.9.1 release notes say: "Files saved in 0.9.1 can't be opened in 0.9.0, so please update".
6. **Other files** (yarn files, loom presets, settings) follow the same rule from their next change. Their readers check versions as before until then.

## 2026-12-18: Help > Send Feedback (send-feedback)

1. **Where feedback goes (the user's choice):** first a new GitHub issue; then, the same day, the user chose an email to their address, jlubell@posteo.net, because most testers have no GitHub account (the address is public in the code; by the user's decision the user guide does not print it and points to Help > Send Feedback instead, which a test checks). `FEEDBACK_TO` in `thrums/app/feedback.py` is the one line to change for another address or a web form (both handled).
2. **What it fills in:** the title "Feedback on Thrums <version>" and a body with three questions ("What were you trying to do? What happened? What did you expect?"), room to answer, then the Thrums version and the Linux distribution as `/etc/os-release` names it (`PRETTY_NAME`; Python's platform string if there is no such file).
3. **Thrums sends nothing:** the email program opens with the text filled in (subject "Feedback on Thrums <version>"), for the weaver to read, change and send. If it cannot be opened, a message gives the address.
4. **User guide:** "When something goes wrong > Getting help" describes it.

## 2026-12-18: Release 0.9.1

1. **Released together (the user's decision):** main, with the updated user guide, and the tag `desktop-v0.9.1` are pushed one right after the other, so the guide and the app match.
2. **Release notes** are kept in `docs/releases/VERSION.md`, in plain language, approved by the user before the tag. The release workflow puts that file on the GitHub release; without one it falls back to a line pointing to CHANGELOG.md.

## 2026-12-18: Send Feedback arrived half decoded (fix-feedback-email)

1. **Found by the user in 0.9.1** (Linux Mint 21, Thunderbird): the email had `%3F` and `%0A` where question marks and line breaks belong. The link was right. On a desktop with a portal, Qt 6.12's `QDesktopServices.openUrl` reads the message out of the link itself and decodes only its spaces before handing it to the portal (confirmed with a stand-in portal on a private bus, which received exactly the user's text).
2. **Email links go to `xdg-open`** (`thrums/ui/mail.py`), which passes the whole link on for the email program to decode. Web pages, files and folders still open through Qt.
3. **No email program:** if `xdg-open` is missing or reports failure within 2 seconds, Thrums shows the address, as the guide says.
4. **The test** checks what the email program receives, with a stand-in `xdg-open`, not only the link Thrums makes, which is why 0.9.1's tests missed this.
5. **Tried by the user** with the real Thunderbird: the email reads correctly. The user then approved merging and releasing it as 0.9.2.
6. **"0 (liftplan)" stays** as the treadle count of a liftplan loom (the user's decision, after asking whether 0 treadles is viable: it is, since a liftplan has no treadles).
