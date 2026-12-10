"""One violating and one non-violating case per rule (SPEC 6.3), plus helpers."""

from __future__ import annotations

import dataclasses

import numpy as np
import pytest
from hypothesis import given
from hypothesis import strategies as st

from tests.helpers import load_fixture, make_draft
from tests.strategies import treadle_drafts
from thrums.core.loom import LoomProfile, LoomType
from thrums.core.model import ControlMode, Draft, Quadrant, ShedType
from thrums.core.validate import (
    INFORMATIONAL_RULES,
    Severity,
    ValidationConfig,
    Violation,
    format_indices,
    has_hard,
    repeat_length,
    validate,
)

JACK4 = LoomProfile.of_type(LoomType.FLOOR_JACK, 4, 4, name="jack", max_treadles_per_pick=2)
TABLE4 = LoomProfile.of_type(LoomType.TABLE, 4, name="table")
STRAIGHT = [[1], [2], [3], [4]]
TWILL = [[1, 2], [2, 3], [3, 4], [4, 1]]


def rules(violations: list[Violation]) -> set[str]:
    return {v.rule for v in violations}


def only(violations: list[Violation], rule: str) -> Violation:
    found = [v for v in violations if v.rule == rule]
    assert len(found) == 1, violations
    return found[0]


def twill(loom: LoomProfile = JACK4) -> Draft:
    if loom.control_mode is ControlMode.LIFTPLAN:
        return make_draft(loom, STRAIGHT, liftplan=TWILL)
    return make_draft(loom, STRAIGHT, tieup=TWILL, treadling=STRAIGHT)


def test_clean_twill_has_no_violations() -> None:
    assert validate(twill()) == []
    assert validate(twill(TABLE4)) == []


# ---------------------------------------------------------------- HARD


def test_shaft_out_of_range() -> None:
    d = make_draft(
        LoomProfile.of_type(LoomType.FLOOR_JACK, 6, 4),
        [[1], [5], [6], [5]],
        tieup=TWILL,
        treadling=STRAIGHT,
    )
    v = only(validate(d, JACK4), "shaft_out_of_range")
    assert v.severity is Severity.HARD
    assert v.location.quadrant is Quadrant.THREADING
    assert v.location.rows == (1, 2, 3)
    assert v.location.cols == (4, 5)
    assert v.message == "Threading uses shafts 5-6 (ends 2-4), but the loom has 4 shafts."
    assert "shaft_out_of_range" not in rules(validate(d))


def test_shaft_out_of_range_in_liftplan() -> None:
    big = LoomProfile.of_type(LoomType.TABLE, 8)
    d = make_draft(big, STRAIGHT, liftplan=[[1], [7], [2], [3]])
    v = only(validate(d, TABLE4), "shaft_out_of_range")
    assert v.location.quadrant is Quadrant.LIFTPLAN
    assert v.location.rows == (1,)
    assert v.message == "Liftplan uses shaft 7 (pick 2), but the loom has 4 shafts."


def test_shaft_out_of_range_in_tieup() -> None:
    big = LoomProfile.of_type(LoomType.FLOOR_JACK, 8, 4)
    d = make_draft(big, STRAIGHT, tieup=[[1], [2], [8], [3]], treadling=STRAIGHT)
    v = only(validate(d, JACK4), "shaft_out_of_range")
    assert v.location.quadrant is Quadrant.TIEUP
    assert v.location.rows == (2,)  # treadle 3
    assert v.location.cols == (7,)  # shaft 8


def test_treadle_out_of_range() -> None:
    six = LoomProfile.of_type(LoomType.FLOOR_JACK, 4, 6)
    d = make_draft(six, STRAIGHT, tieup=[*TWILL, [1], [2]], treadling=[[1], [6], [2], [5]])
    found = [v for v in validate(d, JACK4) if v.rule == "treadle_out_of_range"]
    # Both the treadling and the tie-up use treadles 5 and 6.
    assert {v.location.quadrant for v in found} == {Quadrant.TREADLING, Quadrant.TIEUP}
    v = next(v for v in found if v.location.quadrant is Quadrant.TREADLING)
    assert v.severity is Severity.HARD
    assert v.message == "Treadling uses treadles 5-6 (picks 2, 4), but the loom has 4 treadles."
    assert "treadle_out_of_range" not in rules(validate(d))


