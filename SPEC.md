# Weaving Draft Editor: Project Specification

Name: **Thrums** (the leftover warp ends on a loom). Python package, CLI command, and file extension: `thrums`.

This document is the build spec for Claude Code. Read it fully before starting. Work one stage at a time (see "Build stages"), and do not start a stage until the previous stage's tests pass.

---

## 1. Purpose and scope

A desktop application for designing handweaving drafts: threading, tie-up, treadling or liftplan, and the resulting drawdown, constrained by the user's actual loom and informed by the yarns they plan to use.

### Goals (v1)
- Edit drafts on a four-quadrant grid (threading, tie-up, treadling/liftplan, drawdown).
- Live drawdown computation, in black/white and color.
- Loom profiles that set the control mode (treadling vs liftplan) and constrain the draft (shafts, treadles, etc.), up to 64 shafts.
- A library of loom presets, including named manufacturer models, that users can extend and share.
- A yarn library with standard weaving count systems, grist calculation, and sett estimation.
- Undo/redo for every edit.
- Native save/load (JSON).
- A warm, craft-like visual design (see section 10). It must not look like a spreadsheet or a paint program.

### Non-goals (v1, but design for them)
- WIF import/export (planned; the I/O interface must accommodate it).
- PNG/SVG/PDF export, printable loom cards.
- Online yarn lookup (Ravelry API); see section 7.6.
- Warp and weft quantity calculations (depend on the yarn model; planned).
- Fabric simulation, block substitution, network drafting.
- Jacquard and rigid heddle looms.
- Platforms other than Linux (avoid Linux-only code where it costs nothing).

---

## 2. Tech stack

| Concern | Choice |
|---|---|
| Language | Python 3.12+ |
| GUI | PySide6 (Qt Widgets) with a custom-painted draft canvas (`QPainter`) |
| Numerics | NumPy (boolean matrices for all draft grids) |
| Packaging/env | `uv`, `pyproject.toml` |
| Tests | `pytest`, `pytest-qt` (GUI), `hypothesis` (property tests, dev only), snapshot image tests for rendering |
| Logging | stdlib `logging`, rotating file in `$XDG_STATE_HOME/thrums/logs/` |
| Lint/types | `ruff` (lint + format), `mypy --strict` on `core/` and `app/` |
| Fonts | Bundled OFL fonts in `resources/fonts/` (see section 10) |
| Icons | Bundled SVG set (Phosphor, "light" or "regular" weight), recolored at runtime from theme |

---

## 3. Architecture

```
thrums/
  core/            pure Python + NumPy, no Qt imports
    model.py       Draft, Palette, enums
    loom.py        LoomProfile, LoomType, preset loading
    yarn.py        Yarn, count systems, grist conversion      (stage 9)
    sett.py        sett estimation                            (stage 9)
    units.py       metric/imperial conversion helpers
    drawdown.py    drawdown computation
    validate.py    constraint rules, Violation
    convert.py     treadling <-> liftplan
    analysis.py    float lengths, repeat detection            (stage 10)
    transforms.py  repeat, mirror, invert, etc.               (stage 10)
  io/
    base.py        DraftFormat interface
    native.py      JSON format, with version migration
    (wif.py)       later
  app/
    document.py    Document: draft + undo stack + dirty state + change signals
    commands.py    Command classes
    library.py     user loom and yarn libraries on disk
  ui/
    theme.py       all colors, fonts, spacing, cell styles
    canvas.py      DraftCanvas (custom QPainter widget)
    render.py      offscreen rendering (shared by canvas and snapshot tests)
    main_window.py
    panels/        palette, loom, yarns, warnings
    dialogs/       loom setup, loom preset browser, yarn editor, new draft
  cli.py           headless commands
resources/
  fonts/ icons/ textures/
  presets/looms/   one JSON file per loom preset
  yarns/           built-in yarn library (JSON)
  schemas/         JSON Schemas for loom presets and yarns
tests/
  core/ io/ app/ ui/ fixtures/
```

**Rules**
- `core/` must never import Qt. `app/` may use Qt signals only through a thin adapter, or plain callbacks, so it can be tested without a display.
- All mutations of a `Draft` go through `Command` objects via `Document.execute()`.
- `ui/render.py` contains all grid drawing logic as functions of (draft, theme, viewport) so the canvas and snapshot tests share one code path.
- No network access anywhere in v1.

---

## 4. Data model (`core/model.py`)

Indexing: **0-based internally, 1-based in the UI and CLI output**.

Units: **metric internally** (cm, ends per cm, meters per kg). The UI displays metric or imperial according to a user setting (default: metric), converting via `core/units.py`.

