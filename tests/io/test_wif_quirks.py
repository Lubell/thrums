"""WIF files as other programs really write them: odd, partial or damaged parts.

Each case either reads sensibly with a plain note, or fails with an error that says
which line is wrong. Nothing here may crash or quietly read the wrong cloth.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest

from tests.helpers import load_fixture
from thrums.core.drawdown import compute_drawdown
from thrums.core.model import ControlMode, ShedType, default_palette
from thrums.io.base import DraftFormatError
from thrums.io.wif import PRIVATE_SECTION, WifFormat, load_wif, read_wif, write_wif

NO_SHED_NOTE = (
    "This file doesn't say whether shafts rise or sink. Thrums assumed they rise. "
    "If the cloth looks inverted, use Draft > Flip Shed."
)


def wif(**sections: str) -> str:
    listed = "".join(f"{name}=true\n" for name in sections)
    body = "".join(f"[{name}]\n{content}\n" for name, content in sections.items())
    return f"[WIF]\nVersion=1.1\n[CONTENTS]\n{listed}{body}"


BASE = {
    "WEAVING": "Shafts=4\nTreadles=4\nRising Shed=true",
    "WARP": "Threads=4",
    "WEFT": "Threads=4",
    "THREADING": "1=1\n2=2\n3=3\n4=4",
    "TIEUP": "1=1,2\n2=2,3\n3=3,4\n4=4,1",
    "TREADLING": "1=1\n2=2\n3=3\n4=4",
}


def read(**changes: str) -> tuple[object, list[str]]:
    return read_wif(wif(**{**BASE, **changes}))


def _rgb(draft: object, i: int) -> tuple[int, int, int]:
    c = draft.palette[i].color  # type: ignore[attr-defined]
    return (c.r, c.g, c.b)


# ---------------------------------------------------------------- the INI layer


def test_a_section_header_without_its_bracket_is_ignored_with_its_lines() -> None:
    text = wif(**BASE) + "[TREADLING\n1=4\n"  # the stray lines must not land in [TREADLING]
    draft, notes = read_wif(text)
    assert draft.treadling[0].tolist() == [True, False, False, False]
    assert notes == []


def test_a_repeated_section_is_merged_and_noted() -> None:
    text = wif(**BASE) + "[WEAVING]\nShafts=8\n"
    draft, notes = read_wif(text)
    assert draft.num_shafts == 4  # the first line of each key counts
    assert notes == ["Some lines appear twice ([WEAVING], shafts); the first of each was used."]


@pytest.mark.parametrize("value", ["maybe", "", "2"])
def test_an_unreadable_rising_shed_value_counts_as_missing(value: str) -> None:
    draft, notes = read(WEAVING=f"Shafts=4\nTreadles=4\nRising Shed={value}")
    assert draft.loom.shed_type is ShedType.RISING  # type: ignore[attr-defined]
    assert notes == [NO_SHED_NOTE]


def test_files_from_older_windows_programs_are_read_as_windows_text(tmp_path: Path) -> None:
    text = wif(**BASE, TEXT="Title=Café towel")
    path = tmp_path / "old.wif"
    path.write_bytes(text.encode("cp1252"))  # not valid UTF-8
    draft, _ = load_wif(path)
    assert draft.meta.title == "Café towel"


def test_a_utf8_byte_order_mark_is_skipped(tmp_path: Path) -> None:
    path = tmp_path / "bom.wif"
    path.write_bytes(b"\xef\xbb\xbf" + wif(**BASE).encode("utf-8"))
    draft, _ = load_wif(path)
    assert draft.num_ends == 4


def test_a_missing_file_names_the_file(tmp_path: Path) -> None:
    with pytest.raises(DraftFormatError, match=r"nope\.wif"):
        load_wif(tmp_path / "nope.wif")


# ---------------------------------------------------------------- numbers and sections


def test_a_blank_treadles_value_with_a_liftplan_is_fine() -> None:
    changes = {"WEAVING": "Shafts=4\nTreadles=\nRising Shed=1", "LIFTPLAN": "1=1,2\n2=2,3"}
    text = wif(**{k: v for k, v in {**BASE, **changes}.items() if k not in ("TIEUP", "TREADLING")})
    draft, notes = read_wif(text)
    assert draft.control_mode is ControlMode.LIFTPLAN
    assert notes == []


def test_newer_wif_versions_are_read_with_a_note() -> None:
    draft, notes = read_wif(wif(**BASE).replace("Version=1.1", "Version=2.0"))
    assert draft.num_ends == 4
    assert notes == [
        "The file is WIF version 2; Thrums reads version 1.1, so parts of it may have been skipped."
    ]


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"WIF_VERSION": "abc"}, r"\[WIF\] Version: 'abc' is not a number"),
        ({"WARP": "Threads=4\nSpacing=-0.1\nUnits=Inches"}, r"\[WARP\] Spacing must be 0 or more"),
        ({"WARP": "Threads=4\nSpacing=inf\nUnits=Inches"}, r"\[WARP\] Spacing must be 0 or more"),
        ({"THREADING": "1=1\nfirst=2"}, r"\[THREADING\] has a line 'first', expected a number"),
        ({"THREADING": "1=1\n9=2"}, r"\[THREADING\] has a line for end 9, but there are 4"),
        ({"WEAVING": "Shafts=4\nTreadles=0\nRising Shed=1"}, r"Treadles is 0"),
        ({"WEAVING": "Shafts=4\nTreadles=4\nRising Shed=1", "TIEUP": "1=7"}, r"uses shaft 7"),
    ],
)
def test_bad_values_are_errors_that_name_the_line(changes: dict[str, str], message: str) -> None:
    sections = {**BASE, **{k: v for k, v in changes.items() if k != "WIF_VERSION"}}
    text = wif(**sections)
    if "WIF_VERSION" in changes:
        text = text.replace("Version=1.1", f"Version={changes['WIF_VERSION']}")
    with pytest.raises(DraftFormatError, match=message):
        read_wif(text)


def test_a_missing_required_section_is_named() -> None:
    sections = {k: v for k, v in BASE.items() if k != "WEAVING"}
    with pytest.raises(DraftFormatError, match=r"it has no \[WEAVING\] section"):
        read_wif(wif(**sections))


def test_a_zero_spacing_leaves_the_sett_unset() -> None:
    draft, notes = read(WARP="Threads=4\nSpacing=0\nUnits=Centimeters")
    assert draft.sett_epcm is None  # type: ignore[attr-defined]
    assert notes == []


# ---------------------------------------------------------------- colors


def test_a_color_table_without_a_range_is_read_as_0_to_255() -> None:
    draft, notes = read(**{"COLOR TABLE": "1=255,0,0\n2=0,0,255", "WARP": "Threads=4\nColor=2"})
    assert _rgb(draft, 1) == (0, 0, 255)
    assert draft.warp_colors.tolist() == [1, 1, 1, 1]  # type: ignore[attr-defined]
    assert notes == ["The color palette gives no range, so colors were read as 0 to 255."]


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"COLOR PALETTE": "Range=255,0", "COLOR TABLE": "1=1,2,3"}, r"Range must be two"),
        ({"COLOR PALETTE": "Range=0,255", "COLOR TABLE": "1=1,2"}, r"must be three numbers"),
        ({"COLOR PALETTE": "Range=0,255", "COLOR TABLE": "1=1,2,300"}, r"outside the palette"),
        (
            {"COLOR PALETTE": "Range=0,255", "COLOR TABLE": "1=1,2,3", "WARP COLORS": "2=5"},
            r"\[WARP COLORS\] 2 uses color 5, which the color table lacks",
        ),
    ],
)
def test_broken_colors_are_errors_that_name_the_line(changes: dict[str, str], message: str) -> None:
    with pytest.raises(DraftFormatError, match=message):
        read(**changes)


def test_an_empty_color_table_gives_the_default_colors() -> None:
    draft, _ = read(**{"COLOR PALETTE": "Range=0,255", "COLOR TABLE": ""})
    assert draft.palette == default_palette()  # type: ignore[attr-defined]


def test_blank_color_lines_keep_the_default_color() -> None:
    colors = {
        "COLOR PALETTE": "Range=0,255",
        "COLOR TABLE": "1=10,10,10\n2=200,200,200",
        "WARP": "Threads=4\nColor=",  # no number: the first table color
        "WARP COLORS": "1=2\n2=",
    }
    draft, _ = read(**colors)
    assert draft.warp_colors.tolist() == [1, 0, 0, 0]  # type: ignore[attr-defined]


def test_two_colors_out_of_range_fall_back_to_the_default_colors() -> None:
    draft, _ = read(WARP="Threads=4\nColor=1,999,0,0", WEFT="Threads=4\nColor=2,0,0,999")
    assert draft.palette == default_palette()  # type: ignore[attr-defined]


# ---------------------------------------------------------------- the private section


def _private_lines(text: str) -> list[str]:
    return text.split(f"[{PRIVATE_SECTION}]\r\n")[1].split("\r\n\r\n")[0].split("\r\n")


def test_a_damaged_private_section_falls_back_to_the_standard_sections() -> None:
    draft = load_fixture("point_twill").draft
    text = write_wif(draft)
    first = _private_lines(text)[0]
    text = text.replace(first, first[:-5], 1)  # a cut-off line: not valid JSON any more
    back, notes = read_wif(text)
    assert np.array_equal(compute_drawdown(back), compute_drawdown(draft))
    assert len(notes) == 1
    assert notes[0].startswith("Thrums's own details in the file could not be read")


@pytest.mark.parametrize(
    "edit",
    [
        ("Threads=6", "Threads=7"),  # an end added by another program
        ("Shafts=4", "Shafts=5"),
        ("Rising Shed=true", "Rising Shed=false"),
    ],
)
def test_edits_by_another_program_win_over_the_private_section(edit: tuple[str, str]) -> None:
    draft = load_fixture("point_twill").draft
    text = write_wif(draft).replace(*edit, 1)
    back, notes = read_wif(text)
    assert notes == [
        "The file was changed after Thrums wrote it, so the loom, yarns and other details "
        "only Thrums keeps were not used."
    ]
    assert back.loom.name.endswith("from a WIF file")


def test_the_liftplan_private_section_checks_the_liftplan() -> None:
    draft = load_fixture("twill_2_2_liftplan").draft
    text = write_wif(draft)
    lift = text.split("[LIFTPLAN]\r\n")[1].split("\r\n")[0]
    back, notes = read_wif(text.replace(lift, "1=1", 1))
    assert len(notes) == 1
    assert back.liftplan[0].tolist() == [True, False, False, False]


def test_long_notes_with_spaces_survive_the_private_section() -> None:
    draft = load_fixture("twill_2_2").draft
    draft.meta.notes = ("word " * 400).strip()  # long enough to be split over many lines
    back, notes = read_wif(write_wif(draft))
    assert notes == []
    assert back.meta.notes == draft.meta.notes
    values = [line.split("=", 1)[1] for line in _private_lines(write_wif(draft)) if "=" in line]
    assert len(values) > 1
    assert all(v == v.strip() for v in values)  # readers strip values; nothing may be lost
    json.loads("".join(values))


def test_wif_format_save_writes_a_file_it_can_read(tmp_path: Path) -> None:
    draft = load_fixture("point_twill").draft
    path = tmp_path / "out.wif"
    WifFormat().save(draft, path)
    assert WifFormat().load(path) == draft