def test_tieup_marks_on_missing_treadle_are_out_of_range() -> None:
    six = LoomProfile.of_type(LoomType.FLOOR_JACK, 4, 6)
    d = make_draft(six, STRAIGHT, tieup=[*TWILL, [], [3]], treadling=STRAIGHT)
    v = only(validate(d, JACK4), "treadle_out_of_range")
    assert v.location.quadrant is Quadrant.TIEUP
    assert v.location.rows == (5,)
    assert v.location.cols == (2,)


def test_treadles_per_pick() -> None:
    one_foot = dataclasses.replace(JACK4, max_treadles_per_pick=1)
    d = make_draft(JACK4, STRAIGHT, tieup=TWILL, treadling=[[1], [1, 3], [2], [2, 4]])
    assert "treadles_per_pick" not in rules(validate(d))
    v = only(validate(d, one_foot), "treadles_per_pick")
    assert v.severity is Severity.HARD
    assert v.location.rows == (1, 3)
    assert v.message == "Picks 2, 4 press more than 1 treadle at once; this loom allows 1."


def test_has_hard() -> None:
    six = LoomProfile.of_type(LoomType.FLOOR_JACK, 6, 4)
    d = make_draft(six, [[6]] * 4, tieup=TWILL, treadling=STRAIGHT)
    assert has_hard(validate(d, JACK4))
    assert not has_hard(validate(d))


# ---------------------------------------------------------------- SOFT


def test_unbalanced_shed() -> None:
    cb = LoomProfile.of_type(LoomType.FLOOR_COUNTERBALANCE, 8, 4, max_treadles_per_pick=2)
    threading = [[i] for i in range(1, 9)]
    balanced = make_draft(
        cb, threading, tieup=[[1, 2, 3, 4], [5, 6, 7, 8], [1, 3, 5], [2]], treadling=[[1], [2], [3]]
    )
    assert "unbalanced_shed" not in rules(validate(balanced))
    lopsided = make_draft(
        cb,
        threading,
        tieup=[[1, 2, 3, 4], [5, 6, 7, 8], [1, 3, 5], [2]],
        treadling=[[1], [4], [2], [4]],
    )
    v = only(validate(lopsided), "unbalanced_shed")
    assert v.severity is Severity.SOFT
    assert v.location.rows == (1, 3)
    assert v.location.quadrant is Quadrant.TREADLING
    # Only counterbalance looms care.
    assert "unbalanced_shed" not in rules(
        validate(lopsided, dataclasses.replace(cb, loom_type=LoomType.FLOOR_JACK))
    )


def test_unbalanced_shed_threshold_is_configurable() -> None:
    cb = LoomProfile.of_type(LoomType.FLOOR_COUNTERBALANCE, 8, 4)
    d = make_draft(
        cb, [[i] for i in range(1, 9)], tieup=[[1, 2], [], [], []], treadling=[[1]]
    )  # 2 of 8 up: 2 away from half
    assert "unbalanced_shed" not in rules(validate(d))
    strict = ValidationConfig(unbalanced_shed_tolerance=0.2)
    assert "unbalanced_shed" in rules(validate(d, config=strict))


def test_dobby_bars_exceeded() -> None:
    dobby = LoomProfile.of_type(LoomType.DOBBY_MECHANICAL, 4, max_dobby_bars=4)
    # 2/2 twill repeated three times: repeat of 4 picks needs 4 bars.
    fits = make_draft(dobby, STRAIGHT, liftplan=TWILL * 3)
    assert "dobby_bars_exceeded" not in rules(validate(fits))
    # Twill then reversed twill: 8 picks before it repeats, but only 4 distinct rows.
    rows = TWILL + TWILL[::-1]
    long = make_draft(dobby, STRAIGHT, liftplan=rows * 2)
    v = only(validate(long), "dobby_bars_exceeded")
    assert v.message == (
        "The lift sequence repeats every 8 picks, so the chain needs 8 bars; this loom has 4."
    )
    # Ending on the first row again: 7 bars weave all 8 picks.
    assert (
        "needs 7 bars"
        in only(validate(make_draft(dobby, STRAIGHT, liftplan=rows)), "dobby_bars_exceeded").message
    )
    no_repeat = make_draft(dobby, STRAIGHT, liftplan=[*TWILL, [1, 3]])
    assert (
        "does not repeat within its 5 picks"
        in only(validate(no_repeat), "dobby_bars_exceeded").message
    )
    computer = dataclasses.replace(dobby, loom_type=LoomType.DOBBY_COMPUTER, max_dobby_bars=None)
    assert "dobby_bars_exceeded" not in rules(validate(long, computer))