```python
class ShedType(Enum): RISING, SINKING
class ControlMode(Enum): TREADLE, LIFTPLAN

@dataclass
class Color:
    r: int; g: int; b: int
    name: str | None = None

@dataclass
class PaletteEntry:
    color: Color
    yarn_id: str | None = None      # links to a Yarn in draft.yarns (stage 9)

@dataclass
class Draft:
    meta: DraftMeta                 # title, author, notes, created, modified
    loom: LoomProfile
    num_ends: int                   # warp threads (columns)
    num_picks: int                  # weft passes (rows)

    threading: np.ndarray           # bool, shape (num_ends, num_shafts)
    tieup: np.ndarray               # bool, shape (num_treadles, num_shafts)   TREADLE mode
    treadling: np.ndarray           # bool, shape (num_picks, num_treadles)    TREADLE mode
    liftplan: np.ndarray            # bool, shape (num_picks, num_shafts)      LIFTPLAN mode

    palette: list[PaletteEntry]
    warp_colors: np.ndarray         # int palette index, shape (num_ends,)
    weft_colors: np.ndarray         # int palette index, shape (num_picks,)

    # cloth parameters (stage 9; optional until then)
    yarns: dict[str, Yarn]          # yarns used in this draft, copied in from the library
    sett_epcm: float | None         # warp ends per cm
    ppcm: float | None              # weft picks per cm
```

Notes
- A threading row normally has one `True` (one shaft per end), but multiple shafts per end and empty ends must be representable.
- In TREADLE mode, `liftplan` is derived and not stored as the source of truth. In LIFTPLAN mode, `tieup` and `treadling` are unused (may be empty arrays).
- Resizing (ends, picks, shafts, treadles) is done by dedicated functions that preserve existing data where it fits.
- `Draft.new(loom, num_ends, num_picks)` creates an empty draft.
- Yarns are **copied** into the draft (not referenced by library id only), so a draft file stays self-contained if the user's library changes.

---

## 5. Drawdown (`core/drawdown.py`)

```python
def lifted_shafts(draft) -> np.ndarray:          # bool (num_picks, num_shafts)
    if draft.loom.control_mode is LIFTPLAN:
        lifted = draft.liftplan
    else:
        lifted = (draft.treadling.astype(int) @ draft.tieup.astype(int)) > 0
    if draft.loom.shed_type is SINKING:
        lifted = ~lifted
    return lifted

def compute_drawdown(draft) -> np.ndarray:       # bool (num_picks, num_ends), True = warp on top
    return (lifted_shafts(draft).astype(int) @ draft.threading.T.astype(int)) > 0

def color_drawdown(draft, dd) -> np.ndarray:     # int palette index (num_picks, num_ends)
    return np.where(dd, draft.warp_colors[None, :], draft.weft_colors[:, None])
```

Ends with no shaft are always down (weft on top), which falls out of the formula.

### Reference fixtures (must be in tests)

Plain weave, 2 shafts, rising shed: threading `1,2,1,2`; tie-up T1→S1, T2→S2; treadling `1,2`.
```
pick 1: X.X.
pick 2: .X.X
```

2/2 twill, 4 shafts, straight draw `1,2,3,4`; tie-up T1:{1,2} T2:{2,3} T3:{3,4} T4:{4,1}; treadling `1,2,3,4`.
```
pick 1: XX..
pick 2: .XX.
pick 3: ..XX
pick 4: X..X
```

Also add: point twill (threading `1,2,3,4,3,2`), the same 2/2 twill in LIFTPLAN mode (identical drawdown), and the same twill on a SINKING shed (inverted drawdown). Store fixtures as small JSON files in `tests/fixtures/` with expected ASCII drawdowns.

---

## 6. Loom profiles, presets, and constraints

### 6.1 `core/loom.py`

```python
class LoomType(Enum):
    FLOOR_JACK, FLOOR_COUNTERBALANCE, FLOOR_COUNTERMARCH,
    TABLE, DOBBY_MECHANICAL, DOBBY_COMPUTER, CUSTOM

@dataclass(frozen=True)
class LoomProfile:
    name: str                             # "My Glimåkra", or a preset's display name
    loom_type: LoomType
    num_shafts: int                       # 2..64
    num_treadles: int | None              # None for liftplan looms
    control_mode: ControlMode             # derived from loom_type; free choice for CUSTOM
    shed_type: ShedType
    max_treadles_per_pick: int = 1        # 2 allowed (two feet)
    max_dobby_bars: int | None = None     # DOBBY_MECHANICAL only
    weaving_width_cm: float | None = None
    heddles_per_shaft: tuple[int, ...] | None = None
    preset_id: str | None = None          # which preset this was created from, if any
```

Default mapping:

| LoomType | control_mode | shed_type |
|---|---|---|
| FLOOR_JACK | TREADLE | RISING |
| FLOOR_COUNTERBALANCE | TREADLE | RISING (by convention) |
| FLOOR_COUNTERMARCH | TREADLE | RISING |
| TABLE | LIFTPLAN | RISING |
| DOBBY_MECHANICAL | LIFTPLAN | RISING |
| DOBBY_COMPUTER | LIFTPLAN | RISING |
| CUSTOM | user choice | user choice |

### 6.2 Loom preset library

No public machine-readable loom database exists, so Thrums maintains its own as plain JSON files, one per loom, designed to be easy for users to contribute to.

**Locations**
- Built-in: `resources/presets/looms/*.json`
- User: `$XDG_CONFIG_HOME/thrums/looms/*.json` (default `~/.config/thrums/looms/`)
- User presets override built-ins with the same `id`.

