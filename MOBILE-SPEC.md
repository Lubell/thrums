# Thrums Mobile: Project Specification (Phase 2)

This spec extends `SPEC.md`. Everything there still applies (conventions, safeguards, the "never invent reference data" rule, stage discipline, `DECISIONS.md`) unless this document says otherwise. That includes the usability rules added since the desktop build (interface checks, novice scenario tests, click budgets, contrast, text size, persona walkthroughs; see section 5.1). Read `SPEC.md`, `DECISIONS.md` and this file before starting any M-stage.

## 0. Where the work happens, and what users receive

**One repository, one `main`.** The desktop app stays in `thrums/`; the web app goes in `web/`. There is no long-lived mobile branch.

- Every piece of work, desktop or mobile, gets a short-lived branch from `main` and merges back after approval. Mobile stage branches are named `mobile-mN-name`.
- Every change must pass both the desktop gate and the web gate (`scripts/check.sh` runs both once `web/` exists), so the shared core is always tested against both apps.
- Desktop beta fixes and mobile stages can be in progress at the same time; neither waits for the other.

**Users receive releases, not `main`:**

| | Developer | Desktop users | Phone and tablet users (from M4) |
|---|---|---|---|
| What they get | The whole repository | Only the desktop app: a built wheel of `thrums/`, from a tagged release | Only the web app, from its published address |
| When it changes | On every merge to `main` | When a `desktop-v*` tag is pushed (for example `desktop-v1.1`) | When the web app is published (stage M4 onward) |

- A GitHub Actions workflow builds the wheel when a `desktop-v*` tag is pushed and attaches it to a GitHub Release. The wheel contains `thrums/` only, never `web/`, tests or docs; a test checks its contents.
- `install.sh` installs the wheel from the latest `desktop-v*` release, so users no longer need `git`. `THRUMS_SOURCE` still overrides it for testing.
- The web app is not published anywhere until stage M4.

---

## 1. Goal

Weavers increasingly work on phones and laptops. Thrums Mobile starts as a **loom companion** (open a draft and follow it at the loom) and grows, stage by stage, into a **full drafting app** on phones and tablets, with the same file format and the same core logic as the desktop app.

Platform order: **Android first**, then iOS. The interface is responsive from day one (phone, tablet, laptop widths) so the same app can later serve larger screens.

### Non-goals for phase 2
- Replacing the Qt desktop app. Desktop stays as it is; whether the web interface eventually replaces it is an open question (section 12).
- Cloud sync or accounts. Files move between devices as files (share, cloud folders, email).
- App store releases before stage M4 (Android) and M8 (iOS).

---

## 2. Architecture decision

**A web app (TypeScript) with the existing Python core running in the browser through Pyodide (WebAssembly), installable to the home screen, optionally wrapped later for app stores.**

```
web/                         new: the mobile app
  src/
    worker/                  Web Worker that hosts Pyodide and the thrums core
    bridge/                  typed TypeScript client for the worker (one function per bridge call)
    render/                  canvas renderer (port of ui/render.py drawing rules)
    views/                   screens: library, viewer, companion, editor
    theme.json               generated from thrums/ui/theme.py (never hand-edited)
  public/                    manifest, service worker, icons, fonts (woff2)
  tests/                     Vitest unit tests, Playwright end-to-end tests
thrums/
  bridge.py                  new: JSON-in/JSON-out API over core/, io/, app/ (Qt-free)
```

Why this approach
- `core/`, `io/` and `app/` (about 7,300 lines, already Qt-free and heavily tested) are reused unchanged. There is one source of truth for drawdown, validation, conversion, yarns, sett, blocks and the file format.
- One codebase covers Android, iOS, tablets and laptop browsers. No app store is needed to install it (it also works on phones without Google services).
- Pyodide publishes NumPy 2.x wheels, matching the project's `numpy>=2.1` requirement.

Costs, accepted
- First load downloads Pyodide and NumPy (roughly 10 to 15 MB), cached afterward.
- The interface (rendering, gestures, screens) is new code in TypeScript; the Qt interface does not carry over.

Escape hatch: all core access goes through `thrums/bridge.py` and its TypeScript client. If Pyodide ever proves too slow or heavy, the core can be ported behind the same interface, verified by the same shared fixtures.