def test_width_exceeded() -> None:
    loom = dataclasses.replace(JACK4, weaving_width_cm=60.0)
    d = make_draft(loom, STRAIGHT * 100, tieup=TWILL, treadling=STRAIGHT)  # 400 ends
    assert "width_exceeded" not in rules(validate(d))  # sett unknown
    d.sett_epcm = 8.0  # 50 cm
    assert "width_exceeded" not in rules(validate(d))
    d.sett_epcm = 5.0  # 80 cm
    v = only(validate(d), "width_exceeded")
    assert v.message == (
        "The warp is 80.0 cm wide in the reed (400 ends at 5 ends per cm), "
        "but the loom weaves up to 60 cm."
    )
    assert "width_exceeded" not in rules(validate(d, JACK4))  # width unknown


def test_heddles_exceeded() -> None:
    loom = dataclasses.replace(JACK4, heddles_per_shaft=(3, 3, 1, 3))
    d = make_draft(loom, [[1], [2], [3], [3], [4]], tieup=TWILL, treadling=STRAIGHT)
    v = only(validate(d), "heddles_exceeded")
    assert v.location.cols == (2,)
    assert v.message == "Shaft 3 needs more heddles than it has (shaft 3: 2 ends, 1 heddles)."
    roomy = dataclasses.replace(JACK4, heddles_per_shaft=(3, 3, 3, 3))
    assert "heddles_exceeded" not in rules(validate(d, roomy))


def test_end_never_interlaces() -> None:
    # Shaft 3 is on no treadle, so end 3 stays down on every pick.
    d = make_draft(JACK4, STRAIGHT, tieup=[[1, 2], [2, 4], [4, 1], [1, 2]], treadling=STRAIGHT)
    v = only(validate(d), "end_never_interlaces")
    assert v.location.quadrant is Quadrant.DRAWDOWN
    assert v.location.cols == (2,)
    always_up = make_draft(JACK4, [[1, 2, 3, 4], [2], [3], [4]], tieup=TWILL, treadling=STRAIGHT)
    assert only(validate(always_up), "end_never_interlaces").location.cols == (0,)
    assert "end_never_interlaces" not in rules(validate(twill()))


def test_blank_ends_and_picks_are_a_note_not_a_warning() -> None:
    """DECISIONS 2026-12-10: not drafted yet is not a mistake."""
    blank = Draft.new(JACK4, 40, 40)
    found = validate(blank)
    assert rules(found) == {"not_drafted", "unused_shaft", "unused_treadle"}
    assert rules(found) <= INFORMATIONAL_RULES
    assert only(found, "not_drafted").message == "Not drafted yet: ends 1-40 and picks 1-40."
    # An unthreaded end and a pick pressing no treadle are blank, not broken.
    d = make_draft(JACK4, [[1], [2], [], [4]], tieup=TWILL, treadling=[[1], [], [3], [4]])
    found = validate(d)
    assert only(found, "not_drafted").message == "Not drafted yet: end 3 and pick 2."
    assert not {"end_never_interlaces", "pick_no_interlace"} & rules(found)
    assert "not_drafted" not in rules(validate(twill()))


def test_interlacing_is_judged_on_drafted_picks_once_there_are_two() -> None:
    one = make_draft(JACK4, STRAIGHT, tieup=TWILL, treadling=[[1], [], [], []])
    assert "end_never_interlaces" not in rules(validate(one))  # every end is "always" up or down
    # Treadles 1 and 4 lift shafts 1-2 and 4,1: end 1 is up on both drafted picks and end 3
    # down on both. Blank picks 3-4 do not count as "down" for end 1.
    two = make_draft(JACK4, STRAIGHT, tieup=TWILL, treadling=[[1], [4], [], []])
    assert only(validate(two), "end_never_interlaces").location.cols == (0, 2)


def test_pick_no_interlace() -> None:
    d = make_draft(
        JACK4, STRAIGHT, tieup=[[1, 2], [1, 2, 3, 4], [3, 4], []], treadling=[[1], [4], [2], [3]]
    )
    found = [v for v in validate(d) if v.rule == "pick_no_interlace"]
    assert {v.location.rows for v in found} == {(1,), (2,)}
    assert {v.message for v in found} == {
        "Pick 2 raises no shafts, so the weft does not interlace.",
        "Pick 3 raises every shaft, so the weft does not interlace.",
    }
    assert "pick_no_interlace" not in rules(validate(twill()))