**Preset file schema** (validated against `resources/schemas/loom-preset.schema.json`)

```json
{
  "schema": "thrums-loom-preset",
  "schema_version": 1,
  "id": "example-co/standard-8s-10t-100",
  "display_name": "Example Co Standard, 8 shafts, 100 cm",
  "manufacturer": "Example Co",
  "model": "Standard",
  "loom_type": "FLOOR_COUNTERMARCH",
  "shed_type": "RISING",
  "num_shafts": 8,
  "num_treadles": 10,
  "max_treadles_per_pick": 2,
  "max_dobby_bars": null,
  "weaving_width_cm": 100,
  "heddles_per_shaft": null,
  "variants": [
    {"suffix": "120 cm", "weaving_width_cm": 120},
    {"suffix": "4 shafts", "num_shafts": 4, "num_treadles": 6}
  ],
  "upgradable_to": {"num_shafts": [12, 16]},
  "source_url": "https://...",
  "verified": false,
  "contributed_by": "",
  "notes": "",
  "discontinued": false
}
```

- `variants` expand into separate selectable presets (one model often comes in several widths and shaft counts). A variant overrides only the fields it names.
- `upgradable_to` is informational (shown in the preset browser).
- `id` format: `manufacturer-slug/model-slug[-details]`, lowercase, stable once published.

**Content**
- Generic presets (always present, `manufacturer: "Generic"`): 4-shaft jack (6 treadles), 4-shaft counterbalance (6 treadles), 8-shaft countermarch (10 treadles), 8-shaft table loom, 16-shaft mechanical dobby (40 bars), 24-shaft computer dobby, 32-shaft computer dobby.
- Named models: start with common Scandinavian and North American makers (Glimåkra, Toika, Louet, Schacht, Ashford, Leclerc, AVL, and others as data allows).
- **Data integrity rule for Claude Code: never invent loom specifications.** Only add a named-model preset with values taken from a cited manufacturer or dealer source (`source_url`), and set `verified: false` unless a human has confirmed it. If specs cannot be sourced, leave the model out. It is fine for stage 2 to ship with generic presets plus a small number of sourced models, or generic presets only.

**Contributing**
- `thrums loom export NAME` writes a user's loom profile as a preset file ready to share.
- `thrums loom validate FILE` checks a preset against the schema.
- A `CONTRIBUTING-LOOMS.md` explains how to submit presets (pull request with source link).

### 6.3 `core/validate.py`

```python
class Severity(Enum): HARD, SOFT

@dataclass
class Violation:
    rule: str                 # stable id, e.g. "treadles_per_pick"
    severity: Severity
    location: Location        # quadrant + indices, used for UI highlighting
    message: str              # plain-language, 1-based indices
```

Rules (each one tested individually):

| Rule id | Severity | Condition |
|---|---|---|
| `shaft_out_of_range` | HARD | threading/liftplan uses a shaft ≥ `num_shafts` |
| `treadle_out_of_range` | HARD | treadling uses a treadle ≥ `num_treadles` |
| `treadles_per_pick` | HARD | more treadles pressed on one pick than `max_treadles_per_pick` |
| `unbalanced_shed` | SOFT | counterbalance loom: lifted count differs strongly from half the shafts (threshold configurable) |
| `dobby_bars_exceeded` | SOFT | mechanical dobby: distinct lift rows in the treadling repeat exceed `max_dobby_bars` |
| `width_exceeded` | SOFT | `num_ends / sett_epcm` > `weaving_width_cm` (only when both are known) |
| `heddles_exceeded` | SOFT | ends on a shaft > heddles available on it |
| `end_never_interlaces` | SOFT | an end is up on every pick or down on every pick |
| `pick_no_interlace` | SOFT | a pick lifts no shafts or all shafts |
| `sett_far_from_estimate` | SOFT | sett differs from the yarn-based estimate for the structure by more than a configurable margin (stage 9) |
| `unused_shaft`, `unused_treadle` | SOFT | informational |

Behavior
- The editor **refuses** any edit that would introduce a HARD violation, and briefly tells the user why (status bar / toast).
- SOFT violations are shown in a warnings panel and as subtle highlights on the canvas.

### 6.4 `core/convert.py`

```python
def to_liftplan(draft) -> Draft                         # always lossless
def to_treadling(draft, loom) -> tuple[Draft, list[Violation]]
    # Build a tie-up with one treadle per distinct lift row (in order of first use).
    # If distinct rows exceed loom.num_treadles, return HARD violations, never drop data silently.
def change_loom(draft, new_loom) -> tuple[Draft, list[Violation]]
    # Converts control mode if needed and reports anything that no longer fits.
```

---

## 7. Yarns and sett (stage 9)

### 7.1 Yarn model (`core/yarn.py`)

