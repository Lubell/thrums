"""Native ``.thrums`` JSON format (SPEC section 9), version 5.

Version 2 adds ``yarns`` (the yarns used, copied in so the file stands alone)
and ``cloth`` (sett, picks per cm, structure). Version 3 adds ``drawing`` (draw
cloth mode), version 4 ``quantities`` (the quantity plan), version 5 three optional
fields on each yarn (``link``, ``put_up``, ``weight_class``; yarn schema 2). Older files
are migrated one version at a time.

Grids are stored as lists of 1-based indices per row. Palette indices in
``warp_colors`` and ``weft_colors`` are 0-based, as in the SPEC example.

Saving (SPEC 14.2) is atomic, keeps the previous file as ``NAME.thrums.bak``,
and refuses to overwrite a file written by a newer format version. Loading
migrates older versions forward through ``MIGRATIONS``, one version at a time,
and rejects newer versions with a clear error.

``version`` is the major version: only a change older readers cannot follow raises it.
Additive changes (new optional fields) raise ``minor_version`` instead (absent means 0),
and a file with a newer minor version still opens: what this version does not know is
left out, with a note (DECISIONS 2026-12-18, file formats).
"""

from __future__ import annotations

import copy
import json
import os
import re
import shutil
import tempfile
from collections.abc import Callable, Mapping, Sequence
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
    PutUp,
    PutUpUnit,
    QuantityPlan,
    ShedType,
)
from thrums.core.schema import known_only
from thrums.core.sett import Structure
from thrums.core.yarn import (
    YARN_SCHEMA,
    YARN_SCHEMA_ID,
    YARN_SCHEMA_VERSION,
    Yarn,
    YarnFileError,
    yarn_to_dict,
    yarns_from_document,
)
from thrums.io.base import DraftFormatError, NewerVersionError, SaveRefusedError

__all__ = [
    "CURRENT_MINOR_VERSION",
    "CURRENT_VERSION",
    "EXTENSION",
    "MIGRATIONS",
    "DraftFormatError",
    "NativeFormat",
    "NewerVersionError",
    "SaveRefusedError",
    "atomic_write_bytes",
    "atomic_write_text",
    "backup_path",
    "draft_and_notes_from_dict",
    "draft_from_dict",
    "draft_to_dict",
    "dumps",
    "file_version",
    "load",
    "load_with_notes",
    "loads",
    "loads_with_notes",
    "migrate",
    "migrate_1_to_2",
    "migrate_2_to_3",
    "migrate_3_to_4",
    "plan_to_dict",
    "save",
]

FORMAT_NAME = "thrums"
CURRENT_VERSION = 5
CURRENT_MINOR_VERSION = 0  # written only when above 0, so 5.0 files are plain version 5
EXTENSION = ".thrums"
BACKUP_SUFFIX = ".bak"

Migration = Callable[[dict[str, Any]], dict[str, Any]]


def migrate_1_to_2(data: dict[str, Any]) -> dict[str, Any]:
    """Version 1 has no yarns or cloth settings. Palette links to yarns could not
    point anywhere in version 1, so they are cleared."""
    out = dict(data)
    out["version"] = 2
    out["yarns"] = {}
    out["cloth"] = {"sett_epcm": None, "ppcm": None, "structure": None}
    palette = out.get("palette")
    if isinstance(palette, list):
        out["palette"] = [
            {**item, "yarn_id": None} if isinstance(item, dict) else item for item in palette
        ]
    return out


def migrate_2_to_3(data: dict[str, Any]) -> dict[str, Any]:
    """Version 2 has no draw cloth mode: the draft is in the thread editor."""
    out = dict(data)
    out["version"] = 3
    out["drawing"] = None
    return out


def migrate_3_to_4(data: dict[str, Any]) -> dict[str, Any]:
    """Version 3 has no quantity plan: it gets the starting plan."""
    out = dict(data)
    out["version"] = 4
    out["quantities"] = plan_to_dict(QuantityPlan())
    return out


def migrate_4_to_5(data: dict[str, Any]) -> dict[str, Any]:
    """Version 4 yarns have no link, put-up or weight class. The new fields are optional,
    so the yarns stay as they are."""
    out = dict(data)
    out["version"] = 5
    return out


# MIGRATIONS[n] turns a version n document into a version n + 1 document (and
# sets "version" to n + 1).
MIGRATIONS: dict[int, Migration] = {
    1: migrate_1_to_2,
    2: migrate_2_to_3,
    3: migrate_3_to_4,
    4: migrate_4_to_5,
}


