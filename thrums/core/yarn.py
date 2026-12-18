"""Yarns, yarn counts, and the yarn library (SPEC 7.1, 7.3).

Grist (length per weight) is computed exactly from each count system's
definition; meters per kilogram is the canonical unit. Nothing here guesses:
a count such as "8/2" with no system is refused with ``AmbiguousCountError``
so the caller can ask which system is meant.

Notation: cotton, linen and metric counts are written count/ply ("8/2 cotton",
"16/2 linen", "Nm 20/2"); worsted counts are written ply/count ("2/18 worsted"),
following the usual convention for each.
"""

from __future__ import annotations

import json
import re
import unicodedata
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field, replace
from enum import Enum
from pathlib import Path
from typing import Any

from thrums.core.model import Color
from thrums.core.schema import schema_errors
from thrums.core.units import CM_PER_INCH, KG_PER_POUND, M_PER_YARD

YARN_SCHEMA = "yarn"
YARN_SCHEMA_ID = "thrums-yarns"
YARN_SCHEMA_VERSION = 2  # version 2 adds link, put_up and weight_class (all optional)

# Length units of the indirect count systems (yards per hank or lea, per pound).
YARDS_PER_COTTON_HANK = 840
YARDS_PER_LINEN_LEA = 300
YARDS_PER_WORSTED_HANK = 560


class CountSystem(Enum):
    COTTON = "COTTON"  # Ne: 840 yd hanks per lb
    LINEN = "LINEN"  # lea: 300 yd leas per lb
    WORSTED = "WORSTED"  # 560 yd hanks per lb
    METRIC = "METRIC"  # Nm: km per kg
    TEX = "TEX"  # g per 1000 m (direct)
    DENIER = "DENIER"  # g per 9000 m (direct)
    DIRECT = "DIRECT"  # length per weight given directly


DIRECT_UNITS = ("m_per_100g", "yd_per_lb", "m_per_kg")
DIRECT_UNIT_LABELS = {"m_per_100g": "m/100 g", "yd_per_lb": "yd/lb", "m_per_kg": "m/kg"}

SYSTEM_LABELS = {
    CountSystem.COTTON: "cotton (Ne)",
    CountSystem.LINEN: "linen (lea)",
    CountSystem.WORSTED: "worsted",
    CountSystem.METRIC: "metric (Nm)",
    CountSystem.TEX: "tex",
    CountSystem.DENIER: "denier",
    CountSystem.DIRECT: "length per weight",
}


def yd_per_lb_to_m_per_kg(yd_per_lb: float) -> float:
    return yd_per_lb * M_PER_YARD / KG_PER_POUND


def m_per_kg_to_yd_per_lb(m_per_kg: float) -> float:
    return m_per_kg * KG_PER_POUND / M_PER_YARD


def _num(value: float) -> str:
    return f"{value:g}"


