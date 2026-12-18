"""The web app's way into Thrums: JSON in, JSON out (MOBILE-SPEC section 4, stage M1).

The web app runs this module in Pyodide, in a Web Worker, and calls it through the typed
TypeScript client in web/src/bridge/. Nothing here imports Qt.

Rules:
- Every function takes and returns plain data: dicts, lists, strings, numbers, booleans,
  None and bytes. Grids cross as flat uint8 buffers (one byte per cell, 1 filled, 0
  empty, row after row) with their shape, not as nested lists.
- Every result is ``{"ok": True, ...}`` or ``{"ok": False, "error": {"code", "message"}}``.
  Messages are plain language, for the weaver; a traceback never crosses.
- Open drafts live here, by id; the web app never holds core state.
- Every change goes through the desktop's commands (app/commands.py) and
  ``Document.execute``, so undo, validation and refusing HARD violations behave as on
  the desktop.
- Indices in commands are the stored 0-based ones (end, pick, shaft, treadle). ``view``
  says which stored index each displayed row and column shows (``layout``), so the web
  app can map a tap back to a cell.
"""

from __future__ import annotations

import dataclasses
import functools
import logging
from collections.abc import Callable
from typing import Any

import numpy as np

from thrums.app.commands import (
    Command,
    PaintCells,
    Region,
    SetCell,
    SetThreadingShaft,
    SetWarpColor,
    SetWeftColor,
)
from thrums.app.document import Document
from thrums.convention import AMERICAN, PRESETS, Convention, ConventionName
from thrums.core.analysis import find_repeat
from thrums.core.loom import load_presets
from thrums.core.model import MAX_THREADS, BoolGrid, ControlMode, Draft, Quadrant, ShedType
from thrums.core.validate import Violation
from thrums.core.yarn import load_yarns, yarn_to_dict
from thrums.io.base import DraftFormatError, NewerVersionError
from thrums.io.native import dumps, loads_with_notes, loom_to_dict
from thrums.io.wif import loads_wif, write_wif
from thrums.resources import BUILTIN_YARNS, LOOM_PRESETS_DIR
from thrums.textview import describe_loom

log = logging.getLogger(__name__)

Result = dict[str, Any]

THRUMS_EXT = ".thrums"
WIF_EXT = ".wif"

_documents: dict[str, Document] = {}
_next_id = 0


