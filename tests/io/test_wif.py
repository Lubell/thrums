"""WIF 1.1 import and export (stage 12)."""

from __future__ import annotations

import dataclasses
import math
import re
from pathlib import Path

import numpy as np
import pytest
from hypothesis import given, settings

import thrums
from tests.helpers import DRAWDOWN_FIXTURES, FIXTURES_DIR, load_fixture
from tests.strategies import drafts
from thrums.core.drawcloth import start_drawing
from thrums.core.drawdown import compute_drawdown
from thrums.core.model import ControlMode, Draft, ShedType
from thrums.io import format_for_path
from thrums.io.base import DraftFormatError
from thrums.io.wif import PRIVATE_SECTION, WifFormat, load_wif, read_wif, save_wif, write_wif

WIF_DIR = FIXTURES_DIR / "wif"


def _rows(grid: np.ndarray) -> list[list[int]]:
    return [[int(i) + 1 for i in np.flatnonzero(row)] for row in grid]


def _without_private(text: str) -> str:
    """The file as a program that drops Thrums's private section would leave it."""
    out, skipping = [], False
    for line in text.split("\r\n"):
        if line.startswith("["):
            skipping = line == "[PRIVATE THRUMS DRAFT]"
        if not skipping and line != "PRIVATE THRUMS DRAFT=true":
            out.append(line)
    return "\r\n".join(out)


def _minimal(**sections: str) -> str:
    listed = "".join(f"{name}=true\n" for name in sections)
    body = "".join(f"[{name}]\n{content}\n" for name, content in sections.items())
    return f"[WIF]\nVersion=1.1\n[CONTENTS]\n{listed}{body}"


BASE = {
    "WEAVING": "Shafts=4\nTreadles=4\nRising Shed=true",
    "WARP": "Threads=2",
    "WEFT": "Threads=2",
}


def test_a_hand_written_file_follows_the_spec() -> None:
    draft, notes = load_wif(WIF_DIR / "handwritten_no_shed.wif")
    assert (draft.num_ends, draft.num_picks, draft.num_shafts, draft.num_treadles) == (6, 4, 4, 4)
    assert draft.control_mode is ControlMode.TREADLE
    assert draft.loom.shed_type is ShedType.RISING  # no Rising Shed key (DECISIONS 2026-12-14)
    assert _rows(draft.threading) == [[1], [2], [3], [4], [1, 3], []]  # first duplicate wins
    assert _rows(draft.tieup) == [[1, 2], [2, 3], [3, 4], [1, 4]]
    assert _rows(draft.treadling) == [[1], [2], [], [4]]  # treadle 0 is unused
    assert [(e.color.r, e.color.g, e.color.b) for e in draft.palette] == [
        (255, 0, 0),
        (0, 0, 255),
    ]  # scaled from 0-999, in table order
    assert draft.warp_colors.tolist() == [0, 0, 1, 0, 0, 0]  # only the first number counts
    assert draft.weft_colors.tolist() == [1, 1, 1, 1]
    assert draft.meta.title == "Sample; twill"  # text keeps its semicolon
    assert draft.meta.author == "A. Weaver"
    assert draft.meta.notes == "first line\nsecond line"
    assert draft.sett_epcm is not None
    assert math.isclose(draft.sett_epcm, 1 / (0.05 * 2.54))  # 20 per inch
    assert draft.ppcm is None  # weft spacing varies
    assert notes == [
        "The file has a [WARP THICKNESS] section that [CONTENTS] does not list, so it was "
        "not used.",
        "Some lines appear twice (1); the first of each was used.",
        "This file doesn't say whether shafts rise or sink. Thrums assumed they rise. "
        "If the cloth looks inverted, use Draft > Flip Shed.",
        "The weft threads have different spacings, so the picks per cm was not set.",
    ]


def test_a_liftplan_file() -> None:
    draft, notes = load_wif(WIF_DIR / "handwritten_liftplan.wif")
    assert draft.control_mode is ControlMode.LIFTPLAN
    assert draft.loom.shed_type is ShedType.RISING
    assert draft.loom.num_treadles is None
    assert _rows(draft.liftplan) == [[1], [2]]
    assert compute_drawdown(draft).tolist() == [[True, False], [False, True]]
    assert draft.sett_epcm is None
    assert notes == [
        "The warp spacing is given in decipoints, a unit the WIF spec names but does not "
        "define, so the sett was not set."
    ]


