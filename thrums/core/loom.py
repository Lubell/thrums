"""Loom profiles (SPEC 6.1).

A loom with a specific type must use that type's control mode (a jack loom is
treadled, a table loom uses a liftplan). CUSTOM is the untyped case: control
mode and shed type are free. Shed type is never forced, since counterbalance
looms are RISING only by convention.

Presets (SPEC 6.2) are JSON files, one per loom model, validated against
``loom-preset.schema.json``. A preset's ``variants`` expand into separate
presets. User presets override built-in presets with the same base ``id``.
Unreadable or invalid files are skipped with a warning, never fatal.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field, replace
from enum import Enum
from pathlib import Path
from typing import Any

from thrums.core.model import ControlMode, ShedType
from thrums.core.schema import schema_errors

PRESET_SCHEMA = "loom-preset"
PRESET_SCHEMA_ID = "thrums-loom-preset"
PRESET_SCHEMA_VERSION = 1
GENERIC_MANUFACTURER = "Generic"

MIN_SHAFTS = 2
MAX_SHAFTS = 64


class LoomType(Enum):
    FLOOR_JACK = "FLOOR_JACK"
    FLOOR_COUNTERBALANCE = "FLOOR_COUNTERBALANCE"
    FLOOR_COUNTERMARCH = "FLOOR_COUNTERMARCH"
    TABLE = "TABLE"
    DOBBY_MECHANICAL = "DOBBY_MECHANICAL"
    DOBBY_COMPUTER = "DOBBY_COMPUTER"
    CUSTOM = "CUSTOM"


# SPEC 6.1 default mapping. CUSTOM looms have no default: the user chooses.
DEFAULT_MODES: dict[LoomType, tuple[ControlMode, ShedType]] = {
    LoomType.FLOOR_JACK: (ControlMode.TREADLE, ShedType.RISING),
    LoomType.FLOOR_COUNTERBALANCE: (ControlMode.TREADLE, ShedType.RISING),
    LoomType.FLOOR_COUNTERMARCH: (ControlMode.TREADLE, ShedType.RISING),
    LoomType.TABLE: (ControlMode.LIFTPLAN, ShedType.RISING),
    LoomType.DOBBY_MECHANICAL: (ControlMode.LIFTPLAN, ShedType.RISING),
    LoomType.DOBBY_COMPUTER: (ControlMode.LIFTPLAN, ShedType.RISING),
}


@dataclass(frozen=True)
class LoomProfile:
    name: str
    loom_type: LoomType
    num_shafts: int  # 2..64
    num_treadles: int | None  # None for liftplan looms
    control_mode: ControlMode
    shed_type: ShedType
    max_treadles_per_pick: int = 1
    max_dobby_bars: int | None = None
    weaving_width_cm: float | None = None
    heddles_per_shaft: tuple[int, ...] | None = None
    preset_id: str | None = None

    def __post_init__(self) -> None:
        if self.loom_type is not LoomType.CUSTOM:
            expected_mode = DEFAULT_MODES[self.loom_type][0]
            if self.control_mode is not expected_mode:
                kind = self.loom_type.value.replace("_", " ").lower()
                raise ValueError(
                    f"a {kind} loom uses {expected_mode.value.lower()} control; "
                    f"set the loom type to CUSTOM to choose freely"
                )
        if not MIN_SHAFTS <= self.num_shafts <= MAX_SHAFTS:
            raise ValueError(
                f"a loom must have {MIN_SHAFTS} to {MAX_SHAFTS} shafts, not {self.num_shafts}"
            )
        if self.control_mode is ControlMode.TREADLE:
            if self.num_treadles is None or self.num_treadles < 1:
                raise ValueError("a treadle loom needs at least 1 treadle")
        elif self.num_treadles is not None:
            raise ValueError("a liftplan loom has no treadles (num_treadles must be None)")
        if self.max_treadles_per_pick < 1:
            raise ValueError("max_treadles_per_pick must be at least 1")

    @classmethod
    def of_type(
        cls,
        loom_type: LoomType,
        num_shafts: int,
        num_treadles: int | None = None,
        *,
        name: str = "",
        **options: object,
    ) -> LoomProfile:
        """Build a profile using the default control mode and shed type for ``loom_type``."""
        if loom_type is LoomType.CUSTOM:
            raise ValueError("CUSTOM looms need an explicit control mode and shed type")
        control_mode, shed_type = DEFAULT_MODES[loom_type]
        return cls(
            name=name,
            loom_type=loom_type,
            num_shafts=num_shafts,
            num_treadles=num_treadles,
            control_mode=control_mode,
            shed_type=shed_type,
            **options,  # type: ignore[arg-type]
        )


# ---------------------------------------------------------------- presets


class PresetError(ValueError):
    """A preset file or entry is invalid. The message is meant for the user."""


@dataclass(frozen=True)
class LoomPreset:
    """One selectable preset: a base model or one of its expanded variants."""

    id: str
    display_name: str
    manufacturer: str
    model: str
    profile: LoomProfile
    upgradable_to: Mapping[str, tuple[int, ...]] = field(default_factory=dict)
    source_url: str | None = None
    verified: bool = False
    contributed_by: str = ""
    notes: str = ""
    discontinued: bool = False
    base_id: str = ""  # the file's id; equals ``id`` for the base preset
    variant_suffix: str | None = None
    source_path: Path | None = None
    builtin: bool = False

    @property
    def is_generic(self) -> bool:
        return self.manufacturer == GENERIC_MANUFACTURER

    def to_profile(self, name: str | None = None) -> LoomProfile:
        """A loom profile created from this preset (``preset_id`` records where it came from)."""
        return replace(self.profile, name=name or self.display_name)


_PROFILE_FIELDS = (
    "num_shafts",
    "num_treadles",
    "max_treadles_per_pick",
    "max_dobby_bars",
    "weaving_width_cm",
    "heddles_per_shaft",
)


def slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def _profile(fields: Mapping[str, Any], preset_id: str, name: str) -> LoomProfile:
    loom_type = LoomType(fields["loom_type"])
    if loom_type is LoomType.CUSTOM:
        control_mode = ControlMode(fields["control_mode"])
    else:
        control_mode = DEFAULT_MODES[loom_type][0]
        given = fields.get("control_mode")
        if given is not None and ControlMode(given) is not control_mode:
            raise PresetError(
                f"control_mode {given} does not match loom type {loom_type.value} "
                f"(which uses {control_mode.value})"
            )
    heddles = fields.get("heddles_per_shaft")
    num_treadles = fields.get("num_treadles")
    try:
        profile = LoomProfile(
            name=name,
            loom_type=loom_type,
            num_shafts=int(fields["num_shafts"]),
            num_treadles=num_treadles,
            control_mode=control_mode,
            shed_type=ShedType(fields["shed_type"]),
            max_treadles_per_pick=int(fields.get("max_treadles_per_pick", 1)),
            max_dobby_bars=fields.get("max_dobby_bars"),
            weaving_width_cm=(
                None
                if fields.get("weaving_width_cm") is None
                else float(fields["weaving_width_cm"])
            ),
            heddles_per_shaft=None if heddles is None else tuple(int(h) for h in heddles),
            preset_id=preset_id,
        )
    except ValueError as exc:
        raise PresetError(str(exc)) from None
    if heddles is not None and len(heddles) != profile.num_shafts:
        raise PresetError(
            f"heddles_per_shaft lists {len(heddles)} shafts, but the loom has {profile.num_shafts}"
        )
    if profile.max_dobby_bars is not None and loom_type is not LoomType.DOBBY_MECHANICAL:
        raise PresetError("max_dobby_bars applies to mechanical dobby looms only")
    return profile


def presets_from_dict(
    data: Any, *, source_path: Path | None = None, builtin: bool = False
) -> list[LoomPreset]:
    """Validate one preset document and expand it: the base preset, then each variant."""
    errors = schema_errors(data, PRESET_SCHEMA)
    if errors:
        raise PresetError("; ".join(errors))
    base_id: str = data["id"]
    upgradable = {k: tuple(v) for k, v in (data.get("upgradable_to") or {}).items()}

    def make(
        fields: Mapping[str, Any], preset_id: str, name: str, suffix: str | None
    ) -> LoomPreset:
        where = f"variant '{suffix}'" if suffix else "preset"
        try:
            profile = _profile(fields, preset_id, name)
        except PresetError as exc:
            raise PresetError(f"{where}: {exc}") from None
        return LoomPreset(
            id=preset_id,
            display_name=name,
            manufacturer=data["manufacturer"],
            model=data["model"],
            profile=profile,
            upgradable_to=upgradable,
            source_url=fields.get("source_url"),
            verified=bool(data.get("verified", False)),
            contributed_by=data.get("contributed_by", ""),
            notes=fields.get("notes", ""),
            discontinued=bool(fields.get("discontinued", False)),
            base_id=base_id,
            variant_suffix=suffix,
            source_path=source_path,
            builtin=builtin,
        )

    presets = [make(data, base_id, data["display_name"], None)]
    seen = {base_id}
    for variant in data.get("variants", []):
        suffix = variant["suffix"]
        fields = {**data, **{k: v for k, v in variant.items() if k != "suffix"}}
        variant_id = f"{base_id}-{slugify(suffix)}"
        if variant_id in seen:
            raise PresetError(f"variant '{suffix}' produces duplicate id {variant_id}")
        seen.add(variant_id)
        name = variant.get("display_name") or f"{data['display_name']} ({suffix})"
        presets.append(make(fields, variant_id, name, suffix))
    return presets


def load_preset_file(path: Path, *, builtin: bool = False) -> list[LoomPreset]:
    """Read and expand one preset file. Raises ``PresetError`` naming the file."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise PresetError(f"{path}: cannot read file ({exc.strerror})") from None
    except UnicodeDecodeError:
        raise PresetError(f"{path}: not a text file") from None
    except json.JSONDecodeError as exc:
        raise PresetError(
            f"{path}: not valid JSON (line {exc.lineno}, column {exc.colno}: {exc.msg})"
        ) from None
    try:
        return presets_from_dict(data, source_path=path, builtin=builtin)
    except PresetError as exc:
        raise PresetError(f"{path}: {exc}") from None


