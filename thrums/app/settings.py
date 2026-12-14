"""User settings in ``$XDG_CONFIG_HOME/thrums/settings.json`` (SPEC 14.3).

Versioned and validated field by field: a missing, damaged, or wrongly typed
value falls back to its default (with a warning) instead of stopping the app.
Settings are preferences only; nothing here changes a draft file.
"""

from __future__ import annotations

import dataclasses
import json
import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from thrums.convention import DEFAULT as DEFAULT_CONVENTION
from thrums.convention import Convention
from thrums.core.model import ShedType
from thrums.io.native import atomic_write_text
from thrums.paths import config_dir

log = logging.getLogger(__name__)

SETTINGS_VERSION = 1
THEMES = ("light", "dark")
DRAWDOWN_MODES = ("ink", "color", "thread", "fabric")
# 24 px cells by default: a comfortable click target and 16 px grid numbers
# (DECISIONS 2026-12-14). Saved zoom levels are kept.
MIN_CELL, MAX_CELL, DEFAULT_CELL = 4, 64, 24
MAX_RECENT = 10
UNITS = ("metric", "imperial")
DEFAULT_SETT_MARGIN = 0.20  # sett_far_from_estimate (DECISIONS 2026-12-09)
# View > Text Size: how much larger all interface text is than normal (DECISIONS
# 2026-12-14, persona fixes). The draft's own zoom is separate.
TEXT_SIZES = {"normal": 1.0, "large": 1.25, "larger": 1.5}
MAX_FLOAT_LIMIT = 999  # long_float: no default limit (DECISIONS 2026-12-10)


@dataclass
class Settings:
    theme: str = "light"
    convention: Convention = DEFAULT_CONVENTION
    drawdown: str = "ink"
    grain: bool = True
    cell: int = DEFAULT_CELL  # zoom: logical pixels per cell
    strong_every: int = 4
    sidebar: bool = True
    recent: list[str] = field(default_factory=list)
    show_warnings: bool = True  # soft-warning highlights on the canvas
    last_loom: str | None = None  # preset id last chosen in the New Draft dialog
    units: str = "metric"  # how sett, picks and width are shown
    sett_margin: float = (
        DEFAULT_SETT_MARGIN  # warn when sett is further than this from the estimate
    )
    float_limit: int | None = None  # longest float allowed, in threads; None: no check
    float_wrap: bool = False  # floats continue across the edges (the draft is one repeat)
    text_size: str = "normal"  # a key of TEXT_SIZES

    @property
    def text_scale(self) -> float:
        return TEXT_SIZES.get(self.text_size, 1.0)

    def add_recent(self, path: Path) -> None:
        text = str(path)
        self.recent = [text, *(p for p in self.recent if p != text)][:MAX_RECENT]


def settings_path() -> Path:
    return config_dir() / "settings.json"


def to_dict(s: Settings) -> dict[str, Any]:
    c = s.convention
    return {
        "version": SETTINGS_VERSION,
        "theme": s.theme,
        "convention": {
            "threading_above": c.threading_above,
            "end1_right": c.end1_right,
            "picks_top_down": c.picks_top_down,
            "filled_means": c.filled_means.value,
        },
        "drawdown": s.drawdown,
        "grain": s.grain,
        "cell": s.cell,
        "strong_every": s.strong_every,
        "sidebar": s.sidebar,
        "recent": list(s.recent),
        "show_warnings": s.show_warnings,
        "last_loom": s.last_loom,
        "units": s.units,
        "sett_margin": s.sett_margin,
        "float_limit": s.float_limit,
        "float_wrap": s.float_wrap,
        "text_size": s.text_size,
    }


def from_dict(data: object) -> tuple[Settings, list[str]]:
    """Settings from parsed JSON, and a warning for every value that was not usable."""
    s = Settings()
    warnings: list[str] = []
    if not isinstance(data, dict):
        return s, ["the settings file does not hold a JSON object; using defaults"]

    def take(key: str, ok: Any, default: Any) -> Any:
        if key not in data:
            return default
        value = data[key]
        if ok(value):
            return value
        warnings.append(f"setting {key!r} has an unusable value {value!r}; using {default!r}")
        return default

    def is_bool(v: object) -> bool:
        return isinstance(v, bool)

    def int_in(lo: int, hi: int) -> Any:
        return lambda v: isinstance(v, int) and not isinstance(v, bool) and lo <= v <= hi

    s.theme = take("theme", lambda v: v in THEMES, s.theme)
    s.drawdown = take("drawdown", lambda v: v in DRAWDOWN_MODES, s.drawdown)
    s.grain = take("grain", is_bool, s.grain)
    s.cell = take("cell", int_in(MIN_CELL, MAX_CELL), s.cell)
    s.strong_every = take("strong_every", int_in(2, 16), s.strong_every)
    s.sidebar = take("sidebar", is_bool, s.sidebar)
    recent = take(
        "recent", lambda v: isinstance(v, list) and all(isinstance(p, str) for p in v), []
    )
    s.recent = list(recent)[:MAX_RECENT]
    s.show_warnings = take("show_warnings", is_bool, s.show_warnings)
    s.last_loom = take("last_loom", lambda v: v is None or isinstance(v, str), s.last_loom)
    s.units = take("units", lambda v: v in UNITS, s.units)
    s.sett_margin = take(
        "sett_margin",
        lambda v: isinstance(v, (int, float)) and not isinstance(v, bool) and 0.01 <= v <= 1,
        s.sett_margin,
    )
    s.float_limit = take(
        "float_limit", lambda v: v is None or int_in(1, MAX_FLOAT_LIMIT)(v), s.float_limit
    )
    s.float_wrap = take("float_wrap", is_bool, s.float_wrap)
    s.text_size = take("text_size", lambda v: v in TEXT_SIZES, s.text_size)
    s.convention = _convention(data.get("convention"), warnings)
    return s, warnings


def _convention(value: object, warnings: list[str]) -> Convention:
    if value is None:
        return DEFAULT_CONVENTION
    flags = ("threading_above", "end1_right", "picks_top_down")
    if (
        isinstance(value, dict)
        and all(isinstance(value.get(k), bool) for k in flags)
        and value.get("filled_means") in {t.value for t in ShedType}
    ):
        return Convention(
            threading_above=value["threading_above"],
            end1_right=value["end1_right"],
            picks_top_down=value["picks_top_down"],
            filled_means=ShedType(value["filled_means"]),
        )
    warnings.append("The saved drafting layout could not be read, so the American layout is used.")
    return DEFAULT_CONVENTION


def load(path: Path | None = None) -> Settings:
    """Read settings; never raises. Problems are logged and replaced by defaults."""
    path = path or settings_path()
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return Settings()
    except (OSError, UnicodeDecodeError) as exc:
        log.warning("could not read %s (%s); using default settings", path, exc)
        return Settings()
    try:
        data = json.loads(text)
    except (json.JSONDecodeError, RecursionError) as exc:
        log.warning("%s is damaged (%s); using default settings", path, exc)
        return Settings()
    settings, warnings = from_dict(data)
    for w in warnings:
        log.warning("%s: %s", path, w)
    return settings


def save(settings: Settings, path: Path | None = None) -> None:
    path = path or settings_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    atomic_write_text(path, json.dumps(to_dict(settings), indent=2) + "\n")


def replace(settings: Settings, **changes: Any) -> Settings:
    return dataclasses.replace(settings, **changes)
