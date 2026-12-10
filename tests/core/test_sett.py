"""Sett estimates (SPEC 7.2) and the sett rule."""

from __future__ import annotations

import numpy as np
import pytest

from tests.helpers import load_fixture
from thrums.core.model import Draft, PaletteEntry
from thrums.core.sett import (
    SAMPLE_NOTE,
    Structure,
    dominant_warp_yarn,
    draft_estimate,
    estimate_sett,
    why_no_estimate,
    width_in_reed_cm,
)
from thrums.core.validate import DEFAULT_CONFIG, ValidationConfig, validate
from thrums.core.yarn import CountSystem, Fiber, Yarn, YarnCount


def _yarn(yarn_id: str = "my-yarns/a", **kw: object) -> Yarn:
    fields: dict[str, object] = {
        "id": yarn_id,
        "name": yarn_id.split("/")[1].upper(),
        "fiber": Fiber.COTTON,
        "count": YarnCount(CountSystem.COTTON, 8, 2),
    }
    fields.update(kw)
    return Yarn(**fields)  # type: ignore[arg-type]


def test_supplier_setts_come_first() -> None:
    y = _yarn(wpi=24.0, suggested_sett_epcm=(7.0, 8.0, 9.0), source="label")
    for structure in Structure:  # supplier data applies whatever the structure
        e = estimate_sett(y, structure)
        assert e is not None
        assert e.epcm == 8.0
        assert e.epi == pytest.approx(20.32)
        assert e.range_epcm == (7.0, 9.0)
        assert e.basis == "suggested sett for this yarn (label)"
        assert e.note == SAMPLE_NOTE


def test_wpi_rules_of_thumb() -> None:
    y = _yarn(wpi=24.0, source="measured")
    plain = estimate_sett(y, Structure.PLAIN)
    twill = estimate_sett(y, Structure.TWILL)
    assert plain is not None
    assert twill is not None
    assert plain.epi == 12.0  # 24 / 2
    assert plain.epcm == pytest.approx(12 / 2.54)
    assert plain.basis == "WPI rule of thumb (plain weave = WPI / 2)"
    assert twill.epi == 16.0  # 24 * 2 / 3
    assert twill.basis == "WPI rule of thumb (twill = WPI x 2/3)"
    assert "sample" in twill.note


@pytest.mark.parametrize(
    "structure", [Structure.SATIN, Structure.LACE, Structure.BASKET, Structure.OTHER]
)
def test_no_estimate_for_other_structures(structure: Structure) -> None:
    y = _yarn(wpi=24.0, source="measured")
    assert estimate_sett(y, structure) is None
    assert "only for plain weave and twill" in why_no_estimate(y, structure)


def test_no_estimate_without_a_basis() -> None:
    # Stage 16 estimates from the count when Ashenhurst's rule covers the yarn (cotton,
    # linen, worsted); a woollen in metric count, or a yarn with no count, has no basis.
    y = _yarn(fiber=Fiber.WOOL, count=YarnCount(CountSystem.METRIC, 20, 2))
    assert estimate_sett(y, Structure.PLAIN) is None
    assert "Measure its wraps per inch" in why_no_estimate(y, Structure.PLAIN)
    assert "covers cotton, linen and worsted yarns only" in why_no_estimate(y, Structure.PLAIN)
    bare = _yarn(count=None)
    assert estimate_sett(bare, Structure.PLAIN) is None
    assert "no WPI, count or suggested sett" in why_no_estimate(bare, Structure.PLAIN)
    assert "Link the warp color" in why_no_estimate(None, Structure.PLAIN)
    assert "Choose the structure" in why_no_estimate(y, None)


def _draft_with_yarns() -> Draft:
    d = load_fixture("twill_2_2").draft  # 4 ends
    a = _yarn("my-yarns/a", wpi=24.0, source="measured")
    b = _yarn("my-yarns/b", wpi=12.0, source="measured")
    d.yarns = {a.id: a, b.id: b}
    d.palette = [PaletteEntry(d.palette[0].color, a.id), PaletteEntry(d.palette[1].color, b.id)]
    d.warp_colors = np.array([0, 0, 0, 1], dtype=np.intp)
    return d


def test_dominant_warp_yarn_and_mixed_warps() -> None:
    d = _draft_with_yarns()
    warp = dominant_warp_yarn(d)
    assert warp is not None
    assert (warp.yarn.id, warp.ends, warp.mixed) == ("my-yarns/a", 3, True)
    d.warp_colors[:] = 1
    warp = dominant_warp_yarn(d)
    assert warp is not None
    assert (warp.yarn.id, warp.mixed) == ("my-yarns/b", False)
    d.palette = [PaletteEntry(e.color) for e in d.palette]
    assert dominant_warp_yarn(d) is None


def test_draft_estimate_needs_structure() -> None:
    d = _draft_with_yarns()
    assert draft_estimate(d)[0] is None
    d.structure = Structure.PLAIN
    estimate, warp = draft_estimate(d)
    assert estimate is not None
    assert warp is not None
    assert estimate.epi == 12.0


def test_width_in_reed() -> None:
    d = _draft_with_yarns()
    assert width_in_reed_cm(d) is None
    d.sett_epcm = 8.0
    assert width_in_reed_cm(d) == 0.5


def _sett_warnings(d: Draft, config: ValidationConfig = DEFAULT_CONFIG) -> list[str]:
    return [v.message for v in validate(d, config=config) if v.rule == "sett_far_from_estimate"]


def test_sett_far_from_estimate() -> None:
    d = _draft_with_yarns()
    d.structure = Structure.PLAIN  # estimate: 12 epi = 4.72 epcm
    d.sett_epcm = 4.72 * 1.19
    assert _sett_warnings(d) == []  # within 20%
    d.sett_epcm = 4.72 * 1.5
    (message,) = _sett_warnings(d)
    assert message.startswith("The sett, 7.08 ends per cm (18.0 per inch), is 50% denser than")
    assert "for A (the yarn most of the warp uses) in plain weave" in message
    assert "WPI rule of thumb (plain weave = WPI / 2)" in message
    assert message.endswith("Weave a sample to check.")
    d.sett_epcm = 3.0
    assert "more open" in _sett_warnings(d)[0]
    # The margin is configurable.
    assert _sett_warnings(d, ValidationConfig(sett_margin=0.5)) == []


def test_no_sett_warning_without_the_inputs() -> None:
    d = _draft_with_yarns()
    d.sett_epcm = 40.0
    assert _sett_warnings(d) == []  # no structure
    d.structure = Structure.SATIN
    d.threading[:] = False
    assert _sett_warnings(d) == []  # no estimate for satin without a woven repeat
    d.structure = Structure.PLAIN
    d.sett_epcm = None
    assert _sett_warnings(d) == []