def plan_to_dict(plan: QuantityPlan) -> dict[str, Any]:
    return {
        "finished_length_cm": plan.finished_length_cm,
        "pieces": plan.pieces,
        "extra_per_piece_cm": plan.extra_per_piece_cm,
        "loom_waste_cm": plan.loom_waste_cm,
        "warp_allowance_pct": plan.warp_allowance_pct,
        "weft_takeup_pct": plan.weft_takeup_pct,
        "put_ups": {
            yarn_id: {"amount": p.amount, "unit": p.unit.value}
            for yarn_id, p in sorted(plan.put_ups.items())
        },
        "measured_on_loom_cm": plan.measured_on_loom_cm,
        "measured_off_loom_cm": plan.measured_off_loom_cm,
        "measured_finished_cm": plan.measured_finished_cm,
    }


def _plan(data: Any, yarns: Mapping[str, Any]) -> QuantityPlan:
    if not isinstance(data, dict):
        raise DraftFormatError("'quantities' must be an object")
    where = "quantities"

    def number(key: str, default: float | None) -> float | None:
        return _number(data[key], f"{where} {key}") if key in data else default

    def required(key: str, default: float) -> float:
        value = number(key, default)
        if value is None:
            raise DraftFormatError(f"{where} {key} must be a number, but it is empty")
        return value

    pieces = data.get("pieces", 1)
    if isinstance(pieces, bool) or not isinstance(pieces, int):
        raise DraftFormatError(f"{where} pieces must be a whole number, got {pieces!r}")
    raw_put_ups = data.get("put_ups", {})
    if not isinstance(raw_put_ups, dict):
        raise DraftFormatError(f"{where} put_ups must be an object")
    put_ups: dict[str, PutUp] = {}
    for yarn_id, item in raw_put_ups.items():
        if yarn_id not in yarns:
            raise DraftFormatError(
                f"{where} has a put-up for the yarn {yarn_id}, which the file does not include"
            )
        if not isinstance(item, dict):
            raise DraftFormatError(f"{where} put-up of {yarn_id} must be an object")
        amount = _number(item.get("amount"), f"{where} put-up amount of {yarn_id}")
        if amount is None:
            raise DraftFormatError(f"{where} put-up of {yarn_id} needs an amount")
        put_ups[yarn_id] = PutUp(
            amount, _enum(PutUpUnit, item.get("unit"), f"{where} put-up unit of {yarn_id}")
        )
    defaults = QuantityPlan()
    plan = QuantityPlan(
        finished_length_cm=number("finished_length_cm", None),
        pieces=pieces,
        extra_per_piece_cm=required("extra_per_piece_cm", defaults.extra_per_piece_cm),
        loom_waste_cm=required("loom_waste_cm", defaults.loom_waste_cm),
        warp_allowance_pct=required("warp_allowance_pct", defaults.warp_allowance_pct),
        weft_takeup_pct=required("weft_takeup_pct", defaults.weft_takeup_pct),
        put_ups=put_ups,
        measured_on_loom_cm=number("measured_on_loom_cm", None),
        measured_off_loom_cm=number("measured_off_loom_cm", None),
        measured_finished_cm=number("measured_finished_cm", None),
    )
    problems = plan.problems()
    if problems:
        raise DraftFormatError(f"{where}: {problems[0]}")
    return plan


def _require(data: Mapping[str, Any], key: str, where: str = "file") -> Any:
    if key not in data:
        raise DraftFormatError(f"{where} is missing the '{key}' field")
    return data[key]