class BridgeError(Exception):
    """A request that cannot be done. ``code`` is for the program, ``message`` for people."""

    def __init__(self, message: str, code: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


def _result[**P](fn: Callable[P, Result]) -> Callable[P, Result]:
    """Wrap ``fn``'s answer in the ok envelope, and every failure in a plain error."""

    @functools.wraps(fn)
    def call(*args: P.args, **kwargs: P.kwargs) -> Result:
        try:
            return {"ok": True, **fn(*args, **kwargs)}
        except BridgeError as exc:
            return _error(exc.code, exc.message)
        except NewerVersionError as exc:
            return _error("newer_version", str(exc))
        except DraftFormatError as exc:
            return _error("unreadable", str(exc))
        except Exception:
            log.exception("bridge: %s failed", fn.__name__)
            return _error("internal", "Something went wrong inside Thrums. Nothing was changed.")

    return call


def _error(code: str, message: str) -> Result:
    return {"ok": False, "error": {"code": code, "message": message}}


# ---------------------------------------------------------------- documents


def _document(doc_id: str) -> Document:
    doc = _documents.get(doc_id)
    if doc is None:
        raise BridgeError("That draft is not open any more.", "no_such_draft")
    return doc


def _add(draft: Draft) -> str:
    global _next_id
    _next_id += 1
    doc_id = f"d{_next_id}"
    _documents[doc_id] = Document(draft)
    return doc_id


def _summary(doc_id: str, notes: list[str] | None = None) -> Result:
    doc = _document(doc_id)
    d = doc.draft
    return {
        "doc_id": doc_id,
        "title": d.meta.title,
        "loom": describe_loom(d),
        "num_ends": d.num_ends,
        "num_picks": d.num_picks,
        "num_shafts": d.num_shafts,
        "num_treadles": d.num_treadles,
        "control_mode": d.control_mode.value.lower(),
        "shed_type": d.loom.shed_type.value.lower(),
        "dirty": doc.dirty,
        "can_undo": doc.can_undo,
        "can_redo": doc.can_redo,
        "notes": notes or [],
    }


@_result
def open_bytes(data: bytes, filename: str) -> Result:
    """Open a .thrums or .wif file's contents. Notes say what was not read as-is (WIF),
    or that a newer Thrums saved the draft (a newer minor version)."""
    name = filename.lower()
    notes: list[str] = []
    try:
        if name.endswith(THRUMS_EXT):
            try:
                text = bytes(data).decode("utf-8")
            except UnicodeDecodeError:
                raise DraftFormatError("not a text file") from None
            draft, notes = loads_with_notes(text)
        elif name.endswith(WIF_EXT):
            draft, notes = loads_wif(bytes(data))
        else:
            raise BridgeError(
                f"{filename}: Thrums opens {THRUMS_EXT} and {WIF_EXT} files.", "unknown_type"
            )
    except NewerVersionError as exc:
        raise NewerVersionError(f"{filename}: {exc}", exc.version) from None
    except DraftFormatError as exc:
        raise DraftFormatError(f"{filename}: {exc}") from None
    doc_id = _add(draft)
    return {"doc_id": doc_id, "summary": _summary(doc_id, notes)}


@_result
def new_draft(loom_preset_id: str, num_ends: int, num_picks: int) -> Result:
    """A new, empty draft for a built-in loom preset."""
    preset = load_presets(LOOM_PRESETS_DIR, None).get(loom_preset_id)
    if preset is None:
        raise BridgeError("That loom is not in the list of looms.", "no_such_loom")
    for count, what in ((num_ends, "ends"), (num_picks, "picks")):
        if not isinstance(count, int) or not 1 <= count <= MAX_THREADS:
            raise BridgeError(f"The number of {what} must be 1 to {MAX_THREADS}.", "bad_size")
    doc_id = _add(Draft.new(preset.profile, num_ends, num_picks))
    return {"doc_id": doc_id, "summary": _summary(doc_id)}


@_result
def close(doc_id: str) -> Result:
    _documents.pop(doc_id, None)
    return {}


@_result
def summary(doc_id: str) -> Result:
    return {"summary": _summary(doc_id)}


# ---------------------------------------------------------------- viewing


def _convention(value: str | dict[str, Any]) -> Convention:
    if isinstance(value, str):
        try:
            return PRESETS[ConventionName(value)]
        except (ValueError, KeyError):
            raise BridgeError(
                f"There is no drafting layout called {value}.", "bad_layout"
            ) from None
    try:
        return Convention(
            threading_above=bool(value.get("threading_above", AMERICAN.threading_above)),
            end1_right=bool(value.get("end1_right", AMERICAN.end1_right)),
            picks_top_down=bool(value.get("picks_top_down", AMERICAN.picks_top_down)),
            filled_means=ShedType(str(value.get("filled_means", "rising")).upper()),
        )
    except (AttributeError, ValueError):
        raise BridgeError("That drafting layout is not complete.", "bad_layout") from None


def _grid(grid: BoolGrid) -> Result:
    """A grid as a flat uint8 buffer, row after row, with its shape."""
    rows, cols = grid.shape
    return {"rows": int(rows), "cols": int(cols), "cells": grid.astype(np.uint8).tobytes()}


def _violation(v: Violation) -> Result:
    loc = v.location
    return {
        "rule": v.rule,
        "severity": v.severity.value.lower(),
        "message": v.message,
        "quadrant": loc.quadrant.value.lower() if loc.quadrant else None,
        "rows": list(loc.rows),
        "cols": list(loc.cols),
    }


@_result
def view(doc_id: str, convention: str | dict[str, Any] = "american") -> Result:
    """Everything the web app draws, laid out as the drafting layout shows it.

    Threading: shafts (rows) by ends; tie-up: shafts by treadles; treadling: picks by
    treadles; liftplan: picks by shafts; drawdown: picks by ends. ``layout`` gives the
    stored 0-based shaft, end or pick of each displayed row or column. Treadle 1 and the
    liftplan's shaft 1 are always the leftmost column. The tie-up and liftplan show the
    layout's notation: when it speaks of the other motion than the loom's shed, the
    complement is shown, as on the desktop.
    """
    doc = _document(doc_id)
    d = doc.draft
    conv = _convention(convention)
    order = conv.layout(d.num_shafts, d.num_ends, d.num_picks)
    shafts, ends, picks = order.shaft_order, order.end_order, order.pick_order
    shed = d.loom.shed_type
    treadle = d.control_mode is ControlMode.TREADLE
    grids: Result = {
        "threading": _grid(d.threading.T[shafts][:, ends]),
        "drawdown": _grid(doc.drawdown()[picks][:, ends]),
        "tieup": _grid(conv.displayed_selection(d.tieup.T, shed)[shafts]) if treadle else None,
        "treadling": _grid(d.treadling[picks]) if treadle else None,
        "liftplan": None if treadle else _grid(conv.displayed_selection(d.liftplan, shed)[picks]),
    }
    return {
        "summary": _summary(doc_id),
        "shape": {
            "shafts": d.num_shafts,
            "treadles": d.num_treadles if treadle else 0,
            "ends": d.num_ends,
            "picks": d.num_picks,
        },
        "layout": {
            "name": conv.name.value,
            "threading_above": conv.threading_above,
            "filled_means": conv.filled_means.value.lower(),
            "notation_differs": conv.filled_means is not shed,
            "shaft_order": shafts,
            "end_order": ends,
            "pick_order": picks,
        },
        **grids,
        "warp_colors": [int(i) for i in d.warp_colors[ends]],
        "weft_colors": [int(i) for i in d.weft_colors[picks]],
        "palette": [
            {
                "hex": f"#{e.color.r:02X}{e.color.g:02X}{e.color.b:02X}",
                "name": e.color.name,
                "yarn_id": e.yarn_id,
            }
            for e in d.palette
        ],
        "loom": loom_to_dict(d.loom),
        "meta": dataclasses.asdict(d.meta),
        "violations": [_violation(v) for v in doc.violations()],
        "repeat": _repeat(d),
    }


def _repeat(draft: Draft) -> Result:
    """The shortest repeats (MOBILE-SPEC section 6: "pick 7 of 24 in the repeat"), in
    threads, from core/analysis.py. A count equal to the woven count: no repeat."""
    r = find_repeat(draft)
    return {
        "ends": r.ends,
        "picks": r.picks,
        "threading_ends": r.threading_ends,
        "treadling_picks": r.treadling_picks,
        "woven_ends": r.woven_ends,
        "woven_picks": r.woven_picks,
        "repeats": r.repeats,
    }


@_result
def validate(doc_id: str) -> Result:
    return {"violations": [_violation(v) for v in _document(doc_id).violations()]}


# ---------------------------------------------------------------- editing

_QUADRANTS = {q.value.lower(): q for q in Quadrant if q is not Quadrant.DRAWDOWN}


def _arg(command: dict[str, Any], key: str, kind: type, *, optional: bool = False) -> Any:
    if key not in command or command[key] is None:
        if optional:
            return None
        raise BridgeError(f"The change is missing its {key}.", "bad_command")
    value = command[key]
    if kind is int and (isinstance(value, bool) or not isinstance(value, int)):
        raise BridgeError(f"The change's {key} must be a whole number.", "bad_command")
    if kind is not int and not isinstance(value, kind):
        raise BridgeError(f"The change's {key} is not valid.", "bad_command")
    return value


def _quadrant(command: dict[str, Any]) -> Quadrant:
    q = _QUADRANTS.get(str(command.get("quadrant", "")).lower())
    if q is None:
        raise BridgeError("The change does not say which grid it is for.", "bad_command")
    return q


def _cells(command: dict[str, Any]) -> list[tuple[int, int]]:
    cells = _arg(command, "cells", list)
    out = []
    for cell in cells:
        if not (
            isinstance(cell, list | tuple)
            and len(cell) == 2
            and all(isinstance(x, int) and not isinstance(x, bool) for x in cell)
        ):
            raise BridgeError("Each cell must be a [row, column] pair.", "bad_command")
        out.append((int(cell[0]), int(cell[1])))
    return out


def _ints(command: dict[str, Any], key: str) -> list[int]:
    values = _arg(command, key, list)
    if not all(isinstance(x, int) and not isinstance(x, bool) for x in values):
        raise BridgeError(f"The change's {key} must be whole numbers.", "bad_command")
    return [int(x) for x in values]


def _command(command: dict[str, Any]) -> Command:
    """Build a desktop command from its JSON form, ``{"type": ..., ...}``."""
    kind = command.get("type")
    stroke = _arg(command, "stroke", int, optional=True)
    if kind == "set_cell":
        return SetCell(
            _quadrant(command),
            _arg(command, "row", int),
            _arg(command, "col", int),
            _arg(command, "value", bool),
        )
    if kind == "paint_cells":
        return PaintCells(
            _quadrant(command), _cells(command), _arg(command, "value", bool), stroke=stroke
        )
    if kind == "set_threading_shaft":
        shaft = _arg(command, "shaft", int, optional=True)
        return SetThreadingShaft(_arg(command, "end", int), shaft, stroke=stroke)
    if kind in ("set_warp_color", "set_weft_color"):
        sequence = isinstance(command.get("color"), list)
        color = _ints(command, "color") if sequence else _arg(command, "color", int)
        cls = SetWarpColor if kind == "set_warp_color" else SetWeftColor
        return cls(_ints(command, "indices"), color, stroke=stroke)
    raise BridgeError(f"Thrums does not know the change {kind!r}.", "unknown_command")


class _Changes:
    """Collects what the document reports as changed during one request."""

    def __init__(self, doc: Document) -> None:
        self.doc = doc
        self.regions: set[Region] = set()
        self.ends: set[int] | None = set()
        self.picks: set[int] | None = set()

    def __call__(self, regions: frozenset[Region]) -> None:
        self.regions |= regions
        touched = self.doc.last_touched
        if touched is None:
            self.ends = self.picks = None  # everything in those regions
        else:
            if self.ends is not None:
                self.ends |= touched.ends
            if self.picks is not None:
                self.picks |= touched.picks

    def result(self) -> Result:
        return {
            "regions": sorted(r.value.lower() for r in self.regions),
            "ends": None if self.ends is None else sorted(self.ends),
            "picks": None if self.picks is None else sorted(self.picks),
        }


def _watch(doc: Document, action: Callable[[], Any]) -> tuple[Any, Result]:
    changes = _Changes(doc)
    stop = doc.on_changed(changes)
    try:
        value = action()
    finally:
        stop()
    return value, changes.result()


@_result
def execute(doc_id: str, command: dict[str, Any]) -> Result:
    """Apply one change. A change that breaks a HARD rule is refused, the draft stays as
    it was, and ``refused`` gives the reasons (``ok`` is still True: nothing failed)."""
    doc = _document(doc_id)
    if not isinstance(command, dict):
        raise BridgeError("The change is not valid.", "bad_command")
    if command.get("type") == "end_stroke":
        doc.end_merge()
        return {"applied": True, "refused": [], "changed_region": _Changes(doc).result()}
    cmd = _command(command)
    refused, changed = _watch(doc, lambda: doc.execute(cmd))
    return {
        "applied": not refused,
        "refused": [_violation(v) for v in refused],
        "changed_region": changed,
        "violations": [_violation(v) for v in doc.violations()],
        "summary": _summary(doc_id),
    }


@_result
def undo(doc_id: str) -> Result:
    doc = _document(doc_id)
    done, changed = _watch(doc, doc.undo)
    return {"done": bool(done), "changed_region": changed, "summary": _summary(doc_id)}


@_result
def redo(doc_id: str) -> Result:
    doc = _document(doc_id)
    done, changed = _watch(doc, doc.redo)
    return {"done": bool(done), "changed_region": changed, "summary": _summary(doc_id)}


# ---------------------------------------------------------------- saving


@_result
def save_bytes(doc_id: str, fmt: str = "thrums") -> Result:
    """The draft as a file's contents: "thrums" (the full draft; marks it saved) or
    "wif" (for other weaving programs, like the desktop's Export WIF)."""
    doc = _document(doc_id)
    if fmt == "thrums":
        data = dumps(doc.draft).encode("utf-8")
        doc.mark_saved()
        ext = THRUMS_EXT
    elif fmt == "wif":
        data = write_wif(doc.draft).encode("utf-8")
        ext = WIF_EXT
    else:
        raise BridgeError(f"Thrums saves {THRUMS_EXT} and {WIF_EXT} files.", "bad_format")
    return {"data": data, "extension": ext, "summary": _summary(doc_id)}


# ---------------------------------------------------------------- libraries


@_result
def presets() -> Result:
    """The built-in loom presets, for New Draft."""
    library = load_presets(LOOM_PRESETS_DIR, None)
    return {
        "presets": [
            {
                "id": p.id,
                "name": p.display_name,
                "loom": loom_to_dict(p.profile),
                "verified": p.verified,
            }
            for p in library.presets.values()
        ]
    }


@_result
def yarns() -> Result:
    """The built-in yarns."""
    library = load_yarns(BUILTIN_YARNS, None)
    return {"yarns": [yarn_to_dict(y) for y in library.yarns.values()]}