@dataclass(frozen=True)
class YarnCount:
    system: CountSystem
    singles: float  # e.g. 8 in "8/2"; for DIRECT, the length per weight value
    ply: int = 1
    direct_unit: str | None = None  # DIRECT only: "m_per_100g" | "yd_per_lb" | "m_per_kg"

    def __post_init__(self) -> None:
        if not self.singles > 0:
            raise ValueError("the count must be greater than 0")
        if self.ply < 1:
            raise ValueError("the ply must be at least 1")
        if self.system is CountSystem.DIRECT:
            if self.direct_unit not in DIRECT_UNITS:
                raise ValueError(f"a direct count needs a unit: {', '.join(DIRECT_UNITS)}")
            if self.ply != 1:
                raise ValueError("a direct count (length per weight) has no ply")
        elif self.direct_unit is not None:
            raise ValueError("only a direct count has a unit")

    def meters_per_kg(self) -> float:
        """Grist in meters per kilogram, from the system's definition."""
        s, ply = self.singles, self.ply
        match self.system:
            case CountSystem.COTTON:
                return yd_per_lb_to_m_per_kg(s * YARDS_PER_COTTON_HANK / ply)
            case CountSystem.LINEN:
                return yd_per_lb_to_m_per_kg(s * YARDS_PER_LINEN_LEA / ply)
            case CountSystem.WORSTED:
                return yd_per_lb_to_m_per_kg(s * YARDS_PER_WORSTED_HANK / ply)
            case CountSystem.METRIC:
                return s * 1000 / ply
            case CountSystem.TEX:
                return 1_000_000 / (s * ply)  # 1000 m weigh s * ply grams
            case CountSystem.DENIER:
                return 9_000_000 / (s * ply)  # 9000 m weigh s * ply grams
            case CountSystem.DIRECT:
                if self.direct_unit == "m_per_100g":
                    return s * 10
                if self.direct_unit == "yd_per_lb":
                    return yd_per_lb_to_m_per_kg(s)
                return s
        raise AssertionError(self.system)

    def yards_per_lb(self) -> float:
        """Grist in yards per pound. Exact for the yard-based systems."""
        s, ply = self.singles, self.ply
        match self.system:
            case CountSystem.COTTON:
                return s * YARDS_PER_COTTON_HANK / ply
            case CountSystem.LINEN:
                return s * YARDS_PER_LINEN_LEA / ply
            case CountSystem.WORSTED:
                return s * YARDS_PER_WORSTED_HANK / ply
            case CountSystem.DIRECT if self.direct_unit == "yd_per_lb":
                return s
            case _:
                return m_per_kg_to_yd_per_lb(self.meters_per_kg())

    def label(self) -> str:
        """Conventional notation: "8/2 cotton", "2/18 worsted", "Nm 16/2", "tex 30x2"."""
        s, ply = _num(self.singles), self.ply
        match self.system:
            case CountSystem.COTTON:
                return f"{s}/{ply} cotton"
            case CountSystem.LINEN:
                return f"{s}/{ply} linen"
            case CountSystem.WORSTED:
                return f"{ply}/{s} worsted"
            case CountSystem.METRIC:
                return f"Nm {s}/{ply}"
            case CountSystem.TEX:
                return f"tex {s}" + (f"x{ply}" if ply > 1 else "")
            case CountSystem.DENIER:
                return f"denier {s}" + (f"x{ply}" if ply > 1 else "")
            case CountSystem.DIRECT:
                return f"{s} {DIRECT_UNIT_LABELS[self.direct_unit or 'm_per_kg']}"
        raise AssertionError(self.system)


# ---------------------------------------------------------------- parsing


class CountParseError(ValueError):
    """The text is not a yarn count Thrums understands."""


class AmbiguousCountError(CountParseError):
    """The count is clear but its system is not: the caller must say which."""


_SYSTEM_WORDS: dict[str, CountSystem] = {
    "ne": CountSystem.COTTON,
    "cc": CountSystem.COTTON,
    "cotton": CountSystem.COTTON,
    "lea": CountSystem.LINEN,
    "nel": CountSystem.LINEN,
    "linen": CountSystem.LINEN,
    "worsted": CountSystem.WORSTED,
    "nm": CountSystem.METRIC,
    "metric": CountSystem.METRIC,
    "tex": CountSystem.TEX,
    "den": CountSystem.DENIER,
    "denier": CountSystem.DENIER,
}

# Direct (length per weight) notations: "3360 ypp", "420 m/100g", "10000 m/kg".
_DIRECT = re.compile(
    r"(?P<value>\d+(?:\.\d+)?)\s*"
    r"(?P<unit>ypp|yd\s*/\s*lb|yards?\s+per\s+pound|m\s*/\s*100\s*g|m\s*/\s*kg)",
    re.IGNORECASE,
)
_NUMBERS = re.compile(
    r"(?P<a>\d+(?:\.\d+)?)\s*(?:(?P<sep>[/x\u00d7*])\s*(?P<b>\d+(?:\.\d+)?))?", re.IGNORECASE
)