Alternatives considered and rejected (record in `DECISIONS.md`): PySide6 on Android (Android support immature, no iOS, desktop widgets feel wrong on touch); porting the core to TypeScript now (two cores to keep in sync); Flutter or native Kotlin/Swift (full rewrite of the core).

---

## 3. Required change to the Python package (stage M0)

`pyproject.toml` currently lists `PySide6-Essentials` as a hard dependency, so the package cannot be installed in Pyodide. Change to:

```toml
dependencies = ["numpy>=2.1,<3", "jsonschema>=4.23,<5"]

[project.optional-dependencies]
gui = ["PySide6-Essentials>=6.12,<6.13"]
```

- The desktop install becomes `uv tool install "thrums[gui]"`; update README, `docs/SYSTEM-DEPENDENCIES.md`, and the `thrums gui` command (clear message if PySide6 is missing).
- **The one-line installer must change in the same commit.** `install.sh` installs `git+https://github.com/Lubell/thrums` today; without the extra, a fresh install would have no window. It must install `thrums[gui] @ git+https://github.com/Lubell/thrums` (and the same for `THRUMS_SOURCE`). Update its network test to check that `thrums gui` can import PySide6 after installing, and that an update from a pre-M0 install gains the extra. The user guide's install page needs no change, because the one-line command stays the same.
- Desktop users are unaffected until the next `desktop-v*` release, which then installs the `gui` extra automatically.
- Add a test that imports every module in `thrums.core`, `thrums.io`, `thrums.app`, `thrums.bridge` and `thrums.convention` with Qt blocked (`sys.modules["PySide6"] = None`), so Qt can never creep into shared code.
- **Verify in M0** that `jsonschema` and its compiled dependency (`rpds-py`) load in the chosen Pyodide version. If not, route schema validation through `thrums/core/schema.py` to a fallback (TypeScript `ajv` on the web side, schemas shared from `thrums/resources/schemas/`). Record the outcome in `DECISIONS.md`.

---

## 4. The bridge (`thrums/bridge.py`)

A thin, Qt-free module that the web worker calls. Rules:
- Inputs and outputs are JSON-serializable (dicts, lists, strings, numbers) or bytes. Grids cross as flat `uint8` buffers plus a shape, not nested lists.
- The worker holds open documents (`app.Document`) by id; the UI never holds core state.
- Every mutation goes through existing `app/commands.py` commands, so undo, validation and HARD-violation refusal behave exactly as on desktop.
- Errors return `{ok: false, error: {code, message}}` with plain-language messages; never a traceback to the UI.

Initial API (extend per stage):

```python
open_bytes(data: bytes, filename: str) -> {doc_id, summary}      # .thrums or .wif
new_draft(loom_preset_id, num_ends, num_picks) -> {doc_id, summary}
view(doc_id, convention: str | dict) -> {
    shape, threading, tieup, treadling, liftplan, drawdown,       # uint8 buffers, display-oriented
    warp_colors, weft_colors, palette, loom, meta, violations}
execute(doc_id, command: dict) -> {ok, violations, changed_region}
undo(doc_id) / redo(doc_id) -> {ok, changed_region}
save_bytes(doc_id, fmt: "thrums" | "wif") -> bytes
validate(doc_id) -> violations
presets() / yarns() -> lists
```

- Display orientation (American, European, custom) is applied by `thrums/convention.py` inside `view`, so both front ends lay drafts out identically.
- Bridge contract tests run in pytest (desktop CI) and again through Pyodide in Node (web CI), on the same fixtures.

---

## 5. Design on small screens

The warm, craft-like design from `SPEC.md` section 10 carries over: same theme tokens, fonts, cell styles and drawdown modes.