def _int(value: Any, what: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise DraftFormatError(f"{what} must be a whole number, got {value!r}")
    return value


def _text(value: Any, what: str, *, optional: bool = False) -> Any:
    if value is None and optional:
        return None
    if not isinstance(value, str):
        raise DraftFormatError(f"{what} must be text, got {value!r}")
    return value


def _number(value: Any, what: str) -> float | None:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise DraftFormatError(f"{what} must be a number, got {value!r}")
    return float(value)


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
    if heddles is not None and not isinstance(heddles, list):
        raise DraftFormatError("loom heddles_per_shaft must be a list of whole numbers")
    try:
        return LoomProfile(
            name=_text(data.get("name", ""), "loom name"),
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
            weaving_width_cm=_number(data.get("weaving_width_cm"), "loom weaving_width_cm"),
            heddles_per_shaft=(
                None
                if heddles is None
                else tuple(_int(h, "loom heddles_per_shaft entry") for h in heddles)
            ),
            preset_id=_text(data.get("preset_id"), "loom preset_id", optional=True),
        )
    except DraftFormatError:
        raise
    except (TypeError, ValueError) as exc:
        raise DraftFormatError(f"invalid loom: {exc}") from None


def _grid(
    rows: Any,
    num_rows: int,
    num_cols: int,
    name: str,
    row_word: str,
    col_word: str,
    limit: str,
    owner: str = "the loom",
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
                    f"but {owner} has {num_cols} {limit}"
                )
            grid[r, idx - 1] = True
    return grid


def _colors(values: Any, length: int, name: str, palette_size: int) -> np.ndarray[Any, Any]:
    if not isinstance(values, list) or len(values) != length:
        raise DraftFormatError(f"'{name}' must give a palette color for each of {length} threads")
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
                _int(c["r"], "red"),
                _int(c["g"], "green"),
                _int(c["b"], "blue"),
                _text(c.get("name"), "name", optional=True),
            )
            entries.append(
                PaletteEntry(color, _text(item.get("yarn_id"), "yarn_id", optional=True))
            )
        except DraftFormatError as exc:
            raise DraftFormatError(f"palette color {i}: {exc}") from None
        except (KeyError, TypeError, ValueError) as exc:
            raise DraftFormatError(f"palette color {i} is invalid ({exc})") from None
    return entries


def _yarns(data: Any, newer: bool = False) -> dict[str, Yarn]:
    """The draft's yarns. From a newer minor version (``newer``), yarn fields this
    version does not know are left out instead of refused."""
    if not isinstance(data, dict):
        raise DraftFormatError("'yarns' must be an object")
    document = {"schema": YARN_SCHEMA_ID, "schema_version": YARN_SCHEMA_VERSION}
    out: dict[str, Yarn] = {}
    for key, value in data.items():
        where = f"yarn {key}"
        if newer:
            value, _ = known_only(value, YARN_SCHEMA, "yarn")
        try:
            (yarn,) = yarns_from_document(document | {"yarns": [value]}, where)
        except YarnFileError as exc:
            # Errors from the one-yarn wrapper read "yarns.1.fiber"; name the yarn instead.
            raise DraftFormatError(
                str(exc).replace("yarns.1.", "").replace("yarns.1:", "")
            ) from None
        if key != yarn.id:
            raise DraftFormatError(f"{where} has the id {yarn.id}")
        out[key] = yarn
    return out


def _cloth(data: Any) -> tuple[float | None, float | None, Structure | None]:
    if data is None:
        return None, None, None
    if not isinstance(data, dict):
        raise DraftFormatError("'cloth' must be an object")
    sett = _number(data.get("sett_epcm"), "cloth sett_epcm")
    ppcm = _number(data.get("ppcm"), "cloth ppcm")
    for value, what in ((sett, "sett_epcm"), (ppcm, "ppcm")):
        if value is not None and not value > 0:
            raise DraftFormatError(f"cloth {what} must be greater than 0, got {value:g}")
    raw = data.get("structure")
    structure = None if raw is None else _enum(Structure, raw, "cloth structure")
    return sett, ppcm, structure


def _version(data: Any) -> int:
    """The format version of a parsed document, after checking it is a Thrums draft."""
    if not isinstance(data, dict):
        raise DraftFormatError("the file is not a Thrums draft")
    if data.get("format") != FORMAT_NAME:
        raise DraftFormatError('this is not a Thrums draft (missing "format": "thrums")')
    if "version" not in data:
        raise DraftFormatError("the file has no 'version' field")
    version = _int(data["version"], "the file version")
    if version > CURRENT_VERSION:
        raise NewerVersionError(
            "this draft was written by a newer version of Thrums, and this version "
            "cannot open it. Update Thrums to open it.",
            version,
        )
    if version < 1:
        raise DraftFormatError(f"unsupported file version {version}; versions start at 1")
    return version


def migrate(data: Any) -> dict[str, Any]:
    """Bring a parsed document up to ``CURRENT_VERSION``. The input is not modified."""
    version = _version(data)
    out: dict[str, Any] = copy.deepcopy(data)
    while version < CURRENT_VERSION:
        step = MIGRATIONS.get(version)
        if step is None:
            raise DraftFormatError(f"Thrums cannot open drafts saved in file version {version}")
        out = step(out)
        version += 1
        if out.get("version") != version:
            raise DraftFormatError(f"upgrading to version {version} failed")
    return out


NEWER_MINOR_NOTE = (
    "This draft was saved by a newer version of Thrums. It opened, but some details "
    "this version does not know about were left out. If you save over the file, they "
    "are lost. Update Thrums to keep them."
)