def _direct_unit(unit: str) -> str:
    u = re.sub(r"\s+", "", unit.lower())
    if u in ("ypp", "yd/lb") or u.startswith("yard"):
        return "yd_per_lb"
    if u == "m/100g":
        return "m_per_100g"
    return "m_per_kg"


def parse_count(text: str, system: CountSystem | None = None) -> YarnCount:
    """Read a yarn count: "8/2" (with ``system``), "Nm 16/2", "tex 30x2", "3360 ypp",
    "420 m/100g". A system named in the text must agree with ``system`` if both are given.

    Raises ``AmbiguousCountError`` when no system is named and none is given, and
    ``CountParseError`` for anything else Thrums cannot read.
    """
    raw = text.strip()
    if not raw:
        raise CountParseError("type a yarn count, for example 8/2")
    direct = _DIRECT.fullmatch(raw)
    if direct:
        if system not in (None, CountSystem.DIRECT):
            raise CountParseError(
                f"“{raw}” is a length per weight, not a {SYSTEM_LABELS[system]} count"
            )
        unit = _direct_unit(direct.group("unit"))
        return YarnCount(CountSystem.DIRECT, float(direct.group("value")), 1, unit)

    words = re.findall(r"[a-z]+", raw.lower())
    rest = re.sub(r"[a-z]{2,}", " ", raw.lower()).strip()  # keeps the "x" in "30x2"
    named: set[CountSystem] = set()
    for word in words:
        if word == "x" and re.search(r"\d\s*x\s*\d", raw.lower()):
            continue  # the ply separator in "30x2"
        if word not in _SYSTEM_WORDS:
            raise CountParseError(f"“{raw}”: Thrums does not know “{word}” as a count system")
        named.add(_SYSTEM_WORDS[word])
    if len(named) > 1:
        raise CountParseError(f"“{raw}” names more than one count system")
    found = named.pop() if named else None
    if found and system and found is not system:
        raise CountParseError(
            f"“{raw}” is a {SYSTEM_LABELS[found]} count, not {SYSTEM_LABELS[system]}"
        )
    chosen = found or system
    if chosen is CountSystem.DIRECT:
        raise CountParseError(
            f"“{raw}”: give a length per weight with its unit, for example 420 m/100g"
        )
    m = _NUMBERS.fullmatch(re.sub(r"\s+", " ", rest).strip())
    if not m:
        raise CountParseError(f"“{raw}” is not a yarn count Thrums can read")
    a, b = float(m.group("a")), m.group("b")
    if chosen is None:
        raise AmbiguousCountError(
            f"“{raw}” could be cotton, linen, worsted or metric; choose the count system"
        )
    if b is None:
        singles, ply = a, 1.0
    elif chosen is CountSystem.WORSTED:
        ply, singles = a, float(b)  # worsted is written ply/count: 2/18
    else:
        singles, ply = a, float(b)
    if ply != int(ply) or ply < 1:
        raise CountParseError(f"“{raw}”: the ply must be a whole number")
    try:
        return YarnCount(chosen, singles, int(ply))
    except ValueError as exc:
        raise CountParseError(f"“{raw}”: {exc}") from None


# ---------------------------------------------------------------- yarns


class Fiber(Enum):
    COTTON = "COTTON"
    LINEN = "LINEN"
    WOOL = "WOOL"
    SILK = "SILK"
    HEMP = "HEMP"
    ALPACA = "ALPACA"
    BAMBOO_VISCOSE = "BAMBOO_VISCOSE"
    SYNTHETIC = "SYNTHETIC"
    BLEND = "BLEND"
    OTHER = "OTHER"


