"""Native ``.thrums`` JSON format (SPEC section 9).

Stages 1 and 2 provide reading and an atomic ``save`` for version 1 (the CLI
needs both). Stage 4 adds ``.bak`` copies, newer-version protection, version
migration, and the ``DraftFormat`` interface.

Grids are stored as lists of 1-based indices per row. Palette indices in
``warp_colors`` and ``weft_colors`` are 0-based, as in the SPEC example.
"""

from __future__ import annotations

import json
import os
import re
import tempfile
from collections.abc import Mapping, Sequence
from enum import Enum
from pathlib import Path
from typing import Any

import numpy as np

from thrums.core.loom import LoomProfile, LoomType
from thrums.core.model import (
    BoolGrid,
    Color,
    ControlMode,
    Draft,
    DraftMeta,
    PaletteEntry,
    ShedType,
)

FORMAT_NAME = "thrums"
CURRENT_VERSION = 1
EXTENSION = ".thrums"


class DraftFormatError(ValueError):
    """A draft file could not be read. The message is meant for the user."""


def _require(data: Mapping[str, Any], key: str, where: str = "file") -> Any:
    if key not in data:
        raise DraftFormatError(f"{where} is missing the '{key}' field")
    return data[key]


def _int(value: Any, what: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise DraftFormatError(f"{what} must be a whole number, got {value!r}")
    return value


def _enum[E: Enum](cls: type[E], value: Any, what: str) -> E:
    try:
        return cls(value)
    except ValueError:
        options = ", ".join(m.value for m in cls)
        raise DraftFormatError(f"{what} must be one of {options}, got {value!r}") from None


def _loom_from_dict(data: Any) -> LoomProfile:
    if not isinstance(data, dict):
        raise DraftFormatError("'loom' must be an object")
    heddles = data.get("heddles_per_shaft")
    try:
        return LoomProfile(
            name=str(data.get("name", "")),
            loom_type=_enum(LoomType, _require(data, "loom_type", "loom"), "loom type"),
            num_shafts=_int(_require(data, "num_shafts", "loom"), "loom num_shafts"),
            num_treadles=(
                None
                if data.get("num_treadles") is None
                else _int(data["num_treadles"], "loom num_treadles")
            ),
            control_mode=_enum(
                ControlMode, _require(data, "control_mode", "loom"), "loom control mode"
            ),
            shed_type=_enum(ShedType, _require(data, "shed_type", "loom"), "loom shed type"),
            max_treadles_per_pick=_int(
                data.get("max_treadles_per_pick", 1), "loom max_treadles_per_pick"
            ),
            max_dobby_bars=(
                None
                if data.get("max_dobby_bars") is None
                else _int(data["max_dobby_bars"], "loom max_dobby_bars")
            ),
            weaving_width_cm=(
                None if data.get("weaving_width_cm") is None else float(data["weaving_width_cm"])
            ),
            heddles_per_shaft=None if heddles is None else tuple(int(h) for h in heddles),
            preset_id=data.get("preset_id"),
        )
    except DraftFormatError:
        raise
    except (TypeError, ValueError) as exc:
        raise DraftFormatError(f"invalid loom: {exc}") from None


def _grid(
    rows: Any, num_rows: int, num_cols: int, name: str, row_word: str, col_word: str, limit: str
) -> BoolGrid:
    """Decode a list of 1-based index lists into a bool grid."""
    if not isinstance(rows, list):
        raise DraftFormatError(f"'{name}' must be a list of rows")
    if len(rows) != num_rows:
        raise DraftFormatError(f"'{name}' has {len(rows)} rows, expected {num_rows}")
    grid = np.zeros((num_rows, num_cols), dtype=np.bool_)
    for r, row in enumerate(rows):
        if not isinstance(row, list):
            raise DraftFormatError(f"{name} {row_word} {r + 1} must be a list")
        for value in row:
            idx = _int(value, f"{name} {row_word} {r + 1} entry")
            if not 1 <= idx <= num_cols:
                raise DraftFormatError(
                    f"{name} {row_word} {r + 1} refers to {col_word} {idx}, "
                    f"but the loom has {num_cols} {limit}"
                )
            grid[r, idx - 1] = True
    return grid


def _colors(values: Any, length: int, name: str, palette_size: int) -> np.ndarray[Any, Any]:
    if not isinstance(values, list) or len(values) != length:
        raise DraftFormatError(f"'{name}' must be a list of {length} palette indices")
    out = np.zeros(length, dtype=np.intp)
    for i, value in enumerate(values):
        idx = _int(value, f"{name} entry {i + 1}")
        if not 0 <= idx < palette_size:
            raise DraftFormatError(
                f"{name} entry {i + 1} refers to palette color {idx}, "
                f"but the palette has {palette_size} colors (numbered from 0)"
            )
        out[i] = idx
    return out


def _palette(data: Any) -> list[PaletteEntry]:
    if not isinstance(data, list) or not data:
        raise DraftFormatError("'palette' must be a non-empty list")
    entries = []
    for i, item in enumerate(data):
        try:
            c = item["color"]
            color = Color(
                _int(c["r"], "red"), _int(c["g"], "green"), _int(c["b"], "blue"), c.get("name")
            )
            entries.append(PaletteEntry(color, item.get("yarn_id")))
        except DraftFormatError as exc:
            raise DraftFormatError(f"palette color {i}: {exc}") from None
        except (KeyError, TypeError, ValueError) as exc:
            raise DraftFormatError(f"palette color {i} is invalid ({exc})") from None
    return entries


def draft_from_dict(data: Any) -> Draft:
    """Build a ``Draft`` from parsed JSON, raising ``DraftFormatError`` on any problem."""
    if not isinstance(data, dict):
        raise DraftFormatError("the file does not contain a JSON object")
    if data.get("format") != FORMAT_NAME:
        raise DraftFormatError('this is not a Thrums draft (missing "format": "thrums")')
    version = data.get("version")
    if version != CURRENT_VERSION:
        raise DraftFormatError(
            f"unsupported file version {version!r}; this version of Thrums reads version "
            f"{CURRENT_VERSION}"
        )

    loom = _loom_from_dict(_require(data, "loom"))
    ends = _int(_require(data, "num_ends"), "num_ends")
    picks = _int(_require(data, "num_picks"), "num_picks")
    if ends < 0 or picks < 0:
        raise DraftFormatError("num_ends and num_picks must not be negative")
    shafts = loom.num_shafts

    threading = _grid(data.get("threading"), ends, shafts, "threading", "end", "shaft", "shafts")
    if loom.control_mode is ControlMode.TREADLE:
        treadles = loom.num_treadles or 0
        tieup = _grid(data.get("tieup"), treadles, shafts, "tieup", "treadle", "shaft", "shafts")
        treadling = _grid(
            data.get("treadling"), picks, treadles, "treadling", "pick", "treadle", "treadles"
        )
        liftplan = np.zeros((0, shafts), dtype=np.bool_)
    else:
        tieup = np.zeros((0, shafts), dtype=np.bool_)
        treadling = np.zeros((picks, 0), dtype=np.bool_)
        liftplan = _grid(data.get("liftplan"), picks, shafts, "liftplan", "pick", "shaft", "shafts")

    palette = _palette(_require(data, "palette"))
    meta_data = data.get("meta") or {}
    if not isinstance(meta_data, dict):
        raise DraftFormatError("'meta' must be an object")
    meta = DraftMeta(**{k: str(meta_data.get(k, "")) for k in DraftMeta.__dataclass_fields__})

    return Draft(
        meta=meta,
        loom=loom,
        num_ends=ends,
        num_picks=picks,
        threading=threading,
        tieup=tieup,
        treadling=treadling,
        liftplan=liftplan,
        palette=palette,
        warp_colors=_colors(data.get("warp_colors"), ends, "warp_colors", len(palette)),
        weft_colors=_colors(data.get("weft_colors"), picks, "weft_colors", len(palette)),
    )


def load(path: Path) -> Draft:
    """Read a ``.thrums`` file. Errors name the file and the problem."""
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        raise DraftFormatError(f"{path}: file not found") from None
    except OSError as exc:
        raise DraftFormatError(f"{path}: cannot read file ({exc.strerror})") from None
    except UnicodeDecodeError:
        raise DraftFormatError(f"{path}: not a text file") from None
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise DraftFormatError(
            f"{path}: not valid JSON (line {exc.lineno}, column {exc.colno}: {exc.msg})"
        ) from None
    try:
        return draft_from_dict(data)
    except DraftFormatError as exc:
        raise DraftFormatError(f"{path}: {exc}") from None


def indices_to_rows(grid: BoolGrid) -> list[list[int]]:
    """Encode a bool grid as 1-based index lists (the on-disk form)."""
    return [[int(i) + 1 for i in np.flatnonzero(row)] for row in grid]


def rows_from_sequence(rows: Sequence[Sequence[int]], num_cols: int) -> BoolGrid:
    """Decode 1-based index lists without file-level validation (for tests and tools)."""
    grid = np.zeros((len(rows), num_cols), dtype=np.bool_)
    for r, row in enumerate(rows):
        for idx in row:
            grid[r, idx - 1] = True
    return grid


def loom_to_dict(loom: LoomProfile) -> dict[str, Any]:
    return {
        "name": loom.name,
        "loom_type": loom.loom_type.value,
        "num_shafts": loom.num_shafts,
        "num_treadles": loom.num_treadles,
        "control_mode": loom.control_mode.value,
        "shed_type": loom.shed_type.value,
        "max_treadles_per_pick": loom.max_treadles_per_pick,
        "max_dobby_bars": loom.max_dobby_bars,
        "weaving_width_cm": loom.weaving_width_cm,
        "heddles_per_shaft": (
            None if loom.heddles_per_shaft is None else list(loom.heddles_per_shaft)
        ),
        "preset_id": loom.preset_id,
    }


def draft_to_dict(draft: Draft) -> dict[str, Any]:
    """The on-disk (version 1) form of ``draft``."""
    treadle = draft.control_mode is ControlMode.TREADLE
    return {
        "format": FORMAT_NAME,
        "version": CURRENT_VERSION,
        "meta": {k: getattr(draft.meta, k) for k in DraftMeta.__dataclass_fields__},
        "loom": loom_to_dict(draft.loom),
        "num_ends": draft.num_ends,
        "num_picks": draft.num_picks,
        "threading": indices_to_rows(draft.threading),
        "tieup": indices_to_rows(draft.tieup) if treadle else None,
        "treadling": indices_to_rows(draft.treadling) if treadle else None,
        "liftplan": None if treadle else indices_to_rows(draft.liftplan),
        "palette": [
            {
                "color": {"r": e.color.r, "g": e.color.g, "b": e.color.b, "name": e.color.name},
                "yarn_id": e.yarn_id,
            }
            for e in draft.palette
        ],
        "warp_colors": [int(c) for c in draft.warp_colors],
        "weft_colors": [int(c) for c in draft.weft_colors],
    }


def dumps(draft: Draft) -> str:
    """Pretty-printed JSON with each grid row on one line, for readable diffs."""
    text = json.dumps(draft_to_dict(draft), indent=2, ensure_ascii=False)
    # Collapse the innermost index lists ("[\n  1,\n  2\n]") onto one line.
    return (
        re.sub(
            r"\[\s*((?:-?\d+\s*,\s*)*-?\d+)?\s*\]",
            lambda m: (
                "[" + ", ".join(x.strip() for x in (m.group(1) or "").split(",") if x.strip()) + "]"
            ),
            text,
        )
        + "\n"
    )


def atomic_write_text(path: Path, text: str) -> None:
    """Write via a temp file in the same folder, fsync, then replace (SPEC 14.2)."""
    path = Path(path)
    fd, tmp = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(text)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def save(draft: Draft, path: Path) -> None:
    atomic_write_text(Path(path), dumps(draft))