- `scripts/export_theme.py` writes `web/src/theme.json` from `thrums/ui/theme.py`. A test fails if it is out of date. Colors are never hard-coded in `web/`.
- Fonts are served as woff2 conversions of the bundled OFL fonts, with their licenses.
- Touch targets are at least 48 dp; primary actions sit in the bottom third of the screen (thumb reach).
- **Phone portrait:** one focus area at a time (drawdown, or the current pick in companion mode) with a small overview strip; quadrants are reached by swiping or tabs. **Phone landscape, tablet, laptop:** the four-quadrant layout from desktop.
- Editing cells smaller than a fingertip uses a **cell cursor**: tap moves a highlighted cursor (with a magnified lens near the finger), a large button toggles. Direct tap-to-toggle is available once zoomed in far enough that cells exceed the touch target size.
- Gestures: pinch to zoom, two-finger pan, one-finger pan in view mode. No gesture is the only way to do something.
- Light and "evening" themes; respect the system dark-mode setting by default.
- The drafting layouts (American, European, custom) and the tie-up notation label ("Filled = shaft rises") work as on desktop, through `thrums/convention.py`.

### 5.1 Usability rules carried over from desktop

The desktop safeguards apply to the web app from the stage where each screen appears, adapted to touch:
- **Text Size** (Normal, Large, Larger) for all interface text, separate from draft zoom, remembered on the device; also follow the system text size.
- **Room for the draft:** in phone portrait the draft keeps at least 60% of the screen height at every text size, checked automatically at Normal, Large and Larger (like the desktop sidebar rule); less-used buttons go into a More menu (DECISIONS 2026-12-16). On its side the phone shows one bar, at the bottom, and the draft keeps at least 60% there too; where the three drawdown choices don't fit in it, they become one button with a menu (DECISIONS 2026-12-17).
- **Contrast:** all text, including secondary text, at least 4.5:1 in both themes, checked automatically.
- **Spacing:** at least 16 px between any two buttons side by side, and touch targets at least 48 dp.
- **Results are never only transient:** saves, exports, imports and failures are confirmed in a way that does not depend on reading small text (not only a toast that disappears).
- **Plain language:** the desktop jargon word list and readability target apply to every web string; share the word list rather than copying it.
- **Novice scenario tests** in Playwright: mis-taps near cell edges, double taps, back button and closing the tab mid-task, cancel at every question, repeated undo, rotating the phone mid-task. Pass means no data loss and always recoverable.
- **Click (tap) budgets** for the core tasks of each stage.
- **Persona walkthroughs** before each [review] stage, using the existing script adapted to a phone-sized viewport.

---

## 6. Loom companion (core of the first release)

What a weaver needs at the loom:
- **Pick tracker:** the current pick highlighted across drawdown and treadling, with a large readout: pick number, treadle(s) to press (or shafts to lift for liftplan looms, or both), and the weft color as a yarn swatch.
- **Big step controls:** next and previous pick, filling the lower part of the screen, usable without looking.
- **Pedal and keyboard support:** Bluetooth page-turner pedals and keyboards send key events; map Arrow, Page Up/Down, Space and Enter to step. Configurable.
- **Repeat awareness:** show "pick 7 of 24 in the repeat, repeat 3"; optional sound or vibration at the end of a repeat (vibration on Android only).
- **Threading mode:** the same tracker for ends, for threading the loom (end number, shaft, warp color), stepping in groups of 4 or 8 as an option.
- **Screen kept awake** while the companion is open (Screen Wake Lock API), released when leaving.
- **Position remembered** per draft (keyed by a hash of the draft content plus filename), restored on reopening, with a "start over" action.
- **Conventions:** the user's preferred layout (American, European, custom) applies here too.

---

## 7. Files and storage

- **Library:** drafts stored on the device (Origin Private File System, falling back to IndexedDB), listed with a small drawdown thumbnail, title, loom and last-opened date.
- **Import:** file picker; Android share target (open `.thrums` and `.wif` shared from a file manager, email or cloud app); drag and drop on laptops.
- **Export:** share sheet (Web Share API) or download, as `.thrums` or `.wif`.
- **Same files everywhere:** the web app reads and writes exactly the desktop format through `thrums/io/`. The format is never forked; a file saved on the phone opens on desktop and vice versa (tested in both directions).
- **Data safety** (mirrors `SPEC.md` 14.2): autosave on every change to on-device storage, keep the previous version, ask the browser for persistent storage (`navigator.storage.persist()`), and remind the user to export important drafts, since browsers can clear site data.

---

## 8. Offline and installation