def test_pick_no_interlace_respects_sinking_shed() -> None:
    sink = LoomProfile("s", LoomType.CUSTOM, 4, None, ControlMode.LIFTPLAN, ShedType.SINKING)
    d = make_draft(sink, STRAIGHT, liftplan=[[1, 2, 3, 4], [1, 3]])  # all sink: none raised
    assert "raises no shafts" in only(validate(d), "pick_no_interlace").message
    assert only(validate(d), "pick_no_interlace").location.rows == (0,)


def test_unused_shaft_and_treadle() -> None:
    d = make_draft(JACK4, [[1], [2], [1], [2]], tieup=[[1], [2], [], []], treadling=[[1], [2]])
    found = validate(d)
    assert only(found, "unused_shaft").location.cols == (2, 3)
    assert only(found, "unused_shaft").message == "Shafts 3-4 have no ends threaded."
    assert only(found, "unused_treadle").message == "Treadles 3-4 are never used."
    assert {"unused_shaft", "unused_treadle"} <= INFORMATIONAL_RULES
    assert not {"unused_shaft", "unused_treadle"} & rules(validate(twill()))


def test_loom_type_custom_reminder() -> None:
    custom = LoomProfile("mine", LoomType.CUSTOM, 4, 4, ControlMode.TREADLE, ShedType.RISING)
    v = only(validate(twill(custom)), "loom_type_custom")
    assert v.severity is Severity.SOFT
    assert "loom_type_custom" in INFORMATIONAL_RULES
    assert "loom_type_custom" not in rules(validate(twill()))


def test_hard_rules_come_first() -> None:
    six = LoomProfile("x", LoomType.CUSTOM, 6, 4, ControlMode.TREADLE, ShedType.RISING)
    d = make_draft(six, [[6], [], [1], [2]], tieup=TWILL, treadling=STRAIGHT)
    found = validate(d, dataclasses.replace(six, num_shafts=4))
    severities = [v.severity for v in found]
    assert severities == sorted(severities, key=lambda s: s is Severity.SOFT)
    assert found[0].severity is Severity.HARD


def test_messages_have_no_em_dashes() -> None:
    d = make_draft(JACK4, [[1], [], [1], [1]], tieup=[[1], [], [], []], treadling=[[1], []])
    for v in validate(d, dataclasses.replace(JACK4, max_treadles_per_pick=1)):
        assert "—" not in v.message


@given(treadle_drafts())
def test_random_drafts_never_violate_hard_rules_on_their_own_loom(draft: Draft) -> None:
    assert not has_hard(validate(draft))


# ---------------------------------------------------------------- helpers


@pytest.mark.parametrize(
    ("indices", "text"),
    [
        ([0], "1"),
        ([0, 1, 2, 5], "1-3, 6"),
        ([5, 0, 1], "1-2, 6"),
        ([3, 3], "4"),
        (list(range(0, 40, 2)), "1, 3, 5, 7, 9, 11, 13, 15, and 12 more"),
    ],
)
def test_format_indices(indices: list[int], text: str) -> None:
    assert format_indices(indices) == text


@pytest.mark.parametrize(
    ("pattern", "period"),
    [
        ("", 0),
        ("A", 1),
        ("AAAA", 1),
        ("ABAB", 2),
        ("ABCAB", 3),
        ("ABCD", 4),
        ("ABBA", 3),
        ("ABCABCABC", 3),
    ],
)
def test_repeat_length(pattern: str, period: int) -> None:
    rows = np.array(
        [[c == "A", c == "B", c == "C", c == "D"] for c in pattern], dtype=np.bool_
    ).reshape(len(pattern), 4)
    assert repeat_length(rows) == period


@given(st.lists(st.integers(0, 3), min_size=1, max_size=12), st.integers(1, 5))
def test_repeat_length_of_repeated_pattern(unit: list[int], times: int) -> None:
    seq = unit * times
    rows = np.eye(4, dtype=np.bool_)[seq]
    assert repeat_length(rows) <= len(unit)


def test_fixture_twill_on_its_loom_is_clean_apart_from_notes() -> None:
    found = validate(load_fixture("twill_2_2_sinking").draft)
    assert rules(found) <= {"loom_type_custom"}