FIBER_LABELS = {
    Fiber.COTTON: "Cotton",
    Fiber.LINEN: "Linen",
    Fiber.WOOL: "Wool",
    Fiber.SILK: "Silk",
    Fiber.HEMP: "Hemp",
    Fiber.ALPACA: "Alpaca",
    Fiber.BAMBOO_VISCOSE: "Bamboo viscose",
    Fiber.SYNTHETIC: "Synthetic",
    Fiber.BLEND: "Blend",
    Fiber.OTHER: "Other",
}


PUT_UP_UNITS = ("m", "yd")


@dataclass(frozen=True)
class YarnPutUp:
    """How the yarn is sold: a ball, skein or cone of ``grams`` holding ``length`` of
    yarn in ``unit`` ("m" or "yd"), kept as the label or the source gives it."""

    grams: float
    length: float
    unit: str = "m"

    def __post_init__(self) -> None:
        if not self.grams > 0 or not self.length > 0:
            raise ValueError("a put-up needs a weight and a length greater than 0")
        if self.unit not in PUT_UP_UNITS:
            raise ValueError(f"a put-up length is in {' or '.join(PUT_UP_UNITS)}")

    @property
    def meters(self) -> float:
        return self.length * M_PER_YARD if self.unit == "yd" else self.length

    def meters_per_kg(self) -> float:
        """Grist from the put-up, exactly: its length over its weight."""
        return self.meters / self.grams * 1000

    def label(self) -> str:
        return f"{_num(self.grams)} g, {_num(self.length)} {self.unit}"


@dataclass(frozen=True)
class Yarn:
    id: str  # stable slug, e.g. "generic/cotton-8-2-unmercerized"
    name: str
    fiber: Fiber
    brand: str | None = None
    fiber_detail: str | None = None
    count: YarnCount | None = None
    wpi: float | None = None  # measured wraps per inch
    colors: tuple[Color, ...] = ()
    suggested_sett_epcm: tuple[float, float, float] | None = None  # open, balanced, dense
    mercerized: bool | None = None
    notes: str = ""
    source: str | None = None  # where the figures came from
    contributed_by: str | None = None  # credit, for shared library entries
    link: str | None = None  # a web page for the yarn, for example on Ravelry
    put_up: YarnPutUp | None = None  # grams and length per ball, skein or cone
    weight_class: str | None = None  # a named weight such as "Fingering" or "DK"

    def meters_per_kg(self) -> float | None:
        """From the count, or failing that exactly from the put-up's length and weight."""
        if self.count:
            return self.count.meters_per_kg()
        return self.put_up.meters_per_kg() if self.put_up else None

    @property
    def wraps_per_cm(self) -> float | None:
        return self.wpi / CM_PER_INCH if self.wpi else None

    def problems(self) -> list[str]:
        """Integrity problems: measured or quoted figures must say where they came from."""
        out = []
        if (self.wpi is not None or self.suggested_sett_epcm is not None) and not self.source:
            out.append(f"{self.id}: WPI and suggested setts need a source")
        if self.suggested_sett_epcm is not None:
            o, b, d = self.suggested_sett_epcm
            if not 0 < o <= b <= d:
                out.append(f"{self.id}: suggested setts must be open <= balanced <= dense")
        if self.wpi is not None and not self.wpi > 0:
            out.append(f"{self.id}: WPI must be greater than 0")
        if self.link is not None and not re.match(r"https?://\S+$", self.link):
            out.append(f"{self.id}: the link must be a web address (https://...)")
        return out


# ---------------------------------------------------------------- dictionaries


class YarnFileError(ValueError):
    """A yarn file or entry is unreadable or invalid."""


def _color_dict(c: Color) -> dict[str, Any]:
    return {"r": c.r, "g": c.g, "b": c.b, "name": c.name}


def count_to_dict(count: YarnCount) -> dict[str, Any]:
    out: dict[str, Any] = {"system": count.system.value, "singles": count.singles}
    if count.system is CountSystem.DIRECT:
        out["direct_unit"] = count.direct_unit
    else:
        out["ply"] = count.ply
    return out


