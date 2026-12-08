"""Loom profiles (SPEC 6.1).

A loom with a specific type must use that type's control mode (a jack loom is
treadled, a table loom uses a liftplan). CUSTOM is the untyped case: control
mode and shed type are free. Shed type is never forced, since counterbalance
looms are RISING only by convention.

Stage 1 provides the profile itself; presets and the preset loader arrive in stage 2.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from thrums.core.model import ControlMode, ShedType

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