```python
class CountSystem(Enum):
    COTTON      # Ne: number of 840 yd hanks per lb.   8/2 cotton = 8 * 840 / 2 = 3360 yd/lb
    LINEN       # lea: number of 300 yd leas per lb.    16/2 linen = 16 * 300 / 2 = 2400 yd/lb
    WORSTED     # number of 560 yd hanks per lb
    METRIC      # Nm: km per kg (singles count / ply). Nm 20/2 = 10 000 m/kg
    TEX         # g per 1000 m (direct system: bigger = thicker); total tex = singles tex * ply
    DENIER      # g per 9000 m (direct system)
    DIRECT      # user gives length per weight directly (m/100 g, yd/lb, m/kg)

@dataclass(frozen=True)
class YarnCount:
    system: CountSystem
    singles: float              # e.g. 8 in "8/2"; for DIRECT, the length/weight value
    ply: int = 1
    direct_unit: str | None = None   # for DIRECT: "m_per_100g" | "yd_per_lb" | "m_per_kg"

    def meters_per_kg(self) -> float     # the canonical grist used everywhere else
    def yards_per_lb(self) -> float
    def label(self) -> str               # "8/2 cotton", "Nm 16/2", "tex 30x2"

class Fiber(Enum): COTTON, LINEN, WOOL, SILK, HEMP, ALPACA, BAMBOO_VISCOSE, SYNTHETIC, BLEND, OTHER

@dataclass(frozen=True)
class Yarn:
    id: str                       # stable slug, e.g. "generic/cotton-8-2-unmercerized"
    name: str                     # "8/2 unmercerized cotton"
    brand: str | None
    fiber: Fiber
    fiber_detail: str | None      # "70% wool, 30% silk"
    count: YarnCount | None
    wpi: float | None             # measured wraps per inch (user-entered; display also as per cm)
    colors: tuple[Color, ...]     # available or chosen colors
    suggested_sett_epcm: tuple[float, float, float] | None   # (open, balanced, dense) if known
    mercerized: bool | None
    notes: str
    source: str | None            # where the data came from (label, supplier chart URL, user)
```

Rules
- Grist conversions must be exact arithmetic on the definitions above; test each system against hand-computed values (the two examples in the enum comments are required test cases).
- Count notation parsing: `"8/2"` with a system, `"Nm 16/2"`, `"tex 30x2"`, `"3360 ypp"`, `"420 m/100g"`. Parsing is lenient but must never guess the system when it is ambiguous (ask the caller).

### 7.2 Sett estimation (`core/sett.py`)

```python
class Structure(Enum): PLAIN, TWILL, SATIN, LACE, BASKET, OTHER

def estimate_sett(yarn: Yarn, structure: Structure) -> SettEstimate | None
    # Priority:
    # 1. yarn.suggested_sett_epcm, if present (supplier data): use it directly
    # 2. WPI rules of thumb:
    #       plain weave: WPI / 2
    #       twill:       WPI * 2 / 3
    #       others:      documented factors, clearly labeled as rough
    # 3. otherwise None (do not estimate from grist alone in v1)

@dataclass
class SettEstimate:
    epcm: float
    epi: float
    basis: str        # "supplier chart", "WPI rule of thumb (plain weave = WPI / 2)"
    note: str         # always reminds the user to sample
```

- A grist-based estimate (Ashenhurst-style yarn diameter formulas) is a possible later addition; constants vary by fiber and must be sourced before use.
- Every estimate shown in the UI states its basis and recommends sampling.
- `Structure` may be set on the draft by the user; auto-detecting structure from the drawdown is out of scope.

### 7.3 Yarn library

**Locations**
- Built-in: `resources/yarns/builtin.json`
- User: `$XDG_CONFIG_HOME/thrums/yarns/*.json`
- User entries override built-ins with the same `id`.

**Built-in content**: generic, brand-neutral entries for common weaving yarns, defined by count system so grist is computed rather than copied. Examples: 8/2 cotton (unmercerized), 10/2 pearl cotton, 5/2 pearl cotton, 3/2 pearl cotton, 8/4 cotton (carpet warp), 16/2 linen, 20/2 linen, 8/1 linen, Nm 20/2 wool, Nm 6/1 wool, 2/18 worsted, 20/2 silk. WPI and suggested setts are filled in **only** where sourced (with `source` set); otherwise left `null`. Same integrity rule as looms: never invent figures.

Schema: `resources/schemas/yarn.schema.json`, versioned like loom presets.

### 7.4 Draft integration

- Palette entries can be linked to a yarn (`PaletteEntry.yarn_id`); choosing a yarn offers its colors.
- Draft info panel shows sett, picks per cm, width in reed (`num_ends / sett_epcm`), and the sett estimate for the chosen warp yarn and structure.
- Mixed warps (different yarns in one warp) are allowed; sett estimates use the dominant warp yarn and say so.

### 7.5 UI

- **Yarns panel** (sidebar): yarns in this draft, with color chips drawn as small skeins.
- **Yarn library browser** (dialog): search and filter by fiber, count system, grist range; "Add to draft" copies the yarn in.
- **Yarn editor** (dialog): count entry with live grist in both m/kg and yd/lb, WPI field with a short "how to measure" help text, colors, notes.

### 7.6 Later: online lookup