def yarn_to_dict(yarn: Yarn) -> dict[str, Any]:
    """A yarn as JSON data (the form used in library files and drafts)."""
    return {
        "id": yarn.id,
        "name": yarn.name,
        "brand": yarn.brand,
        "fiber": yarn.fiber.value,
        "fiber_detail": yarn.fiber_detail,
        "count": count_to_dict(yarn.count) if yarn.count else None,
        "wpi": yarn.wpi,
        "colors": [_color_dict(c) for c in yarn.colors],
        "suggested_sett_epcm": list(yarn.suggested_sett_epcm) if yarn.suggested_sett_epcm else None,
        "mercerized": yarn.mercerized,
        "notes": yarn.notes,
        "source": yarn.source,
        "contributed_by": yarn.contributed_by,
    } | _version_2_fields(yarn)


def _version_2_fields(yarn: Yarn) -> dict[str, Any]:
    """The fields added in yarn schema 2 (and .thrums 5), written only when set, so a
    yarn without them is written exactly as before."""
    out: dict[str, Any] = {}
    if yarn.link is not None:
        out["link"] = yarn.link
    if yarn.put_up is not None:
        p = yarn.put_up
        out["put_up"] = {"grams": p.grams, "length": p.length, "unit": p.unit}
    if yarn.weight_class is not None:
        out["weight_class"] = yarn.weight_class
    return out


def yarn_from_dict(data: Mapping[str, Any]) -> Yarn:
    """Build a yarn from data that passed the schema's ``yarn`` definition."""
    try:
        c = data.get("count")
        count = (
            YarnCount(
                CountSystem(c["system"]),
                float(c["singles"]),
                int(c.get("ply", 1)),
                c.get("direct_unit"),
            )
            if c
            else None
        )
        sett = data.get("suggested_sett_epcm")
        p = data.get("put_up")
        put_up = YarnPutUp(float(p["grams"]), float(p["length"]), p.get("unit", "m")) if p else None
        return Yarn(
            id=data["id"],
            name=data["name"],
            brand=data.get("brand"),
            fiber=Fiber(data["fiber"]),
            fiber_detail=data.get("fiber_detail"),
            count=count,
            wpi=None if data.get("wpi") is None else float(data["wpi"]),
            colors=tuple(
                Color(x["r"], x["g"], x["b"], x.get("name")) for x in data.get("colors", [])
            ),
            suggested_sett_epcm=None
            if sett is None
            else (float(sett[0]), float(sett[1]), float(sett[2])),
            mercerized=data.get("mercerized"),
            notes=data.get("notes") or "",
            source=data.get("source"),
            contributed_by=data.get("contributed_by"),
            link=data.get("link"),
            put_up=put_up,
            weight_class=data.get("weight_class"),
        )
    except (KeyError, TypeError, ValueError, IndexError) as exc:
        raise YarnFileError(f"yarn {data.get('id', '?')}: {exc}") from None


def library_document(yarns: Iterable[Yarn]) -> dict[str, Any]:
    """A shareable yarn file containing ``yarns``."""
    return {
        "schema": YARN_SCHEMA_ID,
        "schema_version": YARN_SCHEMA_VERSION,
        "yarns": [yarn_to_dict(y) for y in yarns],
    }


def yarns_from_document(data: Any, where: str = "file") -> list[Yarn]:
    """Check a yarn file against the schema and integrity rules, and read its yarns."""
    errors = schema_errors(data, YARN_SCHEMA)
    if errors:
        raise YarnFileError(f"{where}: " + "; ".join(errors[:3]))
    yarns = [yarn_from_dict(item) for item in data["yarns"]]
    problems = [p for y in yarns for p in y.problems()]
    if problems:
        raise YarnFileError(f"{where}: " + "; ".join(problems[:3]))
    ids = [y.id for y in yarns]
    dupes = sorted({i for i in ids if ids.count(i) > 1})
    if dupes:
        raise YarnFileError(f"{where}: the id {dupes[0]} is used twice")
    return yarns