@dataclass
class PresetLibrary:
    presets: dict[str, LoomPreset] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)

    def get(self, preset_id: str) -> LoomPreset | None:
        return self.presets.get(preset_id)

    def find(self, name_or_id: str) -> LoomPreset | None:
        """Look up by id, then by display name (case-insensitive). User presets win."""
        if name_or_id in self.presets:
            return self.presets[name_or_id]
        wanted = name_or_id.casefold()
        matches = [p for p in self.presets.values() if p.display_name.casefold() == wanted]
        matches.sort(key=lambda p: p.builtin)
        return matches[0] if matches else None

    def filter(
        self,
        *,
        manufacturer: str | None = None,
        shafts: int | None = None,
        loom_type: LoomType | None = None,
    ) -> list[LoomPreset]:
        """Presets matching every given filter, sorted by manufacturer then name."""
        out = [
            p
            for p in self.presets.values()
            if (manufacturer is None or p.manufacturer.casefold() == manufacturer.casefold())
            and (shafts is None or p.profile.num_shafts == shafts)
            and (loom_type is None or p.profile.loom_type is loom_type)
        ]
        return sorted(out, key=lambda p: (p.manufacturer.casefold(), p.display_name.casefold()))


def load_presets(builtin_dir: Path | None, user_dir: Path | None) -> PresetLibrary:
    """Load built-in then user presets. User files replace built-ins with the same base id."""
    library = PresetLibrary()
    by_base: dict[str, list[LoomPreset]] = {}
    for directory, builtin in ((builtin_dir, True), (user_dir, False)):
        if directory is None or not directory.is_dir():
            continue
        claimed: dict[str, Path] = {}
        for path in sorted(directory.glob("*.json")):
            try:
                presets = load_preset_file(path, builtin=builtin)
            except PresetError as exc:
                library.warnings.append(f"Skipped loom preset {exc}")
                continue
            base_id = presets[0].base_id
            if base_id in claimed:
                library.warnings.append(
                    f"Skipped loom preset {path}: id {base_id} is already used by "
                    f"{claimed[base_id].name}"
                )
                continue
            claimed[base_id] = path
            by_base[base_id] = presets  # a user file replaces a built-in one
    for base_id in sorted(by_base):
        for preset in by_base[base_id]:
            if preset.id in library.presets:
                library.warnings.append(
                    f"Skipped loom preset {preset.id} from {preset.source_path}: "
                    "the id is already taken"
                )
                continue
            library.presets[preset.id] = preset
    return library