- Service worker precaches the app shell, Pyodide, NumPy, the thrums wheel, fonts, presets and yarns. After first load the app works with no network.
- Web app manifest with Thrums icon, name, theme color, standalone display, and file handlers for `.thrums` and `.wif` where supported.
- Updates: a new version is downloaded in the background and applied on next launch, with a quiet "updated" note. Never interrupt an open companion session.
- **Android packaging (M4):** first as an installable web app (Chrome and Chromium-based browsers). Optionally wrapped with Capacitor into an APK for sideloading, F-Droid or Google Play; decide at M4.
- **iOS packaging (M8):** Safari home-screen app first; a Capacitor build for the App Store needs a Mac and an Apple developer account.

---

## 9. Tech stack (web)

| Concern | Choice |
|---|---|
| Language | TypeScript (strict) |
| Build | Vite |
| UI | Plain TypeScript with a small component layer, or Preact; decide at M0 and record. No heavy frameworks. |
| Rendering | HTML canvas (2D), devicePixelRatio-aware, incremental redraw |
| Python in browser | Pyodide (pin an exact version), inside a Web Worker |
| Tests | Vitest (unit), Playwright (end-to-end, including Android emulation profiles and touch), Pyodide in Node for bridge tests |
| Lint/format | ESLint + Prettier |
| Packaging (later) | Capacitor |

`scripts/check-web.sh` runs lint, type check, unit tests, bridge tests and end-to-end tests. `scripts/check.sh` calls it when `web/` exists, so "done" still means one green gate.

---

## 10. Performance budgets (web)

