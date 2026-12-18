# Changelog

One entry per completed stage (see `SPEC.md` section 12).

## Desktop release 0.9.2 (beta)

- The version is 0.9.2, with the fix below. Release notes for users: `docs/releases/0.9.2.md`.

## Desktop: feedback emails readable (fix-feedback-email)

- Help > Send Feedback: the email's question marks and line breaks arrive as such, not as `%3F` and `%0A` (found in 0.9.1). Email links now go to `xdg-open` instead of through Qt, which decoded them only in part. New `tests/ui/test_mail.py` checks what the email program receives.

## Desktop release 0.9.1 (beta)

- The version is 0.9.1. Release notes for users: `docs/releases/0.9.1.md`; the release workflow now puts such a file on the GitHub release.
- The user guide's "Getting help" section points to Help > Send Feedback and does not print the email address; a test checks that no guide page does.

## Desktop: Help > Send Feedback (send-feedback)

- **Help > Send Feedback...** opens a new email to the maintainer in your email program, filled in with three questions (what you were trying to do, what happened, what you expected) and with your Thrums version and Linux distribution. Thrums sends nothing itself. If no email program opens, a message gives the address. The user guide's "Getting help" section describes it.

## Desktop: Ravelry groundwork (ravelry-groundwork)

- **Yarn editor:** "Ball or skein" (grams and length), "Weight name", and "Ravelry link" with **Look up on Ravelry**, which opens Ravelry's yarn search in your web browser. Without a count, the grist is worked out from the ball or skein.
- **Finding yarns online** behind a `YarnSource` interface (SPEC 7.6): a search-and-pick dialog that keeps only the name, company, ball size, WPI, weight, fiber and link, marked as from the source, and shows no photos. No source is offered yet: Ravelry plugs in once it confirms how Thrums gets access. Nothing contacts Ravelry, and there are no credentials.
- **File formats:** `.thrums` version 5 and yarn files version 2 (the three new optional fields), with migration and fixtures for both. Older files open as before; Thrums 0.9.0 cannot open version 5 files.
- **Minor format versions** (the user's rule, DECISIONS 2026-12-18): a draft with a newer `minor_version` opens without what this version does not know, with a short note in the window, on the command line and in the bridge; only a newer major version is refused, now in plainer words. Format 5 files are unchanged (no `minor_version` while it is 0).
- **Tests:** format 5 and yarn 2 round trips, migration and fixtures; the source interface with a fake source; the editor, lookup dialog and library browser in the window. New `tests/io/test_native_minor_version.py` and a window test for the note; two tests' expected text changed with the plainer message for a newer major version.

## Stage M3: loom companion (merged 2026-12-18; test at a real loom still to come)

- **Companion screen** (`web/src/views/Companion.tsx`, `web/src/companion/`): Weaving and Threading, the current pick or end highlighted across the draft, a large readout (pick number, treadle or shafts to lift or lower, weft or warp color as a swatch, "Pick 7 of 24 in the repeat, repeat 3"), and big Previous and Next buttons at the bottom. Steps wrap around. Threading steps one end, 4 ends or 8 ends at a time.
- **Keys and pedals:** arrows, Page Up and Page Down, Space, Enter and Backspace step; Settings, "At the loom", adds keys by pressing them and resets them.
- **Repeat awareness:** an optional sound and (on Android) vibration at the end of each repeat.
- **Screen kept awake** while the companion is open (Screen Wake Lock), released when leaving.
- **Place remembered** per draft (content hash and file name), kept through reloads and closing the tab; a draft left at the loom reopens there. Start over asks first.
- **Opening it:** Weave on each library entry and in the viewer (one tap each): in the top bar where it fits, floating over the draft's corner on a phone standing up, and in More on a phone on its side.
- **Double steps:** a second tap on Previous or Next within 0.4 s is ignored, so a shaky double tap steps once; a second key or pedal press in the same direction within 0.25 s is ignored, for pedals that bounce.
- **Budgets:** one step 3 ms of work (budget 16 ms; 18 ms from key to screen); reopening a draft at the loom without Python 0.16 s (1.5 s).
- **Speed budgets on shared machines:** the repaint and loom step budgets try a step that is over budget again, up to 5 tries, and take the best, as the desktop's speed tests do; the budgets are unchanged.
- **The see-through Weave button** is measured over the real draft behind its label, in both themes, at all three text sizes and in all three drawdowns: at least 7.68:1 (rule 4.5:1).
- **Tests:** 14 unit tests of the companion's logic (both conventions, liftplan, sinking shed, groups, wraparound); 13 e2e tests (stepping and wraparound, liftplan and treadle drafts, both conventions giving the same picks, threading groups, keys and pedals, the place after a reload, a closed tab and from the library, Start over and Cancel, wake lock, the repeat signal, a phone on its side, the back button, turning the phone, double taps, Settings from the loom); the interface rules now also check that every button label fits inside its button; the companion screens in the interface rules and tap budgets; 12 new snapshot images. The library, delete question and Settings images changed (the Weave buttons and the "At the loom" section); no viewer or desktop image changed.
- **Persona walkthroughs** on a phone (stepwise driver, run by the coding agent; findings in DECISIONS 2026-12-18, M3 item 13): all three reached pick 5 and named treadle 1, in 8, 12 and 9 steps. Fixed: "Previous pick" cut off at Larger text (the buttons now say Previous and Next), a larger pick number, how to keep the screen on, Settings' back button naming the draft, more room between Weave and Delete. Then, as the user decided: Weave in the viewer itself, and double taps step once.

## Desktop: Black and white cloth dark on light in Evening (desktop-ink-evening)

- The desktop's Black and white drawdown (`thrums/ui/render.py`, on screen, in `thrums render` and in image, SVG and PDF export) draws the cloth in the Light theme's ink, paper and rules in every theme, so raised warp is dark in Evening too, as in the web app since M2 (DECISIONS 2026-12-18). The threading, tie-up and treadling keep Evening's cream marks.
- `test_faint_rules_run_behind_ink_drawdown_cells` now expects Light's colors in both themes and also checks each cell's middle (raised: Light's ink; not raised: Light's paper); it fails on the old renderer. Desktop snapshot images changed: `twill-dark-1x`, `twill-dark-2x`, `fixture-liftplan-dark-1x`.
- `web/scripts/compare-desktop.mjs` chooses each drawdown with its button (a draft with colors opens in Color, so the saved setting alone no longer did) and titles them "Black and white", "Color" and "Thread". The comparison page was made again: the Evening Black and white pairs now match.

## Stage M2: viewer (approved 2026-12-18)

- **Library** (`web/src/views/LibraryScreen.tsx`, `web/src/library.ts`): add .thrums and .wif files from the phone, kept on the device (OPFS, IndexedDB fallback), with a thumbnail, the loom line and when each was last opened; the same file twice is caught; delete asks first. Adding a draft opens it.
- **Viewer** (`web/src/views/Viewer.tsx`, `web/src/render/`): a canvas port of the desktop's renderer, Black and white, Color and Thread drawdowns, all drafting layouts, Light and Evening, pinch and drag, Whole draft, and More (the draft's size, Zoom out, Zoom in). Phone portrait shows one part at a time with an overview strip; landscape and tablets show the whole draft. The tie-up notation label shows when the layout's filled cells differ from the loom's shed.
- **Settings**: colors (same as this device, Light, Evening), drafting layout (American, European, Custom), Text size (Normal, Large, Larger, on top of the phone's own text size).
- **Opening without Python:** each draft's computed view is cached by content hash, so reopening it never waits for Python. Python starts in the background, from a memory snapshot after the first visit (2.4 s faster; see DECISIONS).
- **Budgets** on the reference profile, now part of `scripts/check-web.sh`: open a 32-shaft, 1000 x 1000 draft 0.91 s (budget 1.5 s); cold start from cache to library 0.23 s (2 s); Python ready 2.5 s (5 s); reopen without Python, tap to paint 0.30 s (1.5 s); repaint 18 ms (50 ms). First visit, network bound: 21.8 s (report only).
- **Tests:** layout parity with the desktop on every fixture in all 8 layouts; Qt color math; pan and zoom; library, interface rules, novice scenarios (double taps, taps near Delete, the back button, closing the tab, cancelling every question, turning the phone), tap budgets, the viewer's part buttons; 42 new snapshot images (Light and Evening, phone and tablet). No desktop snapshot images changed.
- **Tools:** `web/scripts/compare-desktop.mjs` (desktop and web renders side by side, for the review); `scripts/persona_walkthrough.py --target phone` with `web/scripts/phone_device.mjs`.
- **Persona walkthroughs at phone size** (task: add a draft a friend sent, look at the threading, see the cloth in color). All three finished: new to drafting software in 5 steps, weaker eyesight in 11 (Text size Larger first), less precise hands in 7. Fixed from the findings: the numbers beside the grids now grow with Text size (they stayed tiny at Larger), and a part button no longer stays chosen after Whole draft, the overview or a drag. Four more were decided by the user and are done (below).
- **The user's decisions on the walkthrough findings** (DECISIONS 2026-12-16):
  - The end, shaft, pick and treadle numbers are frozen headers: pinned to the screen's edges, on a narrow paper band, whenever the draft runs past an edge.
  - "Ink" is "Black and white" everywhere a person reads it: the web app, the desktop's View > Drawdown menu and Export Image dialog, and the user guide (its drawdown-modes picture regenerated). "ink" joined the shared word list as a term to avoid in user-facing text.
  - Zoom in and Zoom out keep the top-left corner of what is on screen in place; pinch still zooms about the fingers.
  - In portrait the draft keeps at least 60% of the screen height at Normal, Large and Larger (checked automatically): More holds the draft's size and the zoom buttons, Whole draft sits beside the overview strip, and the bottom bar holds the drawdown choice. Tap budgets unchanged.
  - First visit: "Getting Thrums ready to work offline. This happens once and takes about half a minute." with a progress bar while Python's files download; "Thrums is starting." before any script runs, so the screen is never blank.
  - `scripts/phone-preview.sh`: checks adb and the phone, builds, copies two sample drafts to the phone's Download folder, connects the phone with `adb reverse`, and serves the app at http://localhost:4173 on the phone.
  - Tests: `web/tests/unit/numbers.test.ts`, corner zoom, the client's download progress, the 60% rule, the first visit and the never-blank page, the More menu in the interface rules, `tests/test_phone_preview.py`, and "ink" in the desktop's word-list check. 26 of the 42 web snapshot images changed (every viewer screen: the new layout, the label and the pinned numbers); no desktop snapshot images changed.
- **From the user's phone test** (Pixel 6a; DECISIONS 2026-12-17):
  - A draft with colors noted opens in the Color drawdown; one in the two starting colors opens in the drawdown last chosen.
  - The Thread drawdown is made in blocks at a few fixed sizes and kept within a memory budget, so pinching, panning and switching modes stay quick: on the reference profile, zooming in Thread repaints in at most 25 ms (budget 50 ms), with a new perf test for it.
  - The part buttons fit across the phone at Normal text, with no scroll bar over them; a part button centers its part where it fits.
  - The title is centered between Library and More; More has Settings.
  - A phone on its side has one bar, at the bottom, and the draft keeps at least 60% of the screen height there, checked at Normal, Large and Larger. Where the three drawdown choices don't fit in it, they become one button with a menu.
  - In Evening, the Black and white cloth shows raised warp dark on light, like Color in the starting colors (web app only).
  - Tests: `web/tests/unit/drawdown.test.ts`, centering in `viewport.test.ts`, `tests/test_web_defaults.py`, and in `web/tests/e2e/viewer.spec.ts` the landscape room rule, the centered title, the part buttons' fit, the opening drawdown, Settings from More, the drawdown button on its side and the Evening cloth; the interface rules also check the phone on its side. All 26 viewer snapshot images changed again (centered title, part buttons, Color first for Point twill, thread drawn from blocks); the 16 others did not, and no desktop snapshot images changed. Then 5 Evening viewer images changed for the dark-on-light Black and white cloth.

## Stage M1: core in the browser

- `thrums/bridge.py`: the web app's way into Thrums, JSON in and out, grids as byte buffers, drafts held by id, every change through the desktop's commands (undo, validation and refusals as on the desktop), plain error messages and never a traceback.
- `thrums/convention.py` lays drafts out for both the text view and the web app (`Convention.layout()`); `thrums/io` reads .thrums and WIF files from memory (`loads`, `loads_wif`).
- `web/`: Python (Pyodide 314.0.8) runs Thrums in a Web Worker, from the app's own files: Pyodide, its packages and the thrums wheel built from the checkout (`web/scripts/prepare-python.mjs`). A typed client (`web/src/bridge/`) calls it. The placeholder page starts it and can open a draft.
- The bridge contract (`tests/bridge_contract.py`) runs on the desktop and in Pyodide on all 12 draft fixtures, and the results are equal: drawdowns in three layouts, edits, undo, saved files, errors. Files saved on either side open on the other as the same drafts.
- Tests: new `tests/test_bridge.py`, `web/tests/pyodide/bridge.test.ts`, `web/tests/unit/client.test.ts`, `web/tests/e2e/bridge.spec.ts`; `tests/test_no_qt.py` now includes thrums.bridge. No snapshot images changed.

## Stage M0: groundwork for the phone and tablet app

- PySide6 is the optional `gui` extra: `thrums` without extras installs no Qt. The window, `thrums render` and PDF loom cards say what to install when it is missing.
- install.sh installs `thrums[gui]` from the newest release (0.9.0, which has no such extra, still installs and opens), uses the computer's own Python when it is 3.12 or newer, and otherwise downloads one Thrums supports (it used to download the newest, 3.15, outside Thrums's range).
- The live installer test waits up to 90 seconds for GitHub's cached release list to show the newest tag.
- `web/`: the web app's skeleton (Vite, TypeScript, Preact, ESLint, Prettier, Vitest, Playwright), with its colors from `web/src/theme.json`, generated by `scripts/export_theme.py`. `scripts/check-web.sh` runs its checks, and `scripts/check.sh` runs that.
- Pyodide 314.0.8 pinned; jsonschema and rpds-py load in it, and Thrums's schema checks give the same results there as on the desktop.
- Per-user folders come from platformdirs; on Linux they are unchanged.
- A Tests workflow runs the Python tests on Linux, Windows and macOS, and the web checks. Windows and macOS are "not yet supported" jobs that report without failing the workflow; their known failures are in `docs/PORTABILITY.md`.
- Tests: new `tests/test_no_qt.py`, `tests/test_gui_extra.py`, `tests/test_paths.py`, `tests/test_export_theme.py`, and the web tests; `tests/test_install_script.py` gained the window check, the update from 0.9.0, the 0.9.0 extra warning, the two Python cases, the Python range and the release-list wait. No snapshot images changed.