def preset_to_dict(preset: LoomPreset) -> dict[str, Any]:
    """A single preset (variants flattened away) as a shareable preset document."""
    p = preset.profile
    data: dict[str, Any] = {
        "schema": PRESET_SCHEMA_ID,
        "schema_version": PRESET_SCHEMA_VERSION,
        "id": preset.id,
        "display_name": preset.display_name,
        "manufacturer": preset.manufacturer,
        "model": preset.model,
        "loom_type": p.loom_type.value,
    }
    if p.loom_type is LoomType.CUSTOM:
        data["control_mode"] = p.control_mode.value
    data |= {
        "shed_type": p.shed_type.value,
        "num_shafts": p.num_shafts,
        "num_treadles": p.num_treadles,
        "max_treadles_per_pick": p.max_treadles_per_pick,
        "max_dobby_bars": p.max_dobby_bars,
        "weaving_width_cm": p.weaving_width_cm,
        "heddles_per_shaft": None if p.heddles_per_shaft is None else list(p.heddles_per_shaft),
        "upgradable_to": {k: list(v) for k, v in preset.upgradable_to.items()},
        "source_url": preset.source_url,
        "verified": preset.verified,
        "contributed_by": preset.contributed_by,
        "notes": preset.notes,
        "discontinued": preset.discontinued,
    }
    return data


def preset_from_profile(
    profile: LoomProfile, *, preset_id: str, manufacturer: str = "", model: str = ""
) -> LoomPreset:
    """Wrap a user's loom profile as an (unverified) preset, for sharing."""
    name = profile.name or preset_id
    return LoomPreset(
        id=preset_id,
        display_name=name,
        manufacturer=manufacturer or "Unknown",
        model=model or name,
        profile=replace(profile, preset_id=preset_id),
        base_id=preset_id,
    )


def iter_named_without_source(presets: Iterable[LoomPreset]) -> list[LoomPreset]:
    """Named-model presets missing a ``source_url`` (not allowed in the bundled set)."""
    return [p for p in presets if not p.is_generic and not p.source_url]