def test_treadling_wins_over_a_liftplan() -> None:
    text = _minimal(
        **BASE,
        THREADING="1=1\n2=2",
        TIEUP="1=1\n2=2",
        TREADLING="1=1\n2=2",
        LIFTPLAN="1=3\n2=4",
    )
    draft, notes = read_wif(text)
    assert draft.control_mode is ControlMode.TREADLE
    assert "The file has a treadling and a liftplan; the treadling was used." in notes


def test_sections_count_only_when_listed() -> None:
    text = _minimal(**BASE, THREADING="1=1\n2=2").replace("THREADING=true\n", "THREADING=no\n")
    draft, notes = read_wif(text)
    assert not draft.threading.any()
    assert not any("THREADING" in n for n in notes)  # listed as false: no note about it


def test_multiple_treadles_per_pick_set_the_loom_limit() -> None:
    draft, _ = read_wif(_minimal(**BASE, TIEUP="1=1", TREADLING="1=1,2,3"))
    assert draft.loom.max_treadles_per_pick == 3


def test_two_color_drafts_without_a_table() -> None:
    sections = dict(BASE, WARP="Threads=2\nColor=1,0,0,255", WEFT="Threads=2\nColor=2,255,0,0")
    draft, _ = read_wif(_minimal(**sections))
    assert [(e.color.r, e.color.g, e.color.b) for e in draft.palette] == [(0, 0, 255), (255, 0, 0)]


@pytest.mark.parametrize(
    ("change", "message"),
    [
        (lambda t: t.replace("[WIF]", "[NOT WIF]"), r"not a WIF file"),
        (lambda t: t.replace("[CONTENTS]", "[OTHER]"), r"no \[CONTENTS\] section"),
        (lambda t: t.replace("THREADING]\n1=1", "THREADING]\n1=9"), "end 1 uses shaft 9, but"),
        (lambda t: t.replace("THREADING]\n1=1", "THREADING]\n3=1"), "line for end 3, but there"),
        (lambda t: t.replace("THREADING]\n1=1", "THREADING]\n1=x"), "'x' is not a whole number"),
        (lambda t: t.replace("Shafts=4", "Shafts=99"), "2 to 64 shafts; the file says 99"),
        (lambda t: t.replace("[WARP]\nThreads=2", "[WARP]\nThreads=-1"), "Threads must be"),
    ],
)
def test_clear_errors(change: object, message: str, tmp_path: Path) -> None:
    path = tmp_path / "bad.wif"
    path.write_text(change(_minimal(**BASE, THREADING="1=1\n2=2")))  # type: ignore[operator]
    with pytest.raises(DraftFormatError, match=message) as info:
        load_wif(path)
    assert str(info.value).startswith(f"{path} could not be read as a WIF file: ")


@pytest.mark.parametrize(
    ("value", "shed"),
    [
        ("true", ShedType.RISING),
        ("1", ShedType.RISING),
        ("false", ShedType.SINKING),
        ("no", ShedType.SINKING),
        ("off", ShedType.SINKING),
    ],
)
def test_an_explicit_rising_shed_line_is_followed(value: str, shed: ShedType) -> None:
    weaving = BASE["WEAVING"].replace("Rising Shed=true", f"Rising Shed={value}")
    draft, notes = read_wif(_minimal(**{**BASE, "WEAVING": weaving}))
    assert draft.loom.shed_type is shed
    assert notes == []


def test_a_missing_rising_shed_line_means_rising_with_a_plain_note() -> None:
    weaving = BASE["WEAVING"].replace("\nRising Shed=true", "")
    draft, notes = read_wif(_minimal(**{**BASE, "WEAVING": weaving}))
    assert draft.loom.shed_type is ShedType.RISING
    assert notes == [
        "This file doesn't say whether shafts rise or sink. Thrums assumed they rise. "
        "If the cloth looks inverted, use Draft > Flip Shed."
    ]