**Reference profile (binding):** an emulated mid-range Android phone in Playwright's Chromium, standing for a 3 to 4 year old mid-range phone (for example a Samsung Galaxy A-series or a Pixel 6a):
- viewport 412 x 915 CSS pixels, touch, a phone user agent;
- CPU 4 times slower than the computer running the test (Chrome's CPU throttling);
- network: Chrome DevTools' "Fast 4G" preset, 9 Mbps down and 1.5 Mbps up, each times 0.9 (1,012,500 and 168,750 bytes per second), and a latency of 60 ms times 2.75 (165 ms) (source: `front_end/core/sdk/NetworkManager.ts` in ChromeDevTools/devtools-frontend, `Fast4GConditions`).

The budgets below are enforced against this profile in CI on every change. Thresholds and the profile live in one config file.

**Real-device check (not binding):** at every [review] stage the user tests on their own phone, a Pixel 6a running CalyxOS (no Google services; microG). Before each review, short step-by-step instructions say how to open that stage's version on the phone and what to try; the user's results go into the review summary. This phone is not the reference for the budgets.

| Operation | Budget |
|---|---|
| Cold start, first visit (network) | report only, no budget |
| Cold start from cache to library visible | < 2 s |
| Pyodide and core ready (in the background) | < 5 s |
| Open a 32-shaft, 1000 x 1000 draft to first paint | < 1.5 s |
| Step one pick in companion mode | < 16 ms |
| Single-cell edit to repaint | < 50 ms |
| Reopen a recently opened draft to the viewer (from M3, the companion screen), without Python | < 1.5 s |

The library and companion screens must show useful content (cached thumbnails, last position) before Pyodide finishes loading.

**Startup without Python.** Startup time is the main risk for the loom companion, so:
- The first time a draft is opened, its computed view (grids, colors, the drafting layout's order, repeat information) is cached on the device, keyed by a hash of the draft's content. Reopening it, and the companion screen, use the cache and do not wait for Python.
- Python loads in the background and is required only for editing (and for opening a draft not seen before).
- Python's startup is measured on the reference profile and reported. Then, in this order, the stage tries loading only the packages each screen needs, and Pyodide memory snapshots, and reports what each saves.

---

## 11. Stages

Same discipline as `SPEC.md`: one branch per stage (`mobile-mN-name`), green gate, `CHANGELOG.md` entry, stop at the end. **[review]** stages wait for explicit approval and include testing on a real Android phone (the user's own phone; section 10).

| Stage | Deliverable | Acceptance |
|---|---|---|
| **M0. Groundwork** | Release workflow and `install.sh` installing release wheels (section 0); PySide6 made optional (`thrums[gui]`) with `install.sh` updated in the same commit; Qt-blocked import test; `web/` skeleton (Vite, TypeScript, ESLint, Vitest, Playwright); `scripts/check-web.sh` wired into `check.sh`; `export_theme.py`; Pyodide version pinned; jsonschema-in-Pyodide verified and recorded; UI library choice recorded | Desktop `check.sh` still green; installer test passes with the `gui` extra; `pip install thrums` without extras installs no Qt; web skeleton builds and its empty tests pass |
| **M1. Core in the browser** | `thrums/bridge.py`; wheel built and loaded by Pyodide in a Web Worker; typed TS bridge client | Bridge contract tests pass in pytest and in Pyodide under Node on all `tests/fixtures`; drawdowns from the web path equal desktop drawdowns; save/load round trip in both directions; reference Android device recorded |
| **M2. Viewer [review]** | Library (import, list, thumbnails, delete), canvas renderer for all quadrants and the ink/color/thread drawdown modes, conventions, themes, pinch-zoom and pan, phone portrait and landscape layouts | Playwright snapshot tests in light and evening themes at phone and tablet sizes; visual comparison against desktop renders of the same fixtures reviewed by a human; perf budgets for open and repaint met |
| **M3. Loom companion [review]** | Pick tracker, step controls, pedal/keyboard mapping, repeat awareness, threading mode, wake lock, saved position | E2E tests for stepping, wraparound, liftplan and treadle drafts, both conventions, position restore; human test at a real loom |
| **M4. Android release [review]** | Offline service worker, manifest, share target, file handlers, update flow, persistent-storage request; decide on Capacitor APK and record; a "Phone and tablet" chapter in the user guide (same site, screenshots generated by a Playwright script like `make_screenshots.py`), checked by the guide's menu-path test | Works in airplane mode after first load; opening a shared `.wif` from another app works; installed app tested on a real Android phone; guide chapter published |
| **M5. Basic editing** | Cell cursor and lens, tap/drag painting, undo/redo, autosave, resize with confirm-before-removal, warnings panel (non-color indicators) | Same command and undo properties as desktop, exercised through the bridge; HARD edits refused with a message; E2E touch editing tests |
| **M6. Color and yarns** | Palette, warp/weft color sequences, yarn library and editor, sett estimate display | Results match desktop for the same fixtures; schema validation of user yarns |
| **M7. Loom setup** | New draft dialog, preset browser, loom editor, change loom with conversion and violation report | Matches desktop behavior on shared tests |
| **M8. iOS [review]** | Safari home-screen app tested; known iOS limits documented (no vibration, storage eviction rules); optional Capacitor iOS build | E2E tests on WebKit profile; human test on a real iPhone |
| **Later** | Transforms, analysis, blocks, quantities, loom cards and image export, fabric simulation on mobile; tablet-first layout polish; deciding the long-term desktop front end (section 12) | |

---

## 12. Open questions

- Capacitor wrap for Android (and distribution channel: sideload, F-Droid, Play), decided at M4.
- UI library: plain TypeScript or Preact, decided at M0.
- Long term: keep two front ends (Qt desktop, web mobile), or let the web app become the single interface for phones, tablets and laptops (installable on desktop too). Revisit after M7, when the web app covers most editing.
- File sync between devices beyond share and cloud folders.

---

## 13. Additions to CLAUDE.md

Add under "Rules" when phase 2 starts:
- Mobile work follows `MOBILE-SPEC.md`; stages are named M0, M1, ... Each stage gets a short-lived branch from `main` (`mobile-mN-name`) and merges back only after approval (section 0).
- Users install releases, not `main`. Never push a `desktop-v*` tag without approval.
- Shared Python code (`core/`, `io/`, `app/`, `bridge.py`, `convention.py`) must never import Qt; the Qt-blocked import test enforces it.
- Any change to shared Python code must pass both `scripts/check.sh` and `scripts/check-web.sh`.
- Never change the `.thrums` format for the web app alone; format changes follow `SPEC.md` section 9 (versioned, migrated, tested both ways).
- Colors and fonts in `web/` come only from the generated `theme.json`.