## Phase 2 setup: desktop releases

- MOBILE-SPEC.md (the phone and tablet app) committed; its rules are in CLAUDE.md, and its plan for one main with releases for users is in DECISIONS.md (2026-12-15).
- Pushing a `desktop-v*` tag builds the wheel, checks it holds `thrums/` only, and attaches it to a GitHub Release (`.github/workflows/desktop-release.yml`, `scripts/check_wheel.py`).
- `install.sh` installs the newest desktop release's wheel instead of the code on GitHub's main, so users no longer need git. `THRUMS_SOURCE` still overrides it.
- The version is 0.9.0 (beta), kept only in `thrums/__init__.py`. Releases below 1.0 are titled "(beta)" and marked as pre-releases; install.sh installs them all the same.
- The user guide's install help no longer mentions git.
- New CLAUDE.md rule: install.sh on main must work with the latest published desktop release.
- Tests: new `tests/test_wheel.py`; `tests/test_install_script.py` installs through a made-up release list (a newest beta, then a newest full release) and checks git is never called, and a network test runs install.sh against the real published release. No snapshot images changed.

## After stage 18: user guide, website and three usability items

- A label by the tie-up, such as "Filled = shaft rises", when the drafting layout's filled cells mean the other motion from the loom's shed (DECISIONS 2026-12-15).
- The draft size in the sidebar is a link-style button that opens Resize Draft.
- Loom cards, image headers and text views no longer repeat a loom's shafts and treadles when its name already has them.
- Exported images (and `thrums render`) get a line below the drawing, such as "Filled tie-up squares: shafts that rise", when the layout and the shed disagree.
- A weekly workflow checks the guide's links to other websites and opens an issue when one is broken; it never blocks a deploy.
- Help > User Guide opens the guide's website.
- Persona review follow-ups: 16 px between any two buttons side by side (Loom, Yarns, Palette, Color Sequence); sidebar room rule recorded.
- The user guide (`docs/user/`) and `install.sh` are in the repository, up to date with the app, with fresh screenshots. The README starts with the guide and the install line.
- The guide is published as a website with Zensical 0.1.6 (`scripts/build_site.py`, `zensical.toml`), in the app's colors and fonts, with search, by `.github/workflows/user-guide.yml` on every push to main.
- Dev dependencies added: Pillow, Zensical (pinned). New pytest marker: `network`.
- Tests:
  - New: `tests/ui/test_extras.py` (the notation label, the size button, shortcuts that confirm like menus, Help > User Guide), `tests/ui/test_user_guide.py` (every menu path in the guide exists), `tests/test_install_script.py` (install, update, uninstall in a temporary home folder), `tests/test_site.py` (the site builds strictly, in order, readable), and a button-gap check over the main window in `tests/ui/test_interface_rules.py`.
  - Also new: `tests/test_loom_details.py` (loom details said once; the notation line in exports). The install test is marked `network` and is skipped, with the reason shown, when offline.
  - No snapshot images changed.