def load_yarn_file(path: Path) -> list[Yarn]:
    """Read one yarn file. Raises ``YarnFileError`` naming the file."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise YarnFileError(f"{path}: cannot read file ({exc.strerror})") from None
    except UnicodeDecodeError:
        raise YarnFileError(f"{path}: not a text file") from None
    except json.JSONDecodeError as exc:
        raise YarnFileError(
            f"{path}: the file is damaged and cannot be read (line {exc.lineno}, "
            f"column {exc.colno})"
        ) from None
    return yarns_from_document(data, str(path))


# ---------------------------------------------------------------- library


@dataclass
class YarnLibrary:
    yarns: dict[str, Yarn] = field(default_factory=dict)
    builtin_ids: set[str] = field(default_factory=set)  # ids whose entry is the built-in one
    warnings: list[str] = field(default_factory=list)

    def get(self, yarn_id: str) -> Yarn | None:
        return self.yarns.get(yarn_id)

    def is_builtin(self, yarn_id: str) -> bool:
        return yarn_id in self.builtin_ids

    def filter(
        self,
        *,
        text: str = "",
        fiber: Fiber | None = None,
        system: CountSystem | None = None,
        min_m_per_kg: float | None = None,
        max_m_per_kg: float | None = None,
    ) -> list[Yarn]:
        """Yarns matching every given filter, sorted by name. A grist range leaves
        out yarns with no count."""
        words = text.casefold().split()
        out = []
        for y in self.yarns.values():
            hay = " ".join(
                filter(
                    None, [y.name, y.brand, y.fiber_detail, y.count.label() if y.count else None]
                )
            ).casefold()
            if any(w not in hay for w in words):
                continue
            if fiber is not None and y.fiber is not fiber:
                continue
            if system is not None and (y.count is None or y.count.system is not system):
                continue
            grist = y.meters_per_kg()
            if (min_m_per_kg is not None or max_m_per_kg is not None) and grist is None:
                continue
            if min_m_per_kg is not None and grist is not None and grist < min_m_per_kg:
                continue
            if max_m_per_kg is not None and grist is not None and grist > max_m_per_kg:
                continue
            out.append(y)
        return sorted(out, key=lambda y: y.name.casefold())


def load_yarns(builtin_file: Path | None, user_dir: Path | None) -> YarnLibrary:
    """Built-in yarns, then the user's (``*.json``); a user entry replaces a built-in
    one with the same id. Broken user files are skipped with a warning."""
    library = YarnLibrary()
    if builtin_file is not None and builtin_file.is_file():
        for y in load_yarn_file(builtin_file):  # a broken built-in file is a bug: raise
            library.yarns[y.id] = y
            library.builtin_ids.add(y.id)
    if user_dir is not None and user_dir.is_dir():
        claimed: dict[str, Path] = {}
        for path in sorted(user_dir.glob("*.json")):
            try:
                yarns = load_yarn_file(path)
            except YarnFileError as exc:
                library.warnings.append(f"Skipped yarn file {exc}")
                continue
            for y in yarns:
                if y.id in claimed:
                    library.warnings.append(
                        f"Skipped yarn {y.id} in {path}: already defined in {claimed[y.id].name}"
                    )
                    continue
                claimed[y.id] = path
                library.yarns[y.id] = y
                library.builtin_ids.discard(y.id)
    return library


def slug(text: str) -> str:
    folded = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", folded).strip("-")


MY_YARNS_PREFIX = "my-yarns/"


def my_yarn_id(name: str) -> str:
    """``my-yarns/`` plus the name as a slug (accents folded)."""
    s = slug(name)
    if not s:
        raise ValueError("give the yarn a name first")
    return MY_YARNS_PREFIX + s


def with_id(yarn: Yarn, yarn_id: str) -> Yarn:
    return replace(yarn, id=yarn_id)