def _minor_version(data: Any) -> int:
    """The minor version of a document of the current major version (absent: 0)."""
    if not isinstance(data, dict) or data.get("version") != CURRENT_VERSION:
        return 0
    if "minor_version" not in data:
        return 0
    minor = _int(data["minor_version"], "the file's minor version")
    if minor < 0:
        raise DraftFormatError(f"the file's minor version must be 0 or more, got {minor}")
    return minor


def draft_from_dict(data: Any) -> Draft:
    """Build a ``Draft`` from parsed JSON of any supported version.

    Raises ``DraftFormatError`` (or its subclass ``NewerVersionError``) on any problem.
    """
    return draft_and_notes_from_dict(data)[0]


def draft_and_notes_from_dict(data: Any) -> tuple[Draft, list[str]]:
    """``draft_from_dict``, with notes for the weaver: a file from a newer minor version
    opens without what this version does not know, and says so."""
    newer = _minor_version(data) > CURRENT_MINOR_VERSION
    notes = [NEWER_MINOR_NOTE] if newer else []
    data = migrate(data)

    loom = _loom_from_dict(_require(data, "loom"))
    ends = _int(_require(data, "num_ends"), "num_ends")
    picks = _int(_require(data, "num_picks"), "num_picks")
    if ends < 0 or picks < 0:
        raise DraftFormatError("the number of ends and picks cannot be negative")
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
    yarns = _yarns(data.get("yarns", {}), newer)
    for i, entry in enumerate(palette):
        if entry.yarn_id is not None and entry.yarn_id not in yarns:
            raise DraftFormatError(
                f"palette color {i + 1} refers to the yarn {entry.yarn_id}, which the file "
                "does not include"
            )
    sett, ppcm, structure = _cloth(data.get("cloth"))
    plan = _plan(data.get("quantities", {}), yarns)
    drawing = None
    if data.get("drawing") is not None:
        drawing = _grid(
            data["drawing"], picks, ends, "drawing", "pick", "end", "ends", owner="the draft"
        )
    meta_data = data.get("meta") or {}
    if not isinstance(meta_data, dict):
        raise DraftFormatError("'meta' must be an object")
    meta = DraftMeta(
        **{k: _text(meta_data.get(k, ""), f"meta {k}") for k in DraftMeta.__dataclass_fields__}
    )

    draft = Draft(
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
        sett_epcm=sett,
        ppcm=ppcm,
        yarns=yarns,
        structure=structure,
        drawing=drawing,
        plan=plan,
    )
    return draft, notes


def loads(text: str) -> Draft:
    """Read a ``.thrums`` draft from its text (for files that are not on disk, such as
    the web app's). Errors say what is wrong without naming a file."""
    return loads_with_notes(text)[0]


def loads_with_notes(text: str) -> tuple[Draft, list[str]]:
    """``loads``, with notes for the weaver (see ``draft_and_notes_from_dict``)."""
    if not text.strip():
        raise DraftFormatError("the file is empty")
    try:
        data = json.loads(text)
    except RecursionError:
        raise DraftFormatError("the file is damaged and cannot be read") from None
    except json.JSONDecodeError as exc:
        raise DraftFormatError(
            f"the file is damaged and cannot be read (line {exc.lineno}, column {exc.colno})"
        ) from None
    return draft_and_notes_from_dict(data)


def load(path: Path) -> Draft:
    """Read a ``.thrums`` file. Errors name the file and the problem."""
    return load_with_notes(path)[0]


def load_with_notes(path: Path) -> tuple[Draft, list[str]]:
    """``load``, with notes for the weaver (see ``draft_and_notes_from_dict``)."""
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        raise DraftFormatError(f"{path}: file not found") from None
    except OSError as exc:
        raise DraftFormatError(f"{path}: cannot read file ({exc.strerror})") from None
    except UnicodeDecodeError:
        raise DraftFormatError(f"{path}: not a text file") from None
    try:
        return loads_with_notes(text)
    except NewerVersionError as exc:
        raise NewerVersionError(f"{path}: {exc}", exc.version) from None
    except DraftFormatError as exc:
        raise DraftFormatError(f"{path}: {exc}") from None