## After stage 18: persona fixes

- File > Print Loom Cards (Ctrl+P), with the system print dialog (DECISIONS 2026-12-14, persona fixes).
- Every export ends with a note naming the file, with Open, Show in Folder and Close. The sidebar's Draft section shows whether the draft is saved. Refused menu commands explain themselves in a dialog.
- Resize Draft asks whether new ends and picks continue the pattern (the default) or stay empty; one undo step either way.
- Fill to Edge opens with the repeat it finds, in plain words ("First end", "Repeats ends 1 to 4 across the rest of the draft"), and says why when there is nothing to fill.
- View > Text Size: Normal, Large, Larger, remembered between sessions. The shortcuts sheet scrolls when it doesn't fit.
- Interface checks added: results are never only in the status bar; text contrast at least 4.5:1 in both themes, by color and as drawn; sidebar headings at 1100 x 760 and 1024 x 700 at every text size; at least 16 px between dialog buttons; the shortcuts sheet fits or scrolls.
- Fixes found by the checks: the Evening error color (#E07B69), the sidebar spacing, the dialog button spacing, and the keyboard focus after a file chooser closes (Ctrl+S straight after Save As did nothing).
- mypy now checks `scripts/`; `make_paper_texture.py` passes.
- Tests:
  - New: `tests/ui/test_persona_fixes.py` (13 tests), 10 new interface rule tests in `tests/ui/test_interface_rules.py` (26 more test cases with their parameters; the dialog checks also cover 2 more dialogs), and new tests for continuing the pattern and the Fill to Edge suggestion in `core/test_transforms.py`, `app/test_transform_commands.py` and `app/test_settings.py`. `app/test_commands.py` gained a "grow, continuing the pattern" case.
  - Changed helpers: `tests/ui/novice.py` answers the new print dialog and records files the weaver asks to open.
  - The theme contrast table now holds the error color to 4.5:1 instead of 3:1, which is stricter.
  - No existing test was weakened, and no snapshot images changed.

## After stage 18: usability safeguards

- Novice-behavior scenario tests for the core tasks (open, edit the threading, change a color, save, make a loom card). They cover double-clicks, near misses, repeated clicks, Cancel at every question, undo and redo past the ends, unsaved work, quitting and crashing mid-task, unexpected order, the keyboard alone, and 200% scale (DECISIONS 2026-12-14).
- Text and interface checks in `check.sh`: a jargon list, messages at grade 8 or below, every action in a menu, tooltips, text at least 14 px, click targets at least 24 px, unique menu access keys, and loom card text at least 10 pt. Click budgets per core task (`tests/ui/click_budgets.py`).
- Fixes found by the checks:
  - Messages rewritten in plainer words.
  - Default cell size 24 px (was 16).
  - Tab reaches the thread color bands.
  - New Tools > Next Color and Previous Color.
  - Six menu access-key clashes removed.
  - Shortcuts sheet and loom card text made larger.
  - A liftplan loom shows "0 (liftplan)" treadles instead of "None".
- `scripts/persona_walkthrough.py`: an agent drives Thrums from screenshots as one of three personas and writes a findings report. The first run's report and screenshots are in `thrums-review/persona-walkthrough/` next to the repository, not in it.
- Tests:
  - New: `tests/ui/test_interface_rules.py` (27 tests), `tests/ui/test_novice_scenarios.py` (21, one of which reruns 37 tests at 200% scale), and their helpers `tests/user_text.py`, `tests/ui/novice.py` and `tests/ui/click_budgets.py`.
  - Changed existing tests, for the rewritten messages (only the expected text changed): `test_cli_show.py`, `test_cli_render.py`, `io/test_native_read.py`, `io/test_native_v4.py`, `io/test_native_stage4.py`, `app/test_commands.py`, `core/test_model.py`, `core/test_presets.py` and `core/test_yarn.py`.
  - Changed existing tests, for the 24 px default: `test_hover_reports_end_and_pick` and `test_animated_zoom_lands_on_the_target` set 16 px first, to keep their old geometry. `test_zoom_is_remembered` now starts at "Zoom 100%" and expects 28 px and "Zoom 117%" after one Zoom In.
  - Changed existing tests, for other reasons: `test_keyboard_moves_cursor_and_toggles` now expects Tab to visit the color bands. `test_a_damaged_copy_is_kept_and_the_rest_restored` replaces `show_warning` with the new optional parent argument.
  - No snapshot images changed.

## After stage 18: WIF shed default, Flip Shed, recovery safeguards

- A WIF file with no Rising Shed line now opens as a rising shed, with a plain note pointing to Draft > Flip Shed (DECISIONS 2026-12-14). The corpus expectation for `weavedreamer-dummy.wif` changed accordingly.
- Draft > Flip Shed and `thrums flip-shed`: switch between a rising and a sinking shed, keeping the tie-up and treadling, as one undoable step.
- Crash recovery offers a recovery copy even when its metadata file is damaged, and the message for a damaged copy says where it was kept.
- `scripts/check.sh --quick` for day-to-day work; `scripts/render_corpus_compare.py` for comparing renders by eye.
- Tests:
  - New: Flip Shed in core, as a command, from the menu and from the CLI, and in the random command sequences. Rising Shed values and the missing line. Export always writes Rising Shed. 34 WIF quirk tests: stray and repeated sections, Windows text, byte order marks, bad numbers and colors, damaged or edited private sections, and long notes. Recovery with damaged metadata, a copy that vanishes, files that can't be deleted or written, and live, gone or foreign sessions. Restoring with one damaged copy.
  - Coverage: `app/recovery.py` 100%, `io/wif.py` 99.1%.
  - Changed existing tests: `test_a_hand_written_file_follows_the_spec` now expects a rising shed and the new note, and its fixture was renamed from `handwritten_sinking.wif` to `handwritten_no_shed.wif`. `test_damaged_metadata_is_skipped` became `test_damaged_metadata_still_offers_the_draft`, which checks the opposite, by decision. No snapshot images changed.

## After stage 18: test infrastructure

- Reference corpus (`tests/corpus/`): 24 drafts with expected drawdowns and thread colors worked out independently of Thrums. 13 are real WIF files from WIFViewer, WeaveDreamer and the WIFStandard example; 11 are constructed (2 to 32 shafts, treadles and liftplans, rising and sinking sheds, colors, yarns, draw cloth, skeleton tie-ups, unthreaded and doubled ends). Each draft is also checked as rendered in the American and European conventions. Sources and licenses are in `corpus.json` and `licenses/` (DECISIONS 2026-12-14).
- Permanent format fixtures (`tests/fixtures/formats/`) written by the stages that first wrote each version: draft formats 1 to 4, settings, loom preset and yarn files, and a stage 12 WIF. A test fails if a format version has no fixture.
- Performance budgets take the best of 7 runs through one helper and run as their own step in `scripts/check.sh`.
- `scripts/check.sh` prints a branch coverage report for core, io and app (pytest-cov, new dev dependency). The report is for information and is not a gate.
- Hypothesis: `check.sh` prints its seed (repeat a run with `THRUMS_HYPOTHESIS_SEED`), and failures print `@reproduce_failure`.
- Changed existing tests: the three performance test files now time through `tests/budgets.best_time`. Their budgets and checks are unchanged; the open and load budgets now take the best of 7 runs instead of 3. No snapshot images changed.

## After stage 18: sidebar starts with Draft and Loom only

- New windows show only the Draft and Loom sections expanded; the others start collapsed (DECISIONS 2026-12-11).
- Tests: a new test checks which sections start expanded. Changed existing tests (they assumed every section starts open): `test_analysis_section`, `test_analysis_skips_work_while_collapsed_and_defers_big_drafts`, `test_adding_a_yarn_and_seeing_the_estimate` and `test_removing_a_yarn_unlinks_and_undoes` now open their section first, as a user would; their assertions are unchanged. No snapshot images changed.

## Fix after stage 18: fabric simulation holes

- Holes in the fabric simulation are now transparent, so the canvas paper and its grain (and the theme) show through, instead of a flat paper color painted over them.
- Threads whose size is a guess (no sizable yarn, or no sett or picks per cm) now fill their space beneath the crossing thread, so with nothing known the fabric simulation matches the thread drawdown exactly, as DECISIONS 2026-12-10 says. Before, guessed widths opened small holes at every crossing.
- Tests: guessed widths match `thread_pixels` exactly; holes are left unpainted when drawn the canvas way (both fail on the old code). Changed existing test: `test_fabric_pixels_widths_and_holes` no longer passes a hole color (the parameter is gone); it now checks that a hole is transparent and that full cover leaves no transparent pixel, with its other assertions unchanged. No snapshot images changed.

## Stage 18: Block drafting

- `core/blocks.py`: block substitution. The current draft is read as a profile (shafts are blocks, a filled tie-up square is pattern) and each square becomes a 4-end, 4-pick unit of summer and winter (Schacht) or twill blocks (Handwoven). Treadled profiles give treadled drafts, anything else a liftplan, on a custom loom with exactly the shafts and treadles needed.
- Draft > Substitute Blocks...: choose the structure, see the shafts and treadles needed and the source, and the full draft opens in a new window with notes in the status bar.
- `thrums blocks PROFILE --structure summer-and-winter|twill-blocks -o OUT`.
- Tests: the source's own summer and winter threading, tie-up and treadling; twill blocks are 1/3 and 3/1 twills that turn between squares; shaft and treadle counts and the 64-shaft limit; liftplan and multi-treadle profiles; colors and unthreaded ends; sinking-shed profiles; the dialog and the new window; the error for an unthreaded profile; the CLI. No existing tests or snapshot images changed.

## Stage 17: Fabric simulation

- `core/fabric.py`: per-thread cover from the yarn's diameter (measured WPI, else Ashenhurst from the count) and the thread spacing (sett, picks per cm), with notes on what had to be guessed.
- A new drawdown mode, Fabric Simulation (View > Drawdown, Ctrl+Alt+K): threads drawn at their real widths for the sett, with gaps and holes where the cloth is open. The status bar says what it is based on. Also in the export dialog ("Fabric") and `thrums render --drawdown fabric`; SVG and PDF embed it as a picture, as for threads.
- Tests: cover from WPI and from the count, capping and flooring, unknown yarns and spacing, mixed warps, fabric pixels (widths, holes, full cover), the View menu action and status message, and `thrums render --drawdown fabric`. Changed existing tests: the two export tests that loop over every drawdown mode now expect an embedded picture for Fabric as well as Threads. No snapshot images changed.

## Stage 16: Sett estimates from grist

- `core/sett.py`: when a yarn has no supplier setts or measured WPI, cotton, linen and worsted yarns get a sett estimate from their count by Ashenhurst's rule (1884): the square root of the yards per pound, less 10%, is the threads per inch side by side, and ends per inch = that x ends / (ends + intersections) for the weave. The estimate is labeled as the closest sett, a firm cloth.
- Satin, lace, basket and other structures now get estimates too (from WPI or the count), from the ends and intersections of the draft's own repeat.
- The sett warning, for estimates from the count, only fires when the sett is denser than the closest sett.
- Cloth section and `thrums yarn sett` show the new estimates and say why there is none (no count, or a fiber the rule does not cover).
- Tests: Ashenhurst's own worked figures (40's and 30's worsted, 80's cotton, 40's linen, his twill example), plied yarns, fibers not covered, WPI before the count, ends and intersections from plain, twill and satin drafts, other structures from the draft, and the warning only when denser. Changed existing tests (they encoded the stage 9 rule "never from grist alone", which this stage replaces): `test_never_from_grist_alone` became `test_no_estimate_without_a_basis` and uses a woollen in metric count and a yarn with no count; `test_no_sett_warning_without_the_inputs` clears the threading for its satin step; `test_sett_with_and_without_a_basis` (CLI) uses the metric-count wool for "no basis" and checks that 16/2 linen now gets Ashenhurst's estimate; `test_adding_a_yarn_and_seeing_the_estimate` expects the estimate from the count before WPI is measured. No snapshot images changed.

## Stage 15: Warp and weft quantities

- `QuantityPlan` on the draft: finished length per piece, pieces, fringe or hems, loom waste, warp take-up and shrinkage, weft take-up, a put-up (grams or meters per cone or skein) for each yarn, and lengths measured on one finished piece. Warp take-up and shrinkage, weft take-up and loom waste start from Handwoven magazine's rules of thumb (10%, 10%, 27 inches), cited in DECISIONS.md.
- `core/quantities.py`: on-loom length per piece, warp length, width in reed, weft per pick and picks woven; for each yarn (or each color without a yarn) the warp and weft lengths, the weight from the yarn's count, and how many cones or skeins to buy, rounded up. Says what is missing (finished length, sett, picks per cm). From measured lengths: the actual take-up, shrinkage and both together.
- File format version 4 adds `quantities`, with `migrate_3_to_4` giving older files the starting plan. Removing a yarn also removes its put-up.
- `SetQuantityPlan` command; the random undo/redo property tests include it, and random drafts in the round-trip tests carry random plans.
- Window: a Quantities section in the sidebar, in cm or inches, grams or ounces, meters or yards as the units setting says, with put-up rows for the yarns in use, the measured piece, and "Use for Next Piece", which copies the measured take-up and shrinkage into the plan.
- CLI: `thrums quantities FILE [--units metric|imperial]`.
- Tests: the worked example, missing inputs, yarns shared by several colors, weights and rounding up, put-ups without a count, the weft shared as in the draft, measured comparisons, plan limits, the text report, format version 4 (round trip, migration, errors), the command and undo, yarn removal, the sidebar (every field, put-ups, imperial units, measured piece, reopening a saved plan) and the CLI. Changed existing tests: `test_current_version_is_3` became `test_current_version_is_4`, and the saved version check in `test_yarns_gui.py` now expects 4. `tests/strategies.py` now gives random drafts a plan and adds `SetQuantityPlan` to the random commands. No snapshot images changed.

## Stage 14: Loom cards

- `thrums/cards.py` (no Qt): the threading card (the shafts for each end, more than one shown as "2+3", unthreaded as "-"), the treadling card (the treadles for each pick, or on a liftplan loom the shafts to raise or lower), and the tie-up (on countermarch looms, what each treadle raises and lowers). Every end and pick is listed; each card says how its sequence repeats, and repeats of 4 or more are marked where they start. Plain text output.
- `ui/cards_pdf.py`: the cards as a PDF on Letter or A4, as many pages as needed. Rows flow down columns, every pick has a box to tick, threading lines hold 8 ends and break where a repeat starts, and each page has a footer with the title and "page N of M".
- Window: File > Export Loom Cards writes the PDF (A4 with metric units, Letter with imperial). In draw cloth mode with a drawing that doesn't fit the loom, the cards say they show the last grids that fit.
- CLI: `thrums cards FILE` prints the text cards; `-o cards.pdf` or `-o cards.txt` writes a file, with `--paper letter|a4` for PDF.
- Tests: card contents (several shafts or treadles, blank ends and picks, sheds, countermarch, liftplan, empty drafts, the draw cloth note), repeat marks and summaries, a property test that lines cover every step once with marks at each repeat start, PDF layout (a box per pick, every end and pick listed, within the margins, page count and paper), the window action and errors, and the CLI. No existing tests changed. No snapshot images changed.

## Stage 13: PNG, SVG and PDF export

- `ui/export.py`: pictures of a draft as PNG, SVG or PDF, drawn by the same renderer as the window, on plain paper in the light theme. SVG and PDF are vector: the cloth is drawn as shapes, and the rules over it get the colors the window's blend modes give (SVG and PDF cannot blend). Thread drawdowns are pictures of threads, so that part is an embedded image. PDF goes on one Letter or A4 page (turned to suit the picture, shrunk to fit if needed, never enlarged) or on a page the size of the picture. PNG exports that would be too large are refused with a suggestion.
- `ui/render.py`: a cloth-only layout (the drawdown alone), and `RenderOptions.vector`.
- Window: File > Export Image opens a dialog that starts from the window's drawdown mode, convention, rule spacing and zoom: format, the whole draft or the cloth only, drawdown, title and loom, numbers, thread colors, cell size, PNG scale and PDF paper (A4 with metric units, Letter with imperial). It shows the size of the result before asking where to save. The window stays on its own file.
- CLI: `thrums render` also writes .svg and .pdf, with `--cloth-only` and `--paper letter|a4|fit`. PNGs from `render` are unchanged.
- Tests: the vector cloth matches the window's painting pixel for pixel across fixtures, themes, drawdown modes, conventions and cell sizes; SVG has no embedded images except for thread drawdowns; PDF page sizes, orientation and shrinking; plain paper; PNG size limit; the dialog's defaults, rows and size note; exporting and errors from the window; the CLI. Changed existing test: `test_render_rejects_bad_options` expected "the output must be a .png file" for a .jpg and now expects "the output must be a .png, .svg or .pdf file". No snapshot images changed.

## Stage 12: WIF import and export

- `io/wif.py`: reads and writes WIF 1.1 (Weaving Information File), following the 1997 specification. It reads threading (including more than one shaft per end), tie-up, treadling (including several treadles per pick) or liftplan, rising or sinking shed, the color table with any palette range, warp and weft colors, title, author and notes, and sett and picks per cm from spacing in inches or centimeters. Sparse data, comments, mixed-case names and unordered lines are handled. Anything not read as-is gives a note, and broken files give clear errors naming the line.
- Exports add a [PRIVATE THRUMS DRAFT] section, so a Thrums to WIF to Thrums round trip is exact (loom, yarns, structure, color names, the draw cloth drawing). Other programs skip it, and Thrums ignores it if another program changed the weave.
- Window: File > Open reads .wif files as new, unsaved drafts and shows any notes; File > Export WIF writes a copy and the window stays on its .thrums file.
- CLI: `thrums wif export` and `thrums wif import`; `show`, `validate`, `convert` and `render` accept .wif files.
- Fixed: resizing a draft with no ends or picks could refer to a palette color that does not exist (found by the random edit tests).
- Tests: hand-written sample files covering the spec's rules (sinking shed by default, duplicate keys, unlisted sections, 0-999 color range, obsolete color form, decipoints, varying spacing), error messages, the [WIF] header and [CONTENTS], fixtures read back without the private section, exact round trips and weave, color and spacing round trips over random drafts, the CLI commands, and pytest-qt tests for opening and exporting. Changed existing test: `test_format_for_unknown_extension` used `.wif` as its example of an unknown extension and now uses `.dtx`. No snapshot images changed.

## Stage 11: Draw cloth mode

- `core/drawcloth.py`: derives the threading, tie-up and treadling (or liftplan) from a drawn drawdown, with shafts and treadles in order of first appearance. Handles blank ends and picks, liftplan looms and sinking sheds. Reports how many shafts and treadles a drawing needs, and keeps the last grids that fit when the drawing needs more than the loom has.
- `Draft.drawing`; the drawdown is the drawing in draw cloth mode. File format version 3 with `migrate_2_to_3`.
- Validation: `drawing_needs_more`, a warning such as "This drawing needs 6 shafts; the loom has 4."
- Commands: `PaintDrawing` (a drag merges into one undo step), `StartDrawing` and `StopDrawing`. Grid edits are refused while drawing. Resize, Change Loom and the transforms keep the drawing and rebuild the grids. The random undo/redo property tests include the new commands.
- Window: Draft > Draw Cloth (Ctrl+Shift+D) and Edit Threads (Ctrl+Shift+T), each asking first when it would renumber the grids or change the cloth. Draw and Erase work on the drawdown while drawing. An Editing row in the Draft section shows the mode, and New Draft has "Start by drawing the cloth".
- Tests: derived grids weave the drawing (property test over control modes and sheds), first-appearance order, blank threads, misfit warnings, start and stop, transforms, loom changes and resizing with a drawing, format v3 round trip, migration and errors, command undo and merging, and pytest-qt tests for drawing, the menu items and confirmations, and New Draft. Version-pinned tests changed: `test_current_version_is_2` became `test_current_version_is_3`; the saved version check in `test_native_v2.py` and `test_yarns_gui.py` now expects 3. No snapshot images changed.

## Stage 10: Analysis and transforms

- `core/analysis.py`: float lengths for every cell, warp and weft, face and back, with optional wraparound; the longest floats with where they start; the cloth's repeat (and the threading and treadling repeats). Vectorized with NumPy.
- Validation: `long_float`, a warning for floats longer than the user's limit (off until set; Thrums suggests no limit).
- `core/transforms.py`: insert, delete, repeat N times, fill to edge, point, reverse (on ranges of ends or picks), invert tie-up (or liftplan), treadle as drawn in; `plan_*` functions list exactly what would be removed, for the confirm step.
- Commands for every transform, all undoable; the random undo/redo property tests now include them.
- Window: Select tool (S) for ranges of ends or picks, with Shift to extend, Escape to clear and Delete to delete; a Transform menu with one dialog that is filled in from the selection and says what will happen; an Analysis section (repeat, longest warp and weft floats in threads and in cm or inches, a longest-float limit, wraparound).
- Switching to Draw, Erase or Pick Color clears the selection.
- Fixed: the Units choice is saved right away.
- Tests: float lengths against a brute-force count on random drafts, wraparound, blank threads, repeats, the `long_float` rule, each transform and its removal plan, transforms keeping everything else, every transform command applying and undoing, refused transforms changing nothing, and pytest-qt tests for selecting, the Transform menu, Delete, the dialog checks, Invert Tie-up, Treadle as Drawn In, and the Analysis section. No existing tests changed. No snapshot images changed.

## Stage 9: Yarns and sett

- `core/yarn.py`: count systems (cotton, linen, worsted, metric, tex, denier, direct) with exact grist in m/kg and yd/lb; lenient count parsing ("8/2" with a system, "Nm 16/2", "tex 30x2", "3360 ypp", "420 m/100g") that never guesses an unnamed system; fibers; `Yarn`; yarn files and the library (built-in, then `$XDG_CONFIG_HOME/thrums/yarns/`, user entries override built-ins, broken files skipped with a warning).
- Built-in library of 12 generic yarns, grist computed from the count, no WPI or setts (`resources/yarns/builtin.json`), and `resources/schemas/yarn.schema.json`.
- `core/sett.py`: `estimate_sett` (supplier setts, then WPI rules of thumb for plain weave and twill, otherwise none, with the reason), dominant warp yarn for mixed warps, width in reed.
- Validation: `sett_far_from_estimate` (margin 20%, a setting); `width_exceeded` now has a sett to work with.
- File format version 2 with `yarns` and `cloth`; `migrate_1_to_2`; clear errors for bad yarns and dangling links.
- Commands: `AddYarn`, `RemoveYarn`, `LinkPaletteYarn`, `SetSett`, `SetPpcm`, `SetStructure`.
- Window: Cloth section (structure, sett, picks, width in reed, sett estimate with its basis and a reminder to sample, Use Estimate); Yarns section (yarns with skein chips, Library, New, Edit, Remove); yarn library browser (search; fiber, count system and grist range filters; Add to Draft); yarn editor (count with live grist, WPI with how-to-measure help, suggested setts, colors, source, notes, Save to My Yarns); the palette's color dialog links a color to a yarn and offers its colors; View > Units (metric or imperial).
- CLI: `thrums yarn list|show|grist|sett|validate|export|import`.
- Review fixes: typing into the sett and picks boxes works anywhere; a Colors button in the Yarns section links palette colors to the selected yarn; the collapsed Draft section shows the draft title; blank ends and picks are one "Not drafted yet" note instead of warnings.
- `CONTRIBUTING-YARNS.md`: building and sharing a sourced yarn library.
- Tests: grist for every count system (including 8/2 cotton = 3360 yd/lb and 16/2 linen = 2400 yd/lb), parser cases including ambiguous input, each sett estimate path, the sett rule, version 1 files loading and migrating, version 2 round trips and errors, yarn library schema validation and overrides, My Yarns, the yarn CLI, and pytest-qt tests for adding a yarn and seeing the estimate, the editor, the browser filters, units, palette links, and removing a yarn. Property tests now cover yarns and the new commands. No snapshot images changed.

## Stage 8: Color

- Palette panel in the sidebar: the draft's colors as small skeins; the current color has a ring and a check mark. Add a named swatch (12 natural-dye starters) or any color through the color picker, edit a color's name and value, remove a color (if threads use it, Thrums lists the ends and picks and asks which color replaces it; one undo step).
- Paint the warp and weft color bands with the current color (one undo step per drag); hovering a band shows the thread and its color name.
- Eyedropper tool (I, tool rail): picks the color of a band cell or of the thread visible in the drawdown.
- Draft > Color Sequence (Ctrl+Shift+E): type an order such as "4 Indigo, 2 Madder" and repeat it across the warp or weft or a range, with a preview and clear messages for mistakes. Draft > Weft Colors as Warp (Ctrl+Shift+Y).
- Thread drawdown mode: View > Thread Drawdown (Ctrl+Shift+K) draws each cell as a shaded thread segment; `thrums render --drawdown ink|color|thread`.
- Core: `core/colors.py` with the swatches, color-blindness simulation (Machado et al. 2009), CIE76 color difference, and color sequence parsing. Commands: per-thread colors and drag merging for `SetWarpColor` and `SetWeftColor`, `RemovePaletteColor`.
- Tests: swatches, default palette and highlight colors stay distinct under protanopia, deuteranopia and tritanopia; sequence parsing; color commands with undo and merging; thread pixels; pytest-qt tests for the palette panel, painting bands, eyedropper, color dialogs and the sequence dialog. New snapshots `thread-light-1x` and `thread-dark-2x` (via `--update-snapshots`); no existing snapshots changed.

- After review: the sidebar and dialogs grow with wrapped text instead of squeezing it (warnings, loom name, dialog messages), and the sidebar content never runs under its scrollbar; palette chips wrap to the sidebar width. Hovering a color band, or the drawdown with the eyedropper, shows a tooltip naming the color. The Color Sequence dialog lists the palette's colors as buttons that add them to the order, completes color names as you type, and lists the palette's names when a name is not found.

## Stage 7: Loom setup and live constraints

- New Draft (Ctrl+N): pick a loom in the preset browser (filter by maker, type, and shafts; details with source, upgrade options, and notes) or set up a custom loom; ends, picks, and title. The last chosen loom is remembered.
- Loom editor (Draft > Edit Loom, Ctrl+Shift+L): type, control, shed, shafts, treadles, treadles per pick, dobby bars, weaving width. "Save to My Looms" stores the loom as a user preset (`$XDG_CONFIG_HOME/thrums/looms/`), so it appears in the browser.
- Change Loom (Ctrl+L) and Resize Draft (Ctrl+R): before anything is removed, a summary lists exactly what goes (ends, picks, shaft and treadle marks) and asks to go ahead; removal and change are one undo step. Drafts that cannot fit the new loom (too many distinct lifts for its treadles, too many treadles per pick) are refused with the picks involved, and nothing changes.
- Warnings panel in the sidebar: warnings first, then notes, with a triangle or circle icon; clicking one scrolls to it on the canvas and outlines it.
- Canvas highlights for soft warnings: a faint ochre wash with fine hatching plus a marker by the row or column number. View > Show Warnings (Ctrl+Shift+W) turns them off. Unthreaded ends and undrafted picks are not marked, so new drafts stay clean. Warnings refresh shortly after editing stops, so edits stay fast.
- Refused edits keep the stage 6 flash and status-bar reason.
- Core: `convert.plan_loom_change`, `plan_resize`, `trim_to_loom`, `change_loom_removing`; `ChangeLoom(remove_misfits=True)`. The "too many tie-ups" message now names the picks; "never interlace" agrees in number.
- Spin boxes are typed or stepped with the keyboard and wheel (the clipped arrow buttons are gone).
- Tests: plans and their exact wording, one-step undo of loom changes, highlights on new and partly drafted drafts, My Looms saving (schema-valid, accent-folded file names), highlight hatching and markers in rendered pixels, and pytest-qt tests for New Draft, the browser filters, the loom editor, Change Loom, Resize, warnings, and the three stage 7 acceptance checks. No snapshot images changed.

## Stage 6: GUI shell and canvas

- `thrums gui [FILE...]`: one window per draft with the editing canvas, a tool rail (draw, erase), a sidebar (draft and loom), menus, and a status bar ("End 12, Pick 30", loom, size, zoom).
- `ui/canvas.py`: click and drag editing through commands (one undo step per drag), drafting conventions including the sinking-notation complement, refused edits flashed with the reason, smooth zoom around the pointer, panning, keyboard cell cursor (arrows, Tab, Space, Delete), incremental repaints.
- `ui/style.py`: Fusion base, palette, and one stylesheet generated from the theme; light and evening themes switch live.
- Files: open, save, save as, recent drafts; clear messages for damaged files and for files from a newer Thrums (Save As instead).
- Safeguards: autosave every 60 s with recovery at startup, unsaved-changes prompt, crash handler with rotating logs in `$XDG_STATE_HOME/thrums/logs/`, settings file with per-value defaults, translatable UI strings, shortcuts overlay (? or F1).
- Faster editing: incremental drawdown updates in `Document`, clip-limited rendering, pre-blended paper texture.
- `thrums show --convention american|european`.
- Desktop launcher, `.thrums` MIME type, app icon, `scripts/install-desktop.sh`.
- Tests: pytest-qt tests for clicking, dragging, undo, save and open, closing, autosave and recovery, crash handling, shortcuts, settings; incremental repaint equals a full repaint; clipped rendering equals a full render; budgets for edit-and-repaint and open-to-first-paint on a 2000 x 2000 draft. No snapshot images changed during the stage.
- After the review: color drawdowns keep a visible edge and grid when the cloth matches the paper; `color-light-1x` and `color-dark-2x` snapshots updated for this.

## Stage 5: Theme and offscreen rendering

- `ui/theme.py`: light and evening (dark) themes as data, with font families and WCAG contrast helpers.
- `thrums/convention.py`: drafting conventions (American, European, Custom) and the rising or sinking tie-up notation.
- `ui/layout.py`: Qt-free geometry for every block (threading, tie-up, treadling or liftplan, drawdown, color bands, numbers) in any convention, with hit testing.
- `ui/render.py`: `render_image` and `paint_draft` (respects the painter's clip); cell styles ink, dot, numeral, and mark; ink and color drawdowns; yarn-like warp and weft swatches; Plex Mono numbers; optional Fraunces title and loom line; subtle paper grain; device-pixel-aligned rules at any scale.
- `ui/assets.py`: bundled font loading, themed icons, paper texture, headless Qt app for rendering.
- Bundled IBM Plex Sans, IBM Plex Mono, Fraunces, 22 Phosphor icons, and their licenses; `scripts/make_paper_texture.py`.
- CLI: `thrums render FILE -o OUT.png [--theme light|dark] [--convention american|european] [--drawdown ink|color] [--cell PX] [--scale N] [--no-header] [--force]`.
- Tests: every cell of every fixture lands where the layout says, in all 16 convention combinations; color drawdown pixels; clipping; strong rules counted from end 1; layout property tests (no overlaps, every cell maps there and back); theme contrast; no hard-coded colors outside `theme.py`; icons and licenses; `pytest --update-snapshots` with 11 new reference images.
- After the review: faint rules across ink drawdown cells; 9 reference snapshots updated for this.

## Stage 4: Native format (v1)

- `io/base.py`: `DraftFormat` interface; `DraftFormatError`, `NewerVersionError`, `SaveRefusedError`. `thrums.io.format_for_path` chooses a format by extension.
- `io/native.py`: `NativeFormat`; `save` keeps the previous file as `NAME.thrums.bak`, refuses to overwrite a file from a newer format version, writes atomically with fsync, and keeps permissions and symlinks; `migrate` and the `MIGRATIONS` chain for future versions; `file_version`; clearer errors for empty, binary, truncated, deeply nested, and wrongly typed files, and for newer versions.
- CLI: `thrums convert` will not write over a newer-version file.
- Tests: property tests that any draft (either control mode, any palette, unicode text) survives save and load and writes identical bytes when saved again; damaged-file fuzzing that only ever yields a draft or a `DraftFormatError`; `.bak` contents, permissions, symlinks, and failure at each step; newer-version refusal; migration ordering with made-up versions; loading 64 shafts, 2000 x 2000 within the open budget (about 30 ms).

## Stage 3: Document and commands

- `app/commands.py`: `SetCell`, `PaintCells` (merges within one drag stroke), `SetThreadingShaft`, `ResizeDraft`, `SetWarpColor`, `SetWeftColor`, `EditPalette` (with `add` and `replace`), `ChangeLoom`, `EditMeta`; `Region` for change notification; `CommandRejectedError`.
- `app/document.py`: `Document` with `execute` (validates and rejects HARD violations, leaving the draft unchanged), undo and redo with labels, drag merging and `end_merge`, dirty tracking that survives undo, redo, merges, and discarded branches, a 1000-step history cap, cached drawdown and violations, and plain-callback change listeners.
- Tests: every command's apply then revert restores the draft exactly; refused commands change nothing; a drag is one undo step; property test of random command sequences: undo all restores the original, redo all restores the final state, and no HARD violation ever remains.

## Stage 2: Looms, presets, validation, conversion

- `core/loom.py`: loom type sets the control mode (CUSTOM is free); `LoomPreset`, preset parsing with variant expansion, `load_presets` (built-in plus `$XDG_CONFIG_HOME/thrums/looms/`, user files override by id, corrupt or invalid files skipped with a warning), `preset_to_dict` for sharing.
- `thrums/resources/schemas/loom-preset.schema.json` (JSON Schema 2020-12) and seven generic presets in `thrums/resources/presets/looms/`. No named models yet (DECISIONS 2026-12-08).
- `core/validate.py`: `Severity`, `Location`, `Violation`, `ValidationConfig`; rules `shaft_out_of_range`, `treadle_out_of_range`, `treadles_per_pick` (HARD); `unbalanced_shed`, `dobby_bars_exceeded` (picks in the repeat), `width_exceeded`, `heddles_exceeded`, `end_never_interlaces`, `pick_no_interlace`, `unused_shaft`, `unused_treadle`, `loom_type_custom` (SOFT). About 5 ms on 64 shafts, 2000 x 2000 (budget 100 ms).
- `core/convert.py`: `to_treadling` (one treadle per distinct lift, first-use order) and `change_loom`; both keep the drawdown and refuse with HARD violations instead of dropping data.
- `io/native.py`: writer and atomic save (needed by `convert`).
- CLI: `thrums validate`, `thrums convert`, `thrums loom list|show|validate|export`.
- `CONTRIBUTING-LOOMS.md`; `thrums/paths.py` (XDG folders); tests never touch real user folders.
- Tests: one violating and one passing case per rule; round trip treadling to liftplan to treadling; over-capacity conversion; schema checks for every bundled preset; variants, overrides, and corrupt files; property tests that `change_loom` keeps the cloth or refuses, and that random drafts have no HARD violations on their own loom.
- Dependency added: `jsonschema` (approved 2026-12-08).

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
