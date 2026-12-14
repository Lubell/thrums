"""Yarn counts, grist, parsing, and the yarn library (SPEC 7.1, 7.3)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from hypothesis import given

from tests.strategies import yarns
from thrums.core.model import Color
from thrums.core.yarn import (
    AmbiguousCountError,
    CountParseError,
    CountSystem,
    Fiber,
    Yarn,
    YarnCount,
    YarnFileError,
    library_document,
    load_yarn_file,
    load_yarns,
    my_yarn_id,
    parse_count,
    yarn_from_dict,
    yarn_to_dict,
    yarns_from_document,
)
from thrums.resources import BUILTIN_YARNS

KG_PER_LB = 0.45359237
M_PER_YD = 0.9144


def _ypp_to_mpk(ypp: float) -> float:
    return ypp * M_PER_YD / KG_PER_LB


# ---------------------------------------------------------------- grist


def test_required_examples() -> None:
    # SPEC 7.1: these two are required test cases.
    assert YarnCount(CountSystem.COTTON, 8, 2).yards_per_lb() == 3360
    assert YarnCount(CountSystem.LINEN, 16, 2).yards_per_lb() == 2400


@pytest.mark.parametrize(
    ("count", "yd_per_lb", "m_per_kg"),
    [
        # Hand-computed from each system's definition.
        (YarnCount(CountSystem.COTTON, 8, 2), 3360, _ypp_to_mpk(3360)),  # 8 * 840 / 2
        (YarnCount(CountSystem.COTTON, 10, 2), 4200, _ypp_to_mpk(4200)),
        (YarnCount(CountSystem.LINEN, 16, 2), 2400, _ypp_to_mpk(2400)),  # 16 * 300 / 2
        (YarnCount(CountSystem.LINEN, 8, 1), 2400, _ypp_to_mpk(2400)),
        (YarnCount(CountSystem.WORSTED, 18, 2), 5040, _ypp_to_mpk(5040)),  # 18 * 560 / 2
        (YarnCount(CountSystem.METRIC, 20, 2), 10_000 * KG_PER_LB / M_PER_YD, 10_000),
        (YarnCount(CountSystem.TEX, 30, 2), 1e6 / 60 * KG_PER_LB / M_PER_YD, 1e6 / 60),
        (YarnCount(CountSystem.DENIER, 20, 2), 9e6 / 40 * KG_PER_LB / M_PER_YD, 9e6 / 40),
        (YarnCount(CountSystem.DIRECT, 420, 1, "m_per_100g"), 4200 * KG_PER_LB / M_PER_YD, 4200),
        (YarnCount(CountSystem.DIRECT, 3360, 1, "yd_per_lb"), 3360, _ypp_to_mpk(3360)),
        (YarnCount(CountSystem.DIRECT, 6000, 1, "m_per_kg"), 6000 * KG_PER_LB / M_PER_YD, 6000),
    ],
    ids=lambda v: v.label() if isinstance(v, YarnCount) else "",
)
def test_grist_for_every_system(count: YarnCount, yd_per_lb: float, m_per_kg: float) -> None:
    assert count.yards_per_lb() == pytest.approx(yd_per_lb, rel=1e-12)
    assert count.meters_per_kg() == pytest.approx(m_per_kg, rel=1e-12)


def test_direct_systems_get_thinner_as_the_number_grows() -> None:
    # Tex and denier are direct: a bigger number is a thicker yarn (less length per weight).
    assert (
        YarnCount(CountSystem.TEX, 60).meters_per_kg()
        < YarnCount(CountSystem.TEX, 30).meters_per_kg()
    )
    assert (
        YarnCount(CountSystem.COTTON, 16, 2).meters_per_kg()
        > YarnCount(CountSystem.COTTON, 8, 2).meters_per_kg()
    )


@pytest.mark.parametrize(
    ("count", "label"),
    [
        (YarnCount(CountSystem.COTTON, 8, 2), "8/2 cotton"),
        (YarnCount(CountSystem.LINEN, 16, 2), "16/2 linen"),
        (YarnCount(CountSystem.WORSTED, 18, 2), "2/18 worsted"),
        (YarnCount(CountSystem.METRIC, 16, 2), "Nm 16/2"),
        (YarnCount(CountSystem.TEX, 30, 2), "tex 30x2"),
        (YarnCount(CountSystem.TEX, 30), "tex 30"),
        (YarnCount(CountSystem.DENIER, 20, 3), "denier 20x3"),
        (YarnCount(CountSystem.DIRECT, 420, 1, "m_per_100g"), "420 m/100 g"),
    ],
)
def test_labels(count: YarnCount, label: str) -> None:
    assert count.label() == label


@pytest.mark.parametrize(
    "bad",
    [
        lambda: YarnCount(CountSystem.COTTON, 0, 2),
        lambda: YarnCount(CountSystem.COTTON, 8, 0),
        lambda: YarnCount(CountSystem.DIRECT, 420),
        lambda: YarnCount(CountSystem.DIRECT, 420, 2, "m_per_kg"),
        lambda: YarnCount(CountSystem.COTTON, 8, 2, "m_per_kg"),
    ],
)
def test_invalid_counts(bad: object) -> None:
    with pytest.raises(ValueError):  # noqa: PT011 (each case has its own message)
        bad()  # type: ignore[operator]


# ---------------------------------------------------------------- parsing


@pytest.mark.parametrize(
    ("text", "system", "expected"),
    [
        ("8/2", CountSystem.COTTON, YarnCount(CountSystem.COTTON, 8, 2)),
        ("16/2", CountSystem.LINEN, YarnCount(CountSystem.LINEN, 16, 2)),
        ("2/18", CountSystem.WORSTED, YarnCount(CountSystem.WORSTED, 18, 2)),
        ("Nm 16/2", None, YarnCount(CountSystem.METRIC, 16, 2)),
        ("nm16/2", None, YarnCount(CountSystem.METRIC, 16, 2)),
        ("16/2 Nm", None, YarnCount(CountSystem.METRIC, 16, 2)),
        ("Ne 8/2", None, YarnCount(CountSystem.COTTON, 8, 2)),
        ("8/2 cotton", None, YarnCount(CountSystem.COTTON, 8, 2)),
        ("20/2 linen", None, YarnCount(CountSystem.LINEN, 20, 2)),
        ("2/18 worsted", None, YarnCount(CountSystem.WORSTED, 18, 2)),
        ("tex 30x2", None, YarnCount(CountSystem.TEX, 30, 2)),
        ("30 x 2 tex", None, YarnCount(CountSystem.TEX, 30, 2)),
        ("tex 30", None, YarnCount(CountSystem.TEX, 30, 1)),
        ("20 denier", None, YarnCount(CountSystem.DENIER, 20, 1)),
        ("3360 ypp", None, YarnCount(CountSystem.DIRECT, 3360, 1, "yd_per_lb")),
        ("3360 yd/lb", None, YarnCount(CountSystem.DIRECT, 3360, 1, "yd_per_lb")),
        ("420 m/100g", None, YarnCount(CountSystem.DIRECT, 420, 1, "m_per_100g")),
        ("420 m / 100 g", CountSystem.DIRECT, YarnCount(CountSystem.DIRECT, 420, 1, "m_per_100g")),
        ("10000 m/kg", None, YarnCount(CountSystem.DIRECT, 10000, 1, "m_per_kg")),
        ("  8 / 2 ", CountSystem.COTTON, YarnCount(CountSystem.COTTON, 8, 2)),
        ("5", CountSystem.METRIC, YarnCount(CountSystem.METRIC, 5, 1)),
        ("2.5/2", CountSystem.COTTON, YarnCount(CountSystem.COTTON, 2.5, 2)),
    ],
)
def test_parse(text: str, system: CountSystem | None, expected: YarnCount) -> None:
    assert parse_count(text, system) == expected


@pytest.mark.parametrize("text", ["8/2", "16/2", "20", "2/18"])
def test_ambiguous_counts_are_never_guessed(text: str) -> None:
    with pytest.raises(AmbiguousCountError, match="choose the count system"):
        parse_count(text)


@pytest.mark.parametrize(
    ("text", "system", "message"),
    [
        ("", None, "type a yarn count"),
        ("8/2 wool", None, "does not know “wool”"),
        ("Nm 8/2 cotton", None, "more than one count system"),
        ("Nm 16/2", CountSystem.COTTON, "is a metric \\(Nm\\) count, not cotton"),
        ("3360 ypp", CountSystem.COTTON, "length per weight"),
        ("8/2.5", CountSystem.COTTON, "ply must be a whole number"),
        ("8/0", CountSystem.COTTON, "ply must be"),
        ("0/2", CountSystem.COTTON, "greater than 0"),
        ("eight", None, "does not know"),
        ("8/2/2", CountSystem.COTTON, "not a yarn count"),
        ("420", CountSystem.DIRECT, "with its unit"),
    ],
)
def test_parse_errors(text: str, system: CountSystem | None, message: str) -> None:
    with pytest.raises(CountParseError, match=message):
        parse_count(text, system)


def test_parse_round_trips_labels() -> None:
    for count in (
        YarnCount(CountSystem.COTTON, 8, 2),
        YarnCount(CountSystem.WORSTED, 18, 2),
        YarnCount(CountSystem.METRIC, 20, 2),
        YarnCount(CountSystem.TEX, 30, 2),
        YarnCount(CountSystem.DIRECT, 420, 1, "m_per_100g"),
    ):
        assert parse_count(count.label()) == count


# ---------------------------------------------------------------- yarns and files


def _yarn(**kw: object) -> Yarn:
    fields: dict[str, object] = {
        "id": "my-yarns/test",
        "name": "Test",
        "fiber": Fiber.COTTON,
        "count": YarnCount(CountSystem.COTTON, 8, 2),
    }
    fields.update(kw)
    return Yarn(**fields)  # type: ignore[arg-type]


def test_figures_need_a_source() -> None:
    assert _yarn(wpi=20.0).problems() == ["my-yarns/test: WPI and suggested setts need a source"]
    assert _yarn(wpi=20.0, source="measured by me").problems() == []
    assert _yarn(suggested_sett_epcm=(9.0, 8.0, 10.0), source="x").problems() == [
        "my-yarns/test: suggested setts must be open <= balanced <= dense"
    ]


@given(yarns())
def test_yarn_dict_round_trip(yarn: Yarn) -> None:
    data = yarn_to_dict(yarn)
    assert yarns_from_document(library_document([yarn])) == [yarn]
    assert yarn_from_dict(json.loads(json.dumps(data))) == yarn


def test_builtin_library_is_valid_and_computed() -> None:
    raw = json.loads(BUILTIN_YARNS.read_text(encoding="utf-8"))
    built = yarns_from_document(raw, "builtin")  # schema + integrity
    assert len(built) >= 12
    for y in built:
        assert y.id.startswith("generic/")
        assert y.count is not None, f"{y.id}: built-in yarns are defined by their count"
        # Never invent figures (DECISIONS 2026-12-09): no WPI or setts in the built-ins.
        assert y.wpi is None
        assert y.suggested_sett_epcm is None
        assert y.source
    by_id = {y.id: y for y in built}
    assert by_id["generic/cotton-8-2-unmercerized"].count.yards_per_lb() == 3360  # type: ignore[union-attr]
    assert by_id["generic/linen-16-2"].count.yards_per_lb() == 2400  # type: ignore[union-attr]


def _write(path: Path, yarns_: list[Yarn]) -> Path:
    path.write_text(json.dumps(library_document(yarns_)), encoding="utf-8")
    return path


def test_user_entries_override_builtins_and_bad_files_are_skipped(tmp_path: Path) -> None:
    builtin = _write(
        tmp_path / "builtin.json",
        [_yarn(id="generic/a", name="A"), _yarn(id="generic/b", name="B")],
    )
    user = tmp_path / "user"
    user.mkdir()
    _write(user / "mine.json", [_yarn(id="generic/a", name="My A", wpi=22.0, source="measured")])
    _write(user / "z-dupe.json", [_yarn(id="generic/a", name="Again")])
    (user / "broken.json").write_text("{not json", encoding="utf-8")
    (user / "invalid.json").write_text(json.dumps({"schema": "thrums-yarns"}), encoding="utf-8")
    library = load_yarns(builtin, user)
    assert library.get("generic/a").name == "My A"  # type: ignore[union-attr]
    assert not library.is_builtin("generic/a")
    assert library.is_builtin("generic/b")
    text = "\n".join(library.warnings)
    assert "broken.json: the file is damaged and cannot be read" in text
    assert "invalid.json" in text
    assert "Skipped yarn generic/a in" in text
    assert len(library.warnings) == 3


def test_library_filters(tmp_path: Path) -> None:
    library = load_yarns(BUILTIN_YARNS, None)
    names = [y.name for y in library.filter(text="pearl")]
    assert names == ["10/2 pearl cotton", "3/2 pearl cotton", "5/2 pearl cotton"]
    assert {y.fiber for y in library.filter(fiber=Fiber.LINEN)} == {Fiber.LINEN}
    assert all(
        y.count and y.count.system is CountSystem.METRIC
        for y in library.filter(system=CountSystem.METRIC)
    )
    fine = library.filter(min_m_per_kg=9000)
    assert {y.id for y in fine} == {
        "generic/wool-nm-20-2",
        "generic/worsted-2-18",
        "generic/silk-nm-20-2",
    }
    assert library.filter(text="8/2 cotton")[0].id == "generic/cotton-8-2-unmercerized"


def test_file_errors_name_the_file(tmp_path: Path) -> None:
    path = tmp_path / "y.json"
    path.write_text(
        json.dumps({"schema": "thrums-yarns", "schema_version": 1, "yarns": [{"id": "Bad Id"}]})
    )
    with pytest.raises(YarnFileError, match=r"y\.json: "):
        load_yarn_file(path)


def test_my_yarn_ids() -> None:
    assert my_yarn_id("Bockens Nålbindningsgarn 8/2") == "my-yarns/bockens-nalbindningsgarn-8-2"
    with pytest.raises(ValueError, match="name"):
        my_yarn_id("  ")


def test_colors_round_trip() -> None:
    y = _yarn(colors=(Color(10, 20, 30, "Rust"), Color(1, 2, 3)))
    assert yarns_from_document(library_document([y])) == [y]