def file_version(path: Path) -> int | None:
    """The format version written in an existing Thrums file, or None if it has none.

    Never raises for unreadable or non-Thrums files; they simply have no version.
    """
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, ValueError, RecursionError):
        return None
    if not isinstance(data, dict) or data.get("format") != FORMAT_NAME:
        return None
    version = data.get("version")
    if isinstance(version, bool) or not isinstance(version, int):
        return None
    return version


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
    """The on-disk (current version) form of ``draft``."""
    treadle = draft.control_mode is ControlMode.TREADLE
    return {
        "format": FORMAT_NAME,
        "version": CURRENT_VERSION,
        **({"minor_version": CURRENT_MINOR_VERSION} if CURRENT_MINOR_VERSION else {}),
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
        "yarns": {yarn_id: yarn_to_dict(y) for yarn_id, y in sorted(draft.yarns.items())},
        "cloth": {
            "sett_epcm": draft.sett_epcm,
            "ppcm": draft.ppcm,
            "structure": draft.structure.value if draft.structure else None,
        },
        # Draw cloth mode: per pick, the 1-based ends where the warp is on top.
        "drawing": None if draft.drawing is None else indices_to_rows(draft.drawing),
        "quantities": plan_to_dict(draft.plan),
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


def _new_file_mode() -> int:
    """The permissions a newly created file would get under the current umask."""
    umask = os.umask(0)
    os.umask(umask)
    return 0o666 & ~umask


def _fsync_dir(folder: Path) -> None:
    """Make a rename durable. Not every platform can open a folder; that is fine."""
    try:
        fd = os.open(folder, os.O_RDONLY)
    except OSError:
        return
    try:
        os.fsync(fd)
    except OSError:
        pass
    finally:
        os.close(fd)


def _mode_of(path: Path) -> int:
    """``path``'s permission bits, or the umask default if it does not exist yet."""
    try:
        return path.stat().st_mode & 0o7777
    except FileNotFoundError:
        return _new_file_mode()


def _atomic_replace(path: Path, write: Callable[[int], None], mode: int) -> None:
    """Create a temp file next to ``path``, let ``write`` fill it, fsync, then replace.

    The new file gets permission bits ``mode``. On any failure the temp file is
    removed and ``path`` is untouched.
    """
    fd, tmp = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    try:
        if hasattr(os, "fchmod"):  # not on Windows
            os.fchmod(fd, mode)
        write(fd)
        os.fsync(fd)
        os.close(fd)
        fd = -1
        os.replace(tmp, path)
    except BaseException:
        if fd >= 0:
            os.close(fd)
        Path(tmp).unlink(missing_ok=True)
        raise
    _fsync_dir(path.parent)


def atomic_write_text(path: Path, text: str) -> None:
    """Write via a temp file in the same folder, fsync, then replace (SPEC 14.2)."""
    atomic_write_bytes(path, text.encode("utf-8"))


def atomic_write_bytes(path: Path, data: bytes) -> None:
    """Like ``atomic_write_text``, for binary files such as rendered images."""

    def write(fd: int) -> None:
        view = memoryview(data)
        while view:
            view = view[os.write(fd, view) :]

    target = _target(Path(path))
    _atomic_replace(target, write, _mode_of(target))


def _target(path: Path) -> Path:
    """Follow a symlink so saving replaces the file it points to, not the link."""
    return Path(os.path.realpath(path)) if path.is_symlink() else path


def backup_path(path: Path) -> Path:
    """Where the previous version of ``path`` is kept: ``NAME.thrums.bak``."""
    return path.with_name(path.name + BACKUP_SUFFIX)


def _write_backup(path: Path) -> None:
    def write(fd: int) -> None:
        with path.open("rb") as src:
            dst = os.fdopen(os.dup(fd), "wb")
            with dst:
                shutil.copyfileobj(src, dst)

    _atomic_replace(backup_path(path), write, _mode_of(path))  # same permissions as the original


def save(draft: Draft, path: Path, *, backup: bool = True) -> None:
    """Save ``draft`` to ``path`` (SPEC 14.2).

    - Refuses (``SaveRefusedError``) to overwrite a file written by a newer
      format version; the user should save to a new file instead.
    - Unless ``backup`` is False, copies the existing file to ``NAME.thrums.bak``
      first (replacing any older backup).
    - Writes atomically, so a failure at any point leaves the existing file intact.
    """
    path = _target(Path(path))
    text = dumps(draft)  # fail before touching the disk
    if path.exists():
        version = file_version(path)
        if version is not None and version > CURRENT_VERSION:
            raise SaveRefusedError(
                f"{path} was written by a newer version of Thrums (file version {version}). "
                "Saving over it would lose what that version added. Save to a new file instead."
            )
        if backup and path.is_file():
            _write_backup(path)
    atomic_write_text(path, text)


class NativeFormat:
    """The ``.thrums`` format as a ``DraftFormat``."""

    name = "Thrums draft"
    extensions: tuple[str, ...] = (EXTENSION,)

    def load(self, path: Path) -> Draft:
        return load(path)

    def save(self, draft: Draft, path: Path) -> None:
        save(draft, path)
