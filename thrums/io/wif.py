"""WIF (Weaving Information File) version 1.1 import and export (stage 12).

Follows "Weaving Information File (WIF) Specification, Version 1.1, April 20, 1997"
(Ravi Nielsen); see DECISIONS.md 2026-12-10 for the source and the choices made here.

The format is an INI file read by hand, as the spec requires: section and key names
are case insensitive, ';' starts a comment line, numeric and boolean values may carry
a trailing ';' comment (text values may not), and order never matters. A section
exists only if [CONTENTS] lists it as true.

WIF holds the threading, tie-up, treadling or liftplan, colors, spacing, title, author
and notes. What it cannot hold (loom details, yarns, structure, the draw cloth drawing,
color names) Thrums writes to a [PRIVATE THRUMS DRAFT] section, which other programs
skip; on reading, Thrums uses it only if the standard sections still match it.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np

from thrums import __version__
from thrums.core.loom import MAX_SHAFTS, MIN_SHAFTS, LoomProfile, LoomType
from thrums.core.model import (
    WARP_PALETTE_INDEX,
    WEFT_PALETTE_INDEX,
    BoolGrid,
    Color,
    ControlMode,
    Draft,
    DraftMeta,
    PaletteEntry,
    ShedType,
    default_palette,
)
from thrums.io.base import DraftFormatError
from thrums.io.native import atomic_write_text, draft_from_dict, draft_to_dict

EXTENSION = ".wif"
WIF_VERSION = "1.1"
WIF_DATE = "April 20, 1997"  # a required constant: the date of the spec version
WIF_DEVELOPERS = "wif@mhsoft.com"  # required: the spec's contact address
SOURCE_PROGRAM = "Thrums"
PRIVATE_SECTION = "PRIVATE THRUMS DRAFT"  # [PRIVATE <SourceID> <SectionName>]
PRIVATE_CHUNK = 200  # characters of private JSON per line
CM_PER_INCH = 2.54  # by definition

_TRUE = {"true", "on", "yes", "1"}
_FALSE = {"false", "off", "no", "0"}
_UNITS_CM = {"centimeters": 1.0, "inches": CM_PER_INCH}


# ---------------------------------------------------------------- reading the INI layer


@dataclass
class _Ini:
    # Section name -> key -> value, names lowercased with single spaces. Values are
    # stripped but otherwise raw: text keeps any ';'.
    sections: dict[str, dict[str, str]] = field(default_factory=dict)
    shown: dict[str, str] = field(default_factory=dict)  # section name as written
    duplicates: list[str] = field(default_factory=list)


def _norm(name: str) -> str:
    return " ".join(name.split()).lower()


def _parse_ini(text: str) -> _Ini:
    ini = _Ini()
    current: dict[str, str] | None = None
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith(";"):
            continue
        if line.startswith("["):
            end = line.find("]")
            if end < 0:
                current = None
                continue
            shown = line[1:end].strip()
            name = _norm(shown)
            if name in ini.sections:
                ini.duplicates.append(f"[{shown}]")
            current = ini.sections.setdefault(name, {})
            ini.shown.setdefault(name, shown)
            continue
        if current is None or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = _norm(key)
        if key in current:
            ini.duplicates.append(key)
            continue  # the first one counts
        current[key] = value.strip()
    return ini


def _plain(value: str) -> str:
    """A numeric or boolean value without its trailing comment."""
    return value.split(";", 1)[0].strip()


def _bool(value: str | None) -> bool | None:
    if value is None:
        return None
    word = _plain(value).lower()
    if word in _TRUE:
        return True
    if word in _FALSE:
        return False
    return None


def _ints(value: str, where: str) -> list[int]:
    out = []
    for part in _plain(value).split(","):
        part = part.strip()
        if not part:
            continue
        try:
            out.append(int(part))
        except ValueError:
            raise DraftFormatError(f"{where}: {part!r} is not a whole number") from None
    return out


def _int(value: str | None, where: str) -> int | None:
    if value is None or not _plain(value):
        return None
    numbers = _ints(value, where)
    return numbers[0] if numbers else None


def _real(value: str | None, where: str) -> float | None:
    if value is None or not _plain(value):
        return None
    try:
        number = float(_plain(value).split(",")[0])
    except ValueError:
        raise DraftFormatError(f"{where}: {_plain(value)!r} is not a number") from None
    if not math.isfinite(number) or number < 0:
        raise DraftFormatError(f"{where} must be 0 or more, got {_plain(value)}")
    return number


def _numbered(section: dict[str, str], where: str) -> dict[int, str]:
    """Data lines ``n=...`` by number."""
    out = {}
    for key, value in section.items():
        try:
            n = int(key)
        except ValueError:
            raise DraftFormatError(f"[{where}] has a line {key!r}, expected a number") from None
        out[n] = value
    return out


# ---------------------------------------------------------------- reading


class _Reader:
    def __init__(self, ini: _Ini) -> None:
        self.ini = ini
        self.notes: list[str] = []
        contents = ini.sections.get("contents")
        if contents is None:
            raise DraftFormatError("it has no [CONTENTS] section, which every WIF file needs")
        self.listed = {_norm(k) for k, v in contents.items() if _bool(v)}
        for name in ini.sections:
            unlisted = name not in self.listed and _bool(contents.get(name)) is None
            if unlisted and name not in ("wif", "contents", "translations"):
                self.notes.append(
                    f"The file has a [{ini.shown[name]}] section that [CONTENTS] does not "
                    "list, so it was not used."
                )

    def has(self, name: str) -> bool:
        return name in self.listed

    def section(self, name: str) -> dict[str, str]:
        return self.ini.sections.get(name, {}) if self.has(name) else {}

    def require(self, name: str) -> dict[str, str]:
        if not self.has(name):
            raise DraftFormatError(f"it has no [{name.upper()}] section")
        return self.section(name)

    def lines(self, name: str, count: int, what: str) -> dict[int, str]:
        """The numbered lines of a data section, checked against ``count`` threads."""
        out = _numbered(self.section(name), name.upper())
        for n in out:
            if not 1 <= n <= count:
                raise DraftFormatError(
                    f"[{name.upper()}] has a line for {what} {n}, but there are {count}"
                )
        return out

    def grid(
        self, name: str, rows: int, cols: int, row_word: str, col_word: str, limit_from: str
    ) -> BoolGrid:
        grid = np.zeros((rows, cols), dtype=np.bool_)
        for r, value in self.lines(name, rows, row_word).items():
            for c in _ints(value, f"[{name.upper()}] {r}"):
                if c == 0:
                    continue  # zero: unused
                if not 1 <= c <= cols:
                    raise DraftFormatError(
                        f"[{name.upper()}] {row_word} {r} uses {col_word} {c}, but "
                        f"{limit_from} says there are {cols}"
                    )
                grid[r - 1, c - 1] = True
        return grid


def _threads(r: _Reader, name: str) -> int:
    count = _int(r.require(name).get("threads"), f"[{name.upper()}] Threads")
    if count is None or count < 0:  # the spec asks for > 0; an empty draft writes 0
        raise DraftFormatError(f"[{name.upper()}] Threads must be a whole number")
    return count


def _palette(r: _Reader) -> tuple[list[PaletteEntry], dict[int, int]] | None:
    """The color table as palette entries, and WIF index -> palette index."""
    if not r.has("color table"):
        return None
    lo, hi = 0, 255
    rng = r.section("color palette").get("range")
    if rng is None:
        r.notes.append("The color palette gives no range, so colors were read as 0 to 255.")
    else:
        values = _ints(rng, "[COLOR PALETTE] Range")
        if len(values) != 2 or not 0 <= values[0] < values[1]:
            raise DraftFormatError(f"[COLOR PALETTE] Range must be two numbers, got {rng!r}")
        lo, hi = values
    entries: list[PaletteEntry] = []
    index: dict[int, int] = {}
    for n, value in sorted(_numbered(r.section("color table"), "COLOR TABLE").items()):
        rgb = _ints(value, f"[COLOR TABLE] {n}")
        if len(rgb) < 3:
            raise DraftFormatError(f"[COLOR TABLE] {n} must be three numbers (red, green, blue)")
        for v in rgb[:3]:
            if not lo <= v <= hi:
                raise DraftFormatError(
                    f"[COLOR TABLE] {n} has {v}, outside the palette range {lo} to {hi}"
                )
        r_, g, b = (round((v - lo) * 255 / (hi - lo)) for v in rgb[:3])
        index[n] = len(entries)
        entries.append(PaletteEntry(Color(r_, g, b)))
    if not entries:
        return None
    return entries, index


def _colors(
    r: _Reader, side: str, count: int, index: dict[int, int] | None, fallback: int
) -> np.ndarray[Any, Any]:
    def palette_index(n: int, where: str) -> int:
        assert index is not None
        if n not in index:
            raise DraftFormatError(f"{where} uses color {n}, which the color table lacks")
        return index[n]

    default = fallback
    head = r.section(side).get("color")
    if index is not None and head is not None:
        first = _int(head, f"[{side.upper()}] Color")
        if first is not None:
            default = palette_index(first, f"[{side.upper()}] Color")
    colors = np.full(count, default, dtype=np.intp)
    name = f"{side} colors"
    if index is not None:
        for t, value in r.lines(name, count, "thread").items():
            n = _int(value, f"[{name.upper()}] {t}")  # only the first number counts
            if n is not None:
                colors[t - 1] = palette_index(n, f"[{name.upper()}] {t}")
    return colors


def _two_colors(r: _Reader) -> list[PaletteEntry] | None:
    """A file without a color table may give the warp and weft colors as R,G,B."""
    rgbs = []
    for side in ("warp", "weft"):
        head = r.section(side).get("color")
        values = _ints(head, f"[{side.upper()}] Color") if head else []
        if len(values) != 4:
            return None
        rgbs.append(values[1:])
    rng = r.section("color palette").get("range")
    lo, hi = (0, 255) if rng is None else tuple(_ints(rng, "[COLOR PALETTE] Range"))[:2]
    if not 0 <= lo < hi or any(not lo <= v <= hi for rgb in rgbs for v in rgb):
        return None
    scaled = [[round((v - lo) * 255 / (hi - lo)) for v in rgb] for rgb in rgbs]
    return [PaletteEntry(Color(r_, g, b)) for r_, g, b in scaled]


def _spacing(r: _Reader, side: str, count: int) -> float | None:
    """Threads per cm from WIF spacing, when every thread has the same spacing."""
    head = r.section(side)
    per_thread = r.lines(f"{side} spacing", count, "thread")
    base = _real(head.get("spacing"), f"[{side.upper()}] Spacing")
    if base is None and not per_thread:
        return None
    word = "sett" if side == "warp" else "picks per cm"
    spacing = [base] * count
    for t, line in per_thread.items():
        spacing[t - 1] = _real(line, f"[{side.upper()} SPACING] {t}")
    units = _plain(head.get("units", "")).lower()
    if units not in _UNITS_CM:
        why = (
            "in decipoints, a unit the WIF spec names but does not define"
            if units == "decipoints"
            else (f"in {units!r}, which is not a WIF unit" if units else "without units")
        )
        r.notes.append(f"The {side} spacing is given {why}, so the {word} was not set.")
        return None
    distinct = set(spacing) if spacing else {base}
    if None in distinct or len(distinct) != 1:
        r.notes.append(f"The {side} threads have different spacings, so the {word} was not set.")
        return None
    (each,) = distinct
    assert each is not None
    if each <= 0:
        return None
    return 1 / (each * _UNITS_CM[units])


def _text_lines(r: _Reader) -> str:
    lines = _numbered(r.section("notes"), "NOTES")
    return "\n".join(lines[n] for n in sorted(lines)).strip("\n")


def read_wif(text: str) -> tuple[Draft, list[str]]:
    """Parse a WIF document. Returns the draft and notes for the user about what was
    not read as-is. Raises ``DraftFormatError`` (without the file name)."""
    ini = _parse_ini(text)
    if "wif" not in ini.sections:
        raise DraftFormatError("it is not a WIF file (it has no [WIF] section)")
    r = _Reader(ini)
    version = _real(ini.sections["wif"].get("version"), "[WIF] Version")
    if version is not None and version >= 2:
        r.notes.append(
            f"The file is WIF version {version:g}; Thrums reads version 1.1, so parts of it "
            "may have been skipped."
        )
    if ini.duplicates:
        r.notes.append(
            "Some lines appear twice ("
            + ", ".join(dict.fromkeys(ini.duplicates))
            + "); the first of each was used."
        )

    weaving = r.require("weaving")
    shafts = _int(weaving.get("shafts"), "[WEAVING] Shafts")
    if shafts is None or not MIN_SHAFTS <= shafts <= MAX_SHAFTS:
        raise DraftFormatError(
            f"Thrums works with {MIN_SHAFTS} to {MAX_SHAFTS} shafts; the file says "
            f"{weaving.get('shafts', 'nothing')}"
        )
    treadles = _int(weaving.get("treadles"), "[WEAVING] Treadles") or 0
    rising = _bool(weaving.get("rising shed"))
    if rising is None:
        # Most drafting software assumes a rising shed (DECISIONS 2026-12-14).
        r.notes.append(
            "This file doesn't say whether shafts rise or sink. Thrums assumed they rise. "
            "If the cloth looks inverted, use Draft > Flip Shed."
        )
    shed = ShedType.SINKING if rising is False else ShedType.RISING
    ends = _threads(r, "warp")
    picks = _threads(r, "weft")

    if r.has("treadling"):
        mode = ControlMode.TREADLE
        if r.has("liftplan"):
            r.notes.append("The file has a treadling and a liftplan; the treadling was used.")
    elif r.has("liftplan"):
        mode = ControlMode.LIFTPLAN
    else:
        mode = ControlMode.TREADLE if treadles > 0 else ControlMode.LIFTPLAN

    threading = r.grid("threading", ends, shafts, "end", "shaft", "[WEAVING] Shafts")
    if mode is ControlMode.TREADLE:
        if treadles < 1:
            raise DraftFormatError("the file has a treadling but [WEAVING] Treadles is 0")
        tieup = r.grid("tieup", treadles, shafts, "treadle", "shaft", "[WEAVING] Shafts")
        treadling = r.grid("treadling", picks, treadles, "pick", "treadle", "[WEAVING] Treadles")
        liftplan = np.zeros((0, shafts), dtype=np.bool_)
        per_pick = int(treadling.sum(axis=1).max()) if picks else 1
    else:
        tieup = np.zeros((0, shafts), dtype=np.bool_)
        treadling = np.zeros((picks, 0), dtype=np.bool_)
        liftplan = r.grid("liftplan", picks, shafts, "pick", "shaft", "[WEAVING] Shafts")
        per_pick = 1

    loom = LoomProfile(
        name=f"{shafts}-shaft loom from a WIF file",
        loom_type=LoomType.CUSTOM,
        num_shafts=shafts,
        num_treadles=treadles if mode is ControlMode.TREADLE else None,
        control_mode=mode,
        shed_type=shed,
        max_treadles_per_pick=max(1, per_pick),
    )

    table = _palette(r)
    if table is not None:
        palette, index = table
        warp_colors = _colors(r, "warp", ends, index, 0)
        weft_colors = _colors(r, "weft", picks, index, 0)
    else:
        palette = _two_colors(r) or default_palette()
        warp_colors = np.full(ends, WARP_PALETTE_INDEX, dtype=np.intp)
        weft_colors = np.full(picks, WEFT_PALETTE_INDEX, dtype=np.intp)

    text_section = r.section("text")
    meta = DraftMeta(
        title=text_section.get("title", ""),
        author=text_section.get("author", ""),
        notes=_text_lines(r),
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
        warp_colors=warp_colors,
        weft_colors=weft_colors,
        sett_epcm=_spacing(r, "warp", ends),
        ppcm=_spacing(r, "weft", picks),
    )
    return _with_private(r, draft), r.notes


# ---------------------------------------------------------------- private section


def _same_weave(a: Draft, b: Draft) -> bool:
    """Do two drafts agree on everything standard WIF holds (not names or exact setts)?"""
    if (a.num_ends, a.num_picks, a.control_mode) != (b.num_ends, b.num_picks, b.control_mode):
        return False
    if (a.num_shafts, a.loom.shed_type) != (b.num_shafts, b.loom.shed_type):
        return False
    grids = (
        ("threading", "tieup", "treadling")
        if a.control_mode is ControlMode.TREADLE
        else (
            "threading",
            "liftplan",
        )
    )
    if any(getattr(a, g).shape != getattr(b, g).shape for g in grids):
        return False
    if not all(np.array_equal(getattr(a, g), getattr(b, g)) for g in grids):
        return False
    return _rgbs(a, a.warp_colors) == _rgbs(b, b.warp_colors) and _rgbs(a, a.weft_colors) == _rgbs(
        b, b.weft_colors
    )


def _rgbs(d: Draft, colors: np.ndarray[Any, Any]) -> list[tuple[int, int, int]]:
    return [(d.palette[i].color.r, d.palette[i].color.g, d.palette[i].color.b) for i in colors]


def _with_private(r: _Reader, draft: Draft) -> Draft:
    name = _norm(PRIVATE_SECTION)
    if not r.has(name):
        return draft
    try:
        lines = _numbered(r.section(name), PRIVATE_SECTION)
        saved = draft_from_dict(json.loads("".join(lines[n] for n in sorted(lines))))
    except (DraftFormatError, ValueError) as exc:
        r.notes.append(f"Thrums's own details in the file could not be read ({exc}).")
        return draft
    if not _same_weave(saved, draft):
        r.notes.append(
            "The file was changed after Thrums wrote it, so the loom, yarns and other details "
            "only Thrums keeps were not used."
        )
        return draft
    # The standard sections win for text another program may have edited; where they
    # still say the same, the exact text (line breaks, spacing) is kept.
    for name, same in (("title", _same_line), ("author", _same_line), ("notes", _same_lines)):
        if not same(getattr(saved.meta, name), getattr(draft.meta, name)):
            setattr(saved.meta, name, getattr(draft.meta, name))
    return saved


def _same_line(a: str, b: str) -> bool:
    return _single_line(a) == _single_line(b)


def _same_lines(a: str, b: str) -> bool:
    def norm(text: str) -> str:
        return "\n".join(line.strip() for line in text.splitlines()).strip("\n")

    return norm(a) == norm(b)


# ---------------------------------------------------------------- writing


def _numbers(grid_row: BoolGrid) -> str:
    return ",".join(str(i + 1) for i in np.flatnonzero(grid_row))


def _single_line(text: str) -> str:
    return " ".join(text.split())


def _chunks(text: str, size: int) -> list[str]:
    """Split so no piece starts or ends with whitespace (values are read stripped)."""
    out, start = [], 0
    while start < len(text):
        cut = min(len(text), start + size)
        while start + 1 < cut < len(text) and (text[cut - 1].isspace() or text[cut].isspace()):
            cut -= 1
        out.append(text[start:cut])
        start = cut
    return out


def _spacing_value(per_cm: float | None) -> str | None:
    if per_cm is None or per_cm <= 0:
        return None
    return f"{1 / per_cm:.6g}"


def write_wif(draft: Draft) -> str:
    """The draft as a WIF 1.1 document (CRLF line ends, as INI files on Windows)."""
    treadle = draft.control_mode is ControlMode.TREADLE
    sections: list[tuple[str, list[tuple[str, str]]]] = []

    def add(name: str, lines: list[tuple[str, str]]) -> None:
        sections.append((name, lines))

    add(
        "WIF",
        [
            ("Version", WIF_VERSION),
            ("Date", WIF_DATE),
            ("Developers", WIF_DEVELOPERS),
            ("Source Program", SOURCE_PROGRAM),
            ("Source Version", __version__),
        ],
    )
    add("COLOR PALETTE", [("Entries", str(len(draft.palette))), ("Range", "0,255")])
    text = [("Title", _single_line(draft.meta.title)), ("Author", _single_line(draft.meta.author))]
    text = [(k, v) for k, v in text if v]
    if text:
        add("TEXT", text)
    # WIF requires Treadles above 0; a liftplan draft has no treadles, so the shaft count
    # is written and no tie-up or treadling section is listed.
    treadles = (draft.num_treadles or 0) if treadle else draft.num_shafts
    add(
        "WEAVING",
        [
            ("Shafts", str(draft.num_shafts)),
            ("Treadles", str(treadles)),
            ("Rising Shed", "true" if draft.loom.shed_type is ShedType.RISING else "false"),
        ],
    )
    for side, count, colors, per_cm in (
        ("WARP", draft.num_ends, draft.warp_colors, draft.sett_epcm),
        ("WEFT", draft.num_picks, draft.weft_colors, draft.ppcm),
    ):
        common = int(np.bincount(colors).argmax()) if count else 0
        lines = [("Threads", str(count)), ("Color", str(common + 1))]
        spacing = _spacing_value(per_cm)
        if spacing is not None:
            lines += [("Units", "Centimeters"), ("Spacing", spacing)]
        add(side, lines)
    notes = draft.meta.notes.splitlines()
    if notes:
        add("NOTES", [(str(i + 1), line.rstrip()) for i, line in enumerate(notes)])
    add(
        "COLOR TABLE",
        [(str(i + 1), f"{e.color.r},{e.color.g},{e.color.b}") for i, e in enumerate(draft.palette)],
    )
    add(
        "THREADING",
        [(str(i + 1), _numbers(row)) for i, row in enumerate(draft.threading) if row.any()],
    )
    add("WARP COLORS", [(str(i + 1), str(int(c) + 1)) for i, c in enumerate(draft.warp_colors)])
    if treadle:
        add(
            "TIEUP", [(str(i + 1), _numbers(row)) for i, row in enumerate(draft.tieup) if row.any()]
        )
        add(
            "TREADLING",
            [(str(i + 1), _numbers(row)) for i, row in enumerate(draft.treadling) if row.any()],
        )
    else:
        add(
            "LIFTPLAN",
            [(str(i + 1), _numbers(row)) for i, row in enumerate(draft.liftplan) if row.any()],
        )
    add("WEFT COLORS", [(str(i + 1), str(int(c) + 1)) for i, c in enumerate(draft.weft_colors)])
    private = json.dumps(draft_to_dict(draft), separators=(",", ":"), ensure_ascii=True)
    add(PRIVATE_SECTION, [(str(i + 1), c) for i, c in enumerate(_chunks(private, PRIVATE_CHUNK))])

    contents = [(name, "true") for name, _ in sections if name != "WIF"]
    sections.insert(1, ("CONTENTS", contents))
    out: list[str] = []
    for name, lines in sections:
        out.append(f"[{name}]")
        out += [f"{k}={v}" for k, v in lines]
        out.append("")
    return "\r\n".join(out)


# ---------------------------------------------------------------- files


def _decode(data: bytes) -> str:
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return data.decode("cp1252", errors="replace")  # older Windows programs


def loads_wif(data: bytes) -> tuple[Draft, list[str]]:
    """Read a WIF file's bytes (for files that are not on disk, such as the web app's).
    Errors say what is wrong without naming a file; notes say what was not read as-is."""
    try:
        return read_wif(_decode(data))
    except DraftFormatError:
        raise
    except ValueError as exc:  # a value the model refuses
        raise DraftFormatError(str(exc)) from None


def load_wif(path: Path) -> tuple[Draft, list[str]]:
    """Read a WIF file. Errors name the file; notes say what was not read as-is."""
    path = Path(path)
    try:
        data = path.read_bytes()
    except OSError as exc:
        raise DraftFormatError(f"{path}: {exc.strerror or exc}") from None
    try:
        return loads_wif(data)
    except DraftFormatError as exc:
        raise DraftFormatError(f"{path} could not be read as a WIF file: {exc}") from None


def save_wif(draft: Draft, path: Path) -> None:
    """Write ``draft`` to ``path`` as WIF, atomically."""
    atomic_write_text(Path(path), write_wif(draft))


def wif_path(path: Path) -> Path:
    path = Path(path)
    return path if path.suffix.lower() == EXTENSION else path.with_name(path.name + EXTENSION)


class WifFormat:
    """WIF 1.1 as a ``DraftFormat``."""

    name = "WIF file"
    extensions: tuple[str, ...] = (EXTENSION,)

    def load(self, path: Path) -> Draft:
        return load_wif(path)[0]

    def save(self, draft: Draft, path: Path) -> None:
        save_wif(draft, path)
