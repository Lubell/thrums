"""Stage 14: loom card contents and plain text (``thrums/cards.py``)."""

from __future__ import annotations

import dataclasses

import numpy as np
from hypothesis import given, settings
from hypothesis import strategies as st

from thrums.cards import (
    MIN_MARKED_REPEAT,
    Sequence,
    Step,
    cards_text,
    end_text,
    loom_cards,
    mark_text,
    repeat_text,
)
from thrums.core.drawcloth import start_drawing
from thrums.core.loom import LoomProfile, LoomType
from thrums.core.model import ControlMode, Draft, ShedType


def _draft(
    ends: int = 18,
    picks: int = 10,
    *,
    mode: ControlMode = ControlMode.TREADLE,
    shed: ShedType = ShedType.RISING,
    loom_type: LoomType = LoomType.FLOOR_JACK,
) -> Draft:
    treadles = 4 if mode is ControlMode.TREADLE else None
    if mode is ControlMode.LIFTPLAN:
        loom_type = LoomType.DOBBY_COMPUTER
    loom = LoomProfile("Test loom", loom_type, 4, treadles, mode, shed)
    d = Draft.new(loom, ends, picks)
    d.threading[np.arange(ends), np.arange(ends) % 4] = True
    if mode is ControlMode.TREADLE:
        for t in range(4):
            d.tieup[t, [t, (t + 1) % 4]] = True
        d.treadling[np.arange(picks), np.arange(picks) % 4] = True
    else:
        for p in range(picks):
            d.liftplan[p, [p % 4, (p + 1) % 4]] = True
    return d


def test_every_end_and_pick_is_listed_with_its_shafts_and_treadles() -> None:
    d = _draft()
    d.threading[5, 2] = True  # end 6 on shafts 2 and 3
    d.threading[7] = False  # end 8 unthreaded
    d.treadling[3] = False  # pick 4 blank
    d.treadling[6, 0] = True  # pick 7 on treadles 1 and 3
    cards = loom_cards(d)
    assert [s.number for s in cards.threading.steps] == list(range(1, 19))
    assert cards.threading.steps[5].items == (2, 3)
    assert end_text(cards.threading.steps[5]) == "2+3"
    assert end_text(cards.threading.steps[7]) == "-"
    assert cards.treadling.steps[3].items == ()
    assert cards.treadling.steps[6].items == (1, 3)
    text = cards_text(cards)
    assert "Pick 4   none" in text
    assert "Pick 7   1, 3" in text
    assert cards.tieup[0].shafts == (1, 2)


def test_header_and_tieup_wording() -> None:
    d = _draft()
    d.meta.title = "Rosepath"
    text = cards_text(loom_cards(d))
    lines = text.splitlines()
    assert lines[0] == "Rosepath"
    assert lines[2] == "18 ends, 10 picks"
    assert "TIE-UP: THE SHAFTS EACH TREADLE RAISES" in lines
    assert "Treadle 1: 1, 2" in lines
    sinking = cards_text(loom_cards(_draft(shed=ShedType.SINKING)))
    assert "TIE-UP: THE SHAFTS EACH TREADLE LOWERS" in sinking.splitlines()


def test_countermarch_tieup_names_both_directions() -> None:
    cards = loom_cards(_draft(loom_type=LoomType.FLOOR_COUNTERMARCH))
    text = cards_text(cards)
    assert "TIE-UP: WHAT EACH TREADLE DOES" in text
    assert "Treadle 1: raises 1, 2; lowers 3, 4" in text
    sinking = cards_text(
        loom_cards(_draft(loom_type=LoomType.FLOOR_COUNTERMARCH, shed=ShedType.SINKING))
    )
    assert "Treadle 1: lowers 1, 2; raises 3, 4" in sinking


def test_liftplan_cards_list_shafts_and_no_tieup() -> None:
    cards = loom_cards(_draft(mode=ControlMode.LIFTPLAN))
    assert cards.tieup == ()
    assert cards.treadling_item == "shaft"
    assert cards.treadling.steps[0].items == (1, 2)
    text = cards_text(cards)
    assert "TIE-UP" not in text
    assert "LIFTPLAN: THE SHAFTS TO RAISE FOR EACH PICK, PICK 1 FIRST" in text
    sinking = cards_text(loom_cards(_draft(mode=ControlMode.LIFTPLAN, shed=ShedType.SINKING)))
    assert "LIFTPLAN: THE SHAFTS TO LOWER FOR EACH PICK, PICK 1 FIRST" in sinking