@pytest.mark.parametrize("shed", list(ShedType))
@pytest.mark.parametrize("name", DRAWDOWN_FIXTURES)
def test_export_always_writes_the_rising_shed_line(name: str, shed: ShedType) -> None:
    draft = load_fixture(name).draft
    draft.loom = dataclasses.replace(draft.loom, shed_type=shed)
    weaving = write_wif(draft).split("[WEAVING]\r\n")[1].split("\r\n\r\n")[0].split("\r\n")
    expected = "Rising Shed=true" if shed is ShedType.RISING else "Rising Shed=false"
    assert weaving.count(expected) == 1
    assert sum(line.lower().startswith("rising shed") for line in weaving) == 1
    # A program that drops our private section still gets the shed right.
    back, _ = read_wif(_without_private(write_wif(draft)))
    assert back.loom.shed_type is shed
    assert np.array_equal(compute_drawdown(back), compute_drawdown(draft))


def test_the_header_and_contents_follow_the_spec() -> None:
    text = write_wif(load_fixture("twill_2_2").draft)
    assert "\r\n" in text
    head = text.split("\r\n\r\n")[0].split("\r\n")
    assert head == [
        "[WIF]",
        "Version=1.1",
        "Date=April 20, 1997",
        "Developers=wif@mhsoft.com",
        "Source Program=Thrums",
        f"Source Version={thrums.__version__}",
    ]
    sections = re.findall(r"^\[([^\]]+)\]", text, flags=re.MULTILINE)
    contents = text.split("[CONTENTS]\r\n")[1].split("\r\n\r\n")[0].split("\r\n")
    assert sorted(contents) == sorted(f"{s}=true" for s in sections if s not in ("WIF", "CONTENTS"))
    for line in text.split("[PRIVATE THRUMS DRAFT]")[1].splitlines()[1:]:
        assert not line.lstrip().startswith("[")  # so other programs can skip it


@pytest.mark.parametrize("name", DRAWDOWN_FIXTURES)
def test_fixtures_survive_without_the_private_section(name: str) -> None:
    draft = load_fixture(name).draft
    back, notes = read_wif(_without_private(write_wif(draft)))
    assert np.array_equal(compute_drawdown(back), compute_drawdown(draft))
    for grid in ("threading", "tieup", "treadling", "liftplan"):
        assert np.array_equal(getattr(back, grid), getattr(draft, grid))
    assert notes == []


@settings(max_examples=60, deadline=None)
@given(drafts())
def test_round_trip_is_exact(draft: Draft) -> None:
    back, notes = read_wif(write_wif(draft))
    assert back == draft
    assert notes == []


@settings(max_examples=60, deadline=None)
@given(drafts())
def test_other_programs_see_the_weave_colors_and_spacing(draft: Draft) -> None:
    back, _ = read_wif(_without_private(write_wif(draft)))
    assert np.array_equal(compute_drawdown(back), compute_drawdown(draft))
    rgb = [(e.color.r, e.color.g, e.color.b) for e in draft.palette]
    assert [rgb[i] for i in draft.warp_colors] == [
        (back.palette[i].color.r, back.palette[i].color.g, back.palette[i].color.b)
        for i in back.warp_colors
    ]
    for ours, theirs in ((draft.sett_epcm, back.sett_epcm), (draft.ppcm, back.ppcm)):
        if ours is None:
            assert theirs is None
        else:
            assert theirs is not None
            assert math.isclose(ours, theirs, rel_tol=1e-5)


def test_the_drawing_and_yarns_come_back_and_edits_elsewhere_are_noticed() -> None:
    drawn = start_drawing(load_fixture("point_twill").draft)
    text = write_wif(drawn)
    assert read_wif(text)[0] == drawn
    edited = text.replace("[THREADING]\r\n1=1\r\n", "[THREADING]\r\n1=2\r\n")
    assert edited != text
    back, notes = read_wif(edited)
    assert back.drawing is None
    assert notes == [
        "The file was changed after Thrums wrote it, so the loom, yarns and other details "
        "only Thrums keeps were not used."
    ]
    assert "Title=Point twill\r\n" in text
    retitled = text.replace("Title=Point twill\r\n", "Title=Renamed\r\n")
    assert read_wif(retitled)[0].meta.title == "Renamed"  # the standard text wins


def test_wif_is_a_registered_format(tmp_path: Path) -> None:
    assert isinstance(format_for_path(Path("x.WIF")), WifFormat)
    path = tmp_path / "out.wif"
    draft = load_fixture("twill_2_2").draft
    save_wif(draft, path)
    assert WifFormat().load(path) == draft
    assert PRIVATE_SECTION in path.read_text()
