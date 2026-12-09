"""Which soft warnings are marked on the canvas (DECISIONS 2026-12-09)."""

from __future__ import annotations

from tests.helpers import load_fixture
from thrums.app.highlights import Highlight, highlights
from thrums.core.loom import LoomProfile, LoomType
from thrums.core.model import Draft, Quadrant
from thrums.core.validate import validate

JACK_4 = LoomProfile.of_type(LoomType.FLOOR_JACK, 4, 6, name="Jack 4")


def test_a_new_empty_draft_has_no_highlights() -> None:
    d = Draft.new(JACK_4, 24, 24)
    assert len(validate(d)) >= 3  # the panel still lists them
    assert highlights(d, validate(d)) == []


def test_threaded_ends_are_not_marked_before_any_pick_is_drafted() -> None:
    d = Draft.new(JACK_4, 8, 8)
    d.threading[range(8), [e % 4 for e in range(8)]] = True
    assert highlights(d, validate(d)) == []


def test_an_end_that_never_interlaces_is_marked() -> None:
    d = load_fixture("twill_2_2").draft
    d.tieup[:, 3] = False  # nothing lifts shaft 4, so end 4 stays down
    assert highlights(d, validate(d)) == [
        Highlight(Quadrant.DRAWDOWN, (), (3,), "end_never_interlaces")
    ]


def test_a_drafted_pick_that_lifts_nothing_is_marked_but_an_empty_one_is_not() -> None:
    d = load_fixture("twill_2_2").draft
    d.tieup[0, :] = False  # treadle 1 lifts nothing; pick 1 presses it
    d.treadling[2, :] = False  # pick 3 is not drafted yet
    marked = highlights(d, validate(d))
    picks = [h for h in marked if h.rule == "pick_no_interlace"]
    assert len(picks) == 1
    assert 0 in picks[0].rows
    assert 2 not in picks[0].rows


def test_informational_notes_are_never_marked() -> None:
    d = load_fixture("twill_2_2").draft
    d.treadling[:, 3] = False  # treadle 4 is never used
    rules = {v.rule for v in validate(d)}
    assert "unused_treadle" in rules
    assert all(h.rule != "unused_treadle" for h in highlights(d, validate(d)))