def test_repeats_are_marked_at_each_start() -> None:
    cards = loom_cards(_draft(ends=18, picks=10))
    assert cards.threading.period == 4
    marks = cards.treadling.marks()
    assert [(m.index, m.first, m.last, m.partial) for m in marks] == [
        (1, 1, 4, False),
        (2, 5, 8, False),
        (3, 9, 10, True),
    ]
    assert mark_text(marks[2], "picks") == "Repeat 3 of 3 (part): picks 9-10"
    text = cards_text(cards)
    assert "Repeats every 4 picks, 2 times and 2 picks more." in text
    assert "Repeats every 4 ends, 4 times and 2 ends more." in text
    assert "-- Repeat 2 of 3: picks 5-8 --" in text
    # Threading lines break where a repeat starts, so each line is one repeat here.
    assert "Ends 1-4    1 2 3 4" in text
    assert "-- Repeat 5 of 5 (part): ends 17-18 --" in text


def test_short_repeats_are_summed_up_not_marked() -> None:
    d = _draft(ends=4, picks=12)
    d.treadling[:] = False
    d.treadling[np.arange(12), np.arange(12) % 2] = True  # tabby: every 2 picks
    cards = loom_cards(d)
    assert cards.treadling.period == 2 < MIN_MARKED_REPEAT
    assert cards.treadling.marks() == []
    text = cards_text(cards)
    assert "Repeats every 2 picks, 6 times." in text
    assert "-- Repeat" not in text.split("TREADLING")[1]


def test_no_repeat_and_one_step_repeat() -> None:
    once = Sequence(tuple(Step(i + 1, (i + 1,)) for i in range(5)), 5)
    assert not once.repeats
    assert repeat_text(once, "picks") is None
    same = Sequence(tuple(Step(i + 1, (1,)) for i in range(5)), 1)
    assert repeat_text(same, "picks") == "The same for all 5 picks."


def test_threading_lines_hold_at_most_eight_ends() -> None:
    d = _draft(ends=21, picks=4)
    d.threading[:] = False
    d.threading[np.arange(21), np.arange(21) % 4] = True
    d.threading[20, 2] = True  # end 21 on shafts 1 and 3: no repeat, so no marks
    cards = loom_cards(d)
    assert not cards.threading.repeats
    lines = cards.threading.lines(8)
    assert [len(line) for _, line in lines] == [8, 8, 5]
    assert all(mark is None for mark, _ in lines)


def test_empty_draft() -> None:
    text = cards_text(loom_cards(_draft(ends=0, picks=0)))
    assert "No ends." in text
    assert "No picks." in text


def test_a_drawing_that_does_not_fit_gets_a_note() -> None:
    d = start_drawing(_draft(ends=8, picks=8))
    assert loom_cards(d).notes == ()
    wide = np.tril(np.ones((8, 8), dtype=bool))  # 8 different ends: needs 8 shafts
    cards = loom_cards(dataclasses.replace(d, drawing=wide))
    assert len(cards.notes) == 1
    assert "last threading and treadling that fit" in cards.notes[0]
    assert cards_text(cards).splitlines()[3].startswith("Note: The drawing needs more")


@settings(max_examples=60, deadline=None)
@given(
    st.lists(st.integers(0, 5), min_size=0, max_size=40),
    st.integers(1, 9),
)
def test_lines_cover_every_step_once_in_order(values: list[int], per_line: int) -> None:
    grid = np.zeros((len(values), 6), dtype=bool)
    for i, v in enumerate(values):
        grid[i, v] = True
    from thrums.core.analysis import repeat_length

    seq = Sequence(tuple(Step(i + 1, (v + 1,)) for i, v in enumerate(values)), repeat_length(grid))
    lines = seq.lines(per_line)
    flat = [s.number for _, line in lines for s in line]
    assert flat == list(range(1, len(values) + 1))
    assert all(1 <= len(line) <= per_line for _, line in lines)
    marks = seq.marks()
    assert [m.first for m, _ in lines if m is not None] == [m.first for m in marks]
    if marks:
        assert marks[0].first == 1
        assert marks[-1].last == len(values)