Ravelry has the largest community yarn database and a public API (requires a Ravelry developer account; read-only basic auth is enough for lookup). It is knitting-oriented, so weaving count systems and setts are often missing. Plan:
- Optional, off by default; users supply their own credentials (stored via the system keyring, never in plain files).
- Lookup results are converted to `Yarn` entries in the user library, marked `source: "Ravelry"`, and only on explicit user action.
- Do not bundle any Ravelry data with Thrums. Check the current API terms before implementing.
- Implement behind an interface (`YarnSource`) so other sources (supplier catalogs) can be added.

---

## 8. Commands and undo (`app/`)

```python
class Command(Protocol):
    label: str                          # shown in Edit menu: "Undo Toggle threading"
    def apply(self, draft: Draft) -> None
    def revert(self, draft: Draft) -> None
    def merge(self, other: "Command") -> bool   # optional: coalesce drag-painting into one undo step

class Document:
    draft: Draft
    path: Path | None
    dirty: bool
    def execute(self, cmd: Command) -> list[Violation]   # validates first, rejects HARD
    def undo(self) / redo(self)
    def drawdown(self) -> np.ndarray                     # cached, invalidated on change
    # change notification via plain callbacks: on_changed(region)
```

Initial command set: `SetCell(quadrant, row, col, value)`, `PaintCells(quadrant, cells, value)` (merges during a drag), `SetThreadingShaft(end, shaft)` (replaces the end's shaft, the common case), `ResizeDraft`, `SetWarpColor`, `SetWeftColor`, `EditPalette`, `ChangeLoom`, `EditMeta`. Stage 9 adds `AddYarn`, `RemoveYarn`, `LinkPaletteYarn`, `SetSett`, `SetPpcm`, `SetStructure`.

---

## 9. Native file format (`io/native.py`)

Extension `.thrums` (JSON, UTF-8, pretty-printed for diffability).

```json
{
  "format": "thrums",
  "version": 2,
  "meta": {"title": "", "author": "", "notes": "", "created": "", "modified": ""},
  "loom": { ...LoomProfile fields... },
  "num_ends": 0, "num_picks": 0,
  "threading": [[1], [2], [3], [4]],
  "tieup":     [[1,2], [2,3], [3,4], [4,1]],
  "treadling": [[1], [2], [3], [4]],
  "liftplan":  null,
  "palette": [{"color": {"r":0,"g":0,"b":0,"name":"Indigo"}, "yarn_id": "generic/cotton-8-2-unmercerized"}],
  "warp_colors": [0,0,0,0],
  "weft_colors": [1,1,1,1],
  "yarns": { "generic/cotton-8-2-unmercerized": { ...Yarn fields... } },
  "cloth": {"sett_epcm": 8.0, "ppcm": 8.0, "structure": "TWILL"}
}
```

- Grids are stored as lists of 1-based indices per row (sparse and human-readable), not as boolean matrices.
- Version 1 (stage 4) has no `yarns` or `cloth`. Version 2 (stage 9) adds them. Loaders migrate older versions forward through explicit, tested migration functions (`migrate_1_to_2`, ...). Unknown future versions are rejected with a clear error.
- `DraftFormat` interface: `extensions`, `load(path) -> Draft`, `save(draft, path)`. WIF will be added later as another implementation (WIF has its own yarn and sett fields; map them onto this model).

---

## 10. Visual design: warm and craft-like

The look should feel like a well-made drafting notebook on a weaver's bench: paper, ink, and yarn. Not a spreadsheet, not MS Paint, not a generic dark IDE.

### Things to avoid (explicitly)
- Uniform 1 px mid-gray grid lines on pure white.
- Saturated primary colors, default Qt gray chrome, default Fusion/Windows widget look.
- Beveled buttons, heavy toolbars full of tiny icons, dense menus as the main interface.
- Pure black cells on pure white.

### Palette (light theme, default)
| Token | Use | Value (starting point) |
|---|---|---|
| `paper` | canvas background | `#F4EDE1` (unbleached linen) |
| `paper_shade` | panels, sidebars | `#EAE0D0` |
| `ink` | filled cells, primary text | `#2F2A26` (warm near-black, iron-gall brown) |
| `ink_soft` | secondary text | `#6B5F55` |
| `rule_fine` | minor grid lines | `#D8CCBA` |
| `rule_strong` | every 4th or 8th line (configurable) | `#B9A88F` |
| `accent` | selection, focus, active tool | `#3E5C76` (indigo) |
| `accent_warm` | highlights, hover | `#B5653A` (madder/rust) |
| `warn` | SOFT violation highlight | `#C9A227` (weld/ochre) at low alpha |
| `error` | rejected-edit flash | `#9E3B2F` |

Dark theme ("evening"): a deep walnut background (`#2A241F`), cream ink (`#EDE3D2`), same accents slightly lightened. Both themes live in `ui/theme.py` as data; no colors are hard-coded elsewhere.

### Typography
- UI text: **IBM Plex Sans** (or Source Sans 3).
- Headings, draft title, dialog titles: **Fraunces** or **Source Serif 4** (a warm serif with character).
- Grid numerals (shaft/treadle numbers, counts): **IBM Plex Mono**.
- All bundled under OFL in `resources/fonts/`; load via `QFontDatabase` at startup.

### Grid rendering (`ui/render.py`)
- Paper background with an optional, very subtle paper-grain texture (tileable PNG, ~3 to 5% opacity, toggle in settings).
- Fine rules in `rule_fine`; stronger rules every N cells in `rule_strong`. No outer border box; quadrants are separated by generous gutters, not lines.
- **Cell styles** (user setting, per quadrant):
  - `ink`: filled square inset by ~12% of the cell, slightly rounded corners (radius ~15% of cell), as if inked by hand.
  - `dot`: centered filled circle.
  - `numeral`: shaft number in the cell (common in Scandinavian threading notation).
  - `mark`: a short diagonal stroke.
- **Drawdown modes**:
  - `ink`: black/white interlacement using `ink` on `paper`.
  - `color`: warp/weft colors from the palette, cells abutting with no grid lines at higher zooms (reads like cloth), hairline rules only when zoomed in.
  - `thread` (stage 8+): each cell drawn as a short thread segment with soft shading along its axis (vertical for warp, horizontal for weft), giving an over/under woven impression.
- Warp color row above the threading and weft color column beside the treadling, drawn as soft yarn-like swatches.
- Antialiasing on; integer-aligned rules to stay crisp at all zoom levels; HiDPI aware.
- Quadrant orientation configurable (tie-up top-right by default; support threading-below layouts).

### Chrome and layout
- Main window: large canvas center; a slim left rail of tools (draw, erase, select, fill, eyedropper), with large, well-spaced icons; a right sidebar with collapsible sections (Loom, Palette, Yarns, Warnings, Draft info).
- Panels use `paper_shade`, rounded corners (6 to 8 px), generous padding, no visible frame lines.
- Palette and yarn swatches are drawn as small skeins or rounded yarn chips rather than flat squares.
- Status bar shows: cursor position as "End 12, Pick 30", current loom name, and draft size.
- One global QSS stylesheet generated from `theme.py`; Fusion style as the base so nothing inherits system theming unexpectedly.
- Motion: minimal and calm (short fades for toasts, smooth zoom). No bounces.

Acceptance check for the look: a screenshot of the main window should not be mistakable for a spreadsheet at a glance. Stage 5 produces reference renders for review before stage 6 builds on them.

---

## 11. CLI (`thrums` entry point)

```
thrums show FILE [--mode ink|ascii]        # ASCII drawdown + quadrants to stdout
thrums validate FILE                        # print violations, exit 1 if any HARD
thrums convert FILE --to liftplan|treadling --loom PRESET_ID_OR_FILE -o OUT
thrums loom list [--manufacturer M] [--shafts N]     # from stage 2
thrums loom show PRESET_ID
thrums loom validate FILE
thrums loom export NAME -o FILE
thrums render FILE -o OUT.png [--theme light|dark]   # from stage 5
thrums gui [FILE]                                    # from stage 6
thrums yarn list [--fiber F]                         # from stage 9
thrums yarn grist "8/2" --system cotton              # prints m/kg and yd/lb
thrums yarn sett YARN_ID --structure plain|twill     # prints estimate and its basis
```

---

## 12. Build stages

Each stage ends with: all tests green, `ruff` clean, `mypy` clean for typed packages, and a short note in `CHANGELOG.md`. Stop at the end of each stage and summarize what was built before continuing.

Each stage also includes the safeguards mapped to it in section 14.4. Stages marked **[review]** end with a human checkpoint: stop and wait for explicit approval before starting the next stage.

| Stage | Deliverable | Acceptance |
|---|---|---|
| **0. Skeleton** | `pyproject.toml`, package layout, `uv` env, ruff/mypy/pytest config, `scripts/check.sh` running all three | `scripts/check.sh` passes on an empty test |
| **1. Core model + drawdown** | `model.py`, `drawdown.py`, `units.py`, resize helpers, `thrums show` with ASCII output | All fixtures in section 5 pass; property test: LIFTPLAN derived from TREADLE gives identical drawdown |
| **2. Looms + presets + validation + conversion** | `loom.py`, preset schema and loader (built-in + user dirs, variants, overrides), generic presets, `validate.py`, `convert.py`, `thrums validate`, `thrums convert`, `thrums loom ...`, `CONTRIBUTING-LOOMS.md` | One test per rule (violating and non-violating case); treadling→liftplan→treadling round trip; over-capacity conversion reports HARD violations; every bundled preset passes schema validation; variant expansion and user override tested; any named-model preset has a `source_url` |
| **3. Document + commands** | `document.py`, `commands.py` | Every command: apply then revert restores exact state; HARD-violating commands are rejected and leave state unchanged; drag merge produces one undo step |
| **4. Native format (v1)** | `io/base.py`, `io/native.py` | Save/load round trip equals original for all fixtures; malformed and future-version files give clear errors |
| **5. Theme + offscreen render [review]** | `theme.py`, `render.py`, fonts/icons bundled, `thrums render` | Snapshot tests (reference PNGs under `tests/ui/snapshots/`, small tolerance); reference renders of twill fixture in light and dark themes for human review |
| **6. GUI shell + canvas [review]** | `main_window.py`, `canvas.py`: view, zoom, pan, click and drag to edit via commands, undo/redo shortcuts, open/save | pytest-qt: clicking a threading cell updates drawdown; drag paints and undoes in one step; save/open works |
| **7. Loom setup + live constraints** | New-draft dialog with loom choice, loom preset browser (filter by maker, type, shafts), loom editor dialog, warnings panel, canvas highlights, rejected-edit feedback | pytest-qt: choosing a preset creates a matching profile; switching to a smaller loom reports violations; HARD edit is refused with message |
| **8. Color** | Palette panel, warp/weft color sequences, `color` and `thread` drawdown modes | Unit tests for color drawdown; snapshot tests for color modes |
| **9. Yarns + sett [review]** | `yarn.py`, `sett.py`, count parsing, built-in yarn library and schema, user yarn library, yarn commands, file format v2 with `migrate_1_to_2`, yarns panel, library browser, yarn editor, draft info (sett, width in reed), `width_exceeded` and `sett_far_from_estimate` rules active, `thrums yarn ...` | Grist conversion tests for every count system (including 8/2 cotton = 3360 yd/lb and 16/2 linen = 2400 yd/lb); parser tests incl. ambiguous input; sett estimate tests for each priority path; v1 files load and migrate; yarn library entries pass schema validation; GUI tests for adding a yarn and seeing the estimate |
| **10. Analysis + transforms** | Float length analysis (with optional wraparound), repeat detection, transforms: repeat, mirror, invert tie-up, treadle as drawn in, insert/delete ranges | Unit tests per transform and per analysis function; all transforms undoable |
| **Later** | WIF import/export; PNG/SVG/PDF export; printable loom cards; warp/weft quantity calculator (lengths, weights, cones needed, from yarns and sett); online yarn lookup via Ravelry (section 7.6); grist-based sett estimation; fabric simulation; block drafting | |

---

## 13. Conventions for Claude Code

- Keep `core/` small, pure, and fully typed. Prefer NumPy vectorized operations over Python loops in drawdown and analysis.
- Write tests with or before the code in each stage; fixtures go in `tests/fixtures/`.
- GUI tests must run headless (`QT_QPA_PLATFORM=offscreen`).
- User-facing text uses American English and 1-based numbering ("End 1", "Shaft 4").
- Do not add dependencies beyond section 2 without asking.
- **Never invent reference data** (loom specs, yarn WPI, supplier setts). Data in presets and libraries must be computed from definitions or carry a source; when unsure, leave the field `null`.
- If something in this spec is ambiguous or seems wrong once implementation starts, stop and ask rather than guessing.
- Record every settled question or approved deviation from this spec in `DECISIONS.md` (dated). Treat entries there as binding; do not reverse one without asking.
- Do not use em dashes in user-facing strings or docs.

---

## 14. Safeguards

### 14.1 Build process

**Repo files**
- `CLAUDE.md`: short standing instructions for Claude Code (read every session). Points to this spec, `DECISIONS.md`, and the current stage.
- `DECISIONS.md`: dated log of decisions and approved deviations. Newest at the bottom.
- `CHANGELOG.md`: one entry per completed stage.
- `docs/SYSTEM-DEPENDENCIES.md`: distro packages needed to run the GUI (Qt 6.5+ on X11 needs `libxcb-cursor0` or the distro equivalent; list Debian/Ubuntu and Fedora/Arch names).

**Git**
- `main` holds only completed, approved stages.
- One branch per stage: `stage-N-short-name`. Commit at each green checkpoint with a descriptive message.
- At stage completion: merge to `main` after approval, tag `stage-N-done`.
- Never rewrite history on `main`; never commit generated files, local config, or credentials.

**Environment**
- Commit `uv.lock`. Pin `requires-python` and a PySide6 minor version range.
- `scripts/check.sh` is the single gate: ruff, mypy, pytest (with `QT_QPA_PLATFORM=offscreen`). A stage is not done until it passes from a clean checkout.
- Optional `pre-commit` config running `ruff` (dev dependency only).

**Property tests (Hypothesis)**

Generate random drafts within loom limits and random command sequences. Required properties:
- `compute_drawdown(draft) == compute_drawdown(to_liftplan(draft))` for TREADLE drafts.
- Executing any random sequence of valid commands, then undoing all of them, restores the original draft exactly; redoing all restores the final state.
- `load(save(draft)) == draft` for all generated drafts and every supported file version.
- No command ever leaves the draft with a HARD violation.

Keep Hypothesis example counts modest by default, with a `--hypothesis-profile=thorough` option for longer runs.

**Snapshot test stability**
- Render snapshots with bundled fonts only, at a fixed device pixel ratio (1.0 and 2.0) and fixed size.
- Compare with a small per-pixel tolerance and a maximum differing-pixel fraction.
- Snapshots change only via an explicit command (`pytest --update-snapshots`), never automatically on failure. A changed snapshot is called out in the stage summary.

**Performance budgets** (tests marked `perf`, run by `check.sh`, thresholds adjustable in one place)

| Operation | Budget |
|---|---|
| `compute_drawdown`, 64 shafts, 2000 ends x 2000 picks | < 50 ms |
| `validate`, same draft | < 100 ms |
| Canvas repaint after a single-cell edit (incremental) | < 16 ms |
| Open a 2000 x 2000 draft from disk to first paint | < 1 s |

**Human checkpoints**: stages 5, 6, and 9 (marked **[review]** in section 12).

### 14.2 Protecting the user's work

**Saving**
- Atomic save: write to a temp file in the same directory, `fsync`, then `os.replace` over the target.
- Before overwriting, keep the previous version as `NAME.thrums.bak`.
- Refuse to save over a file written by a newer format version unless the user confirms "Save as" a new file.

**Autosave and recovery**
- Autosave the open document every 60 s (when dirty) to `$XDG_STATE_HOME/thrums/recovery/`.
- On clean close, delete the recovery file. On startup, if recovery files exist, offer to restore, discard, or keep them for later.
- Closing or quitting with unsaved changes always prompts.

**No silent data loss**
- Any operation that would remove content (shrinking ends/picks/shafts/treadles, changing to a smaller loom, converting liftplan to treadling with too few treadles) first shows a summary of exactly what will be removed or what will not fit, and requires confirmation.
- All such operations are undoable.

**Robust loading**
- Corrupt or invalid preset/yarn library files are skipped with a warning listing the file and reason; the app still starts.
- Corrupt draft files show a clear error with the file name and the problem (e.g. "threading row 12 refers to shaft 40, but the loom has 16 shafts"), never a traceback.
- All JSON inputs are validated against their schemas before use.

**Crash handling**
- A global exception hook (`sys.excepthook` and Qt message handler): logs the traceback, writes a recovery copy of the open document, and shows a plain-language dialog with the log path and an option to keep working or quit.
- Logs: rotating, size-capped, in `$XDG_STATE_HOME/thrums/logs/`. No network reporting.

### 14.3 Usability and polish

**Accessibility**
- Violations and states are never signaled by color alone: pair color with an icon, pattern, or outline.
- Text and essential UI elements meet WCAG AA contrast in both themes; add a contrast test over `theme.py` tokens.
- Correct rendering at 100%, 150%, and 200% scaling.
- Every tool and common action has a keyboard shortcut; shortcuts are listed in a help overlay (`?`).
- Keyboard navigation within the canvas (arrow keys move a cell cursor, Space toggles).

**Internationalization readiness**
- All user-facing strings wrapped for Qt translation (`self.tr()` / `QCoreApplication.translate`) from stage 6 on. English is the only shipped language for now.
- Numbers and units formatted through one helper, so locale-specific formatting can be added later.

**Desktop integration** (Linux)
- `.desktop` file, app icon, and a MIME type for `.thrums` files so double-clicking opens the draft.
- Install path for now: `uv tool install`. AppImage or Flatpak later.
- Settings stored in `$XDG_CONFIG_HOME/thrums/settings.json` (versioned, validated, defaults on corruption).

**Licensing**
- Choose a project license at stage 0 (record in `DECISIONS.md`). PySide6 is LGPL, which is compatible with most licenses.
- Bundle license files for fonts (OFL) and icons with the app, under `resources/licenses/`.

**Real-draft validation**
- After stage 6, recreate several known drafts (the user's own woven drafts, published drafts) and compare the drawdowns visually. Add any that reveal a bug as fixtures.

### 14.4 Stage mapping

| Stage | Safeguards introduced |
|---|---|
| 0 | `CLAUDE.md`, `DECISIONS.md`, `CHANGELOG.md`, `docs/SYSTEM-DEPENDENCIES.md`, git branching/tagging, pinned env and `uv.lock`, `check.sh`, Hypothesis configured, license chosen |
| 1 | Property test: treadling vs liftplan equivalence; drawdown perf budget |
| 2 | Schema validation of all bundled presets; corrupt preset files skipped with warning; validate perf budget |
| 3 | Property tests: random command sequences undo/redo exactly; no HARD violations ever |
| 4 | Atomic save, `.bak`, newer-version protection, save/load property test, clear errors for corrupt drafts |
| 5 | Snapshot stability rules, theme contrast test |
| 6 | Autosave and recovery, unsaved-changes prompt, crash handler and logs, `tr()` wrapping, keyboard shortcuts and canvas keyboard navigation, repaint and open-file perf budgets, desktop file and MIME type, real-draft validation afterward |
| 7 | Confirm-before-removal summaries for loom changes and resizing; non-color violation indicators |
| 8 | Color-blind check of default palette and highlights |
| 9 | Schema validation of yarn library; file format migration tests |
| 10 | Transforms that remove content use the confirm-before-removal flow |

---

## 15. Open questions (decide later)

- Default number of strong-rule intervals (4 vs 8), or per-quadrant.
- Whether TREADLE-mode drafts should allow direct liftplan editing (auto-generating tie-up/treadling).
- Which named loom models to prioritize first, and who verifies their specs.
- Sett estimation factors for structures other than plain weave and twill.
- Project license (decide at stage 0).

