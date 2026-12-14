"""File format version 4 and commands for the quantity plan (stage 15)."""

from __future__ import annotations

import copy
import json
from typing import Any

import pytest

from tests.helpers import load_fixture
from thrums.app.commands import AddYarn, Region, RemoveYarn, SetQuantityPlan
from thrums.app.document import Document
from thrums.core.model import PutUp, PutUpUnit, QuantityPlan
from thrums.core.yarn import CountSystem, Fiber, Yarn, YarnCount
from thrums.io import native
from thrums.io.native import DraftFormatError, draft_from_dict, draft_to_dict, dumps, migrate_3_to_4

YARN = Yarn(
    "test/cotton-8-2", "8/2 cotton", Fiber.COTTON, count=YarnCount(CountSystem.COTTON, 8, 2)
)


def test_version_3_documents_get_the_starting_plan() -> None:
    data: dict[str, Any] = draft_to_dict(load_fixture("twill_2_2").draft)
    data["version"] = 3
    del data["quantities"]
    before = copy.deepcopy(data)
    out = migrate_3_to_4(data)
    assert data == before
    assert out["version"] == 4
    assert native.MIGRATIONS[3] is migrate_3_to_4
    assert draft_from_dict(data).plan == QuantityPlan()


def test_a_plan_round_trips() -> None:
    d = load_fixture("twill_2_2").draft
    d.yarns = {YARN.id: YARN}
    d.plan = QuantityPlan(
        finished_length_cm=180.0,
        pieces=4,
        extra_per_piece_cm=12.5,
        loom_waste_cm=75.0,
        warp_allowance_pct=12.0,
        weft_takeup_pct=8.0,
        put_ups={YARN.id: PutUp(454.0, PutUpUnit.GRAMS)},
        measured_on_loom_cm=200.0,
        measured_finished_cm=176.0,
    )
    data = json.loads(dumps(d))
    assert data["quantities"]["put_ups"] == {YARN.id: {"amount": 454.0, "unit": "g"}}
    assert draft_from_dict(data) == d


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"pieces": 1.5}, "quantities pieces must be a whole number"),
        ({"loom_waste_cm": None}, "quantities loom_waste_cm must be a number, but it is empty"),
        ({"warp_allowance_pct": 100}, "quantities: warp take-up and shrinkage"),
        ({"finished_length_cm": "long"}, "quantities finished_length_cm must be a number"),
        (
            {"put_ups": {"nobody/yarn": {"amount": 1, "unit": "g"}}},
            "put-up for the yarn nobody/yarn, which the file does not include",
        ),
    ],
)
def test_bad_plans_are_clear_errors(change: dict[str, Any], message: str) -> None:
    data = draft_to_dict(load_fixture("twill_2_2").draft)
    data["quantities"].update(change)
    with pytest.raises(DraftFormatError, match=message):
        draft_from_dict(data)


def test_bad_put_up_unit() -> None:
    d = load_fixture("twill_2_2").draft
    d.yarns = {YARN.id: YARN}
    data = draft_to_dict(d)
    data["quantities"]["put_ups"] = {YARN.id: {"amount": 1, "unit": "skeins"}}
    with pytest.raises(DraftFormatError, match="put-up unit of test/cotton-8-2 must be one of"):
        draft_from_dict(data)


def test_set_plan_is_undoable_and_checked() -> None:
    doc = Document(load_fixture("twill_2_2").draft)
    seen: list[frozenset[Region]] = []
    doc.on_changed(seen.append)
    plan = QuantityPlan(finished_length_cm=100.0)
    assert doc.execute(SetQuantityPlan(plan)) == []
    assert doc.draft.plan == plan
    assert seen == [frozenset({Region.CLOTH})]
    problems = doc.execute(SetQuantityPlan(QuantityPlan(pieces=0)))
    assert problems
    assert problems[0].message == "There must be at least 1 piece."
    no_yarn = QuantityPlan(put_ups={"x/y": PutUp(1.0, PutUpUnit.METERS)})
    assert doc.execute(SetQuantityPlan(no_yarn))[0].message.startswith("the draft has no yarn")
    assert doc.undo()
    assert doc.draft.plan == QuantityPlan()


def test_removing_a_yarn_drops_its_put_up_and_undo_brings_it_back() -> None:
    doc = Document(load_fixture("twill_2_2").draft)
    assert doc.execute(AddYarn(YARN)) == []
    plan = QuantityPlan(put_ups={YARN.id: PutUp(250.0, PutUpUnit.GRAMS)})
    assert doc.execute(SetQuantityPlan(plan)) == []
    assert doc.execute(RemoveYarn(YARN.id)) == []
    assert doc.draft.plan.put_ups == {}
    draft_from_dict(draft_to_dict(doc.draft))  # still a valid file
    assert doc.undo()
    assert doc.draft.plan == plan
