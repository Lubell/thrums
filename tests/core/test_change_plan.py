"""Confirm-before-removal plans for loom changes and resizing (SPEC 14.2, stage 7)."""

from __future__ import annotations

import numpy as np

from tests.helpers import load_fixture
from thrums.app.commands import ChangeLoom
from thrums.app.document import Document
from thrums.core.convert import (
    change_loom,
    change_loom_removing,
    plan_loom_change,
    plan_resize,
    trim_to_loom,
)
from thrums.core.drawdown import compute_drawdown
from thrums.core.loom import LoomProfile, LoomType
from thrums.core.model import ControlMode, Draft, ShedType
from thrums.core.validate import hard_violations, validate

COUNTERMARCH_8 = LoomProfile.of_type(
    LoomType.FLOOR_COUNTERMARCH, 8, 10, name="Countermarch 8", max_treadles_per_pick=2
)
JACK_4 = LoomProfile.of_type(LoomType.FLOOR_JACK, 4, 6, name="Jack 4")
TABLE_4 = LoomProfile.of_type(LoomType.TABLE, 4, name="Table 4")


def eight_shaft_draft() -> Draft:
    """Straight draw on 8 shafts, ends 1-16; treadles 1-8 tied one shaft each, treadled in order."""
    d = Draft.new(COUNTERMARCH_8, 16, 8)
    for e in range(16):
        d.threading[e, e % 8] = True
    for t in range(8):
        d.tieup[t, t] = True
        d.treadling[t, t] = True
    return d


def test_same_size_loom_needs_nothing() -> None:
    plan = plan_loom_change(eight_shaft_draft(), COUNTERMARCH_8)
    assert plan.possible
    assert plan.removals == ()


def test_smaller_loom_lists_exactly_what_goes() -> None:
    plan = plan_loom_change(eight_shaft_draft(), JACK_4)
    assert plan.possible
    assert plan.removals == (
        "Ends 5-8, 13-16 are threaded on shafts 5-8; they will be left unthreaded.",
        "Tie-up marks on shafts 5-8 (treadles 5-8) will be removed.",
        "Treadling on treadles 7-8 (picks 7-8) will be removed.",
        "The tie-up of treadles 7-8 will be removed.",
    )


def test_removing_then_changing_keeps_what_fits() -> None:
    d = eight_shaft_draft()
    new, problems = change_loom_removing(d, JACK_4)
    assert problems == []
    assert new.loom == JACK_4
    assert hard_violations(new) == []
    assert new.threading.shape == (16, 4)
    for e in range(16):
        assert new.threading[e].any() == (e % 8 < 4)  # ends on shafts 1-4 keep their shaft
        if e % 8 < 4:
            assert new.threading[e, e % 8]
    assert new.treadling[:, :6].tolist() == d.treadling[:, :6].tolist()
    assert not new.treadling[6:].any()  # picks 7-8 used treadles 7-8


def test_plain_change_loom_still_refuses_without_removal() -> None:
    _, problems = change_loom(eight_shaft_draft(), JACK_4)
    assert problems
    assert problems[0].rule == "shaft_out_of_range"


def test_trim_keeps_shape_and_loom() -> None:
    d = eight_shaft_draft()
    t = trim_to_loom(d, JACK_4)
    assert t.loom == d.loom
    assert t.threading.shape == d.threading.shape
    assert not t.threading[:, 4:].any()
    assert not t.treadling[:, 6:].any()
    assert d.threading[:, 4:].any()  # the original is untouched


def test_too_many_lifts_for_the_treadles_blocks_and_names_the_picks() -> None:
    d = Draft.new(TABLE_4, 4, 9)
    d.threading[np.arange(4), np.arange(4)] = True
    lifts = [(0,), (1,), (2,), (3,), (0, 1), (1, 2), (2, 3), (0, 1), (0, 3)]
    for p, shafts in enumerate(lifts):
        d.liftplan[p, list(shafts)] = True
    plan = plan_loom_change(d, JACK_4)
    assert not plan.possible
    assert plan.removals == ()
    (blocker,) = plan.blockers
    assert "needs 8 different treadle tie-ups, but the loom has 6 treadles" in blocker.message
    assert "picks 7, 9 would need more" in blocker.message
    assert blocker.location.rows == (6, 8)


def test_more_treadles_per_pick_than_allowed_blocks() -> None:
    d = eight_shaft_draft()
    d.treadling[0, 1] = True  # pick 1 presses treadles 1 and 2
    plan = plan_loom_change(d, LoomProfile.of_type(LoomType.FLOOR_COUNTERMARCH, 8, 10))
    assert not plan.possible
    assert plan.blockers[0].rule == "treadles_per_pick"


def test_change_loom_command_removes_and_undoes_in_one_step() -> None:
    d = eight_shaft_draft()
    before = d.copy()
    doc = Document(d)
    assert doc.execute(ChangeLoom(loom=JACK_4)) != []  # refused without removal
    assert doc.draft == before
    assert doc.execute(ChangeLoom(loom=JACK_4, remove_misfits=True)) == []
    assert doc.draft.loom == JACK_4
    assert doc.undo()
    assert doc.draft == before
    assert not doc.can_undo


def test_change_keeps_the_cloth_where_nothing_is_removed() -> None:
    d = load_fixture("twill_2_2").draft
    plan = plan_loom_change(d, TABLE_4)
    assert plan.possible
    assert plan.removals == ()
    new, _ = change_loom_removing(d, TABLE_4)
    assert new.control_mode is ControlMode.LIFTPLAN
    assert np.array_equal(compute_drawdown(new), compute_drawdown(d))


def test_sinking_target_converts_without_removals() -> None:
    d = load_fixture("twill_2_2").draft
    sinking = LoomProfile("Sinking", LoomType.CUSTOM, 4, 6, ControlMode.TREADLE, ShedType.SINKING)
    plan = plan_loom_change(d, sinking)
    assert plan.possible
    assert plan.removals == ()


def test_resize_plan_lists_removed_ends_and_picks() -> None:
    d = eight_shaft_draft()
    plan = plan_resize(d, num_ends=12, num_picks=6)
    assert plan.possible
    assert plan.removals == (
        "Ends 13-16 will be removed, including the threading of ends 13-16.",
        "Picks 7-8 will be removed, including the treadling of picks 7-8.",
    )


def test_resize_plan_for_empty_rows_and_growth() -> None:
    d = Draft.new(JACK_4, 10, 10)
    assert plan_resize(d, num_ends=20, num_picks=20).removals == ()
    assert plan_resize(d, num_ends=8).removals == ("Ends 9-10 will be removed.",)


def test_resize_plan_for_shafts_and_treadles() -> None:
    d = eight_shaft_draft()
    plan = plan_resize(d, num_ends=4, num_shafts=4, num_treadles=6)
    assert plan.removals[0].startswith("Ends 5-16 will be removed")
    # Ends 5-16 go anyway, so only the tie-up mentions shafts 5-8.
    assert "Tie-up marks on shafts 5-8 (treadles 5-8) will be removed." in plan.removals
    assert not any("left unthreaded" in r for r in plan.removals)
    assert "Treadling on treadles 7-8 (picks 7-8) will be removed." in plan.removals


def _never_interlacing(ends: int) -> Draft:
    """Every end on shaft 1; both picks press treadle 1, which lifts only shaft 2."""
    d = Draft.new(JACK_4, ends, 2)
    d.threading[:, 0] = True
    d.tieup[0, 1] = True
    d.treadling[:, 0] = True
    return d


def test_never_interlacing_message_agrees_in_number() -> None:
    messages = {v.rule: v.message for v in validate(_never_interlacing(3))}
    assert messages["end_never_interlaces"].endswith("same side of them on every pick.")
    messages = {v.rule: v.message for v in validate(_never_interlacing(1))}
    assert messages["end_never_interlaces"].endswith("same side of it on every pick.")
