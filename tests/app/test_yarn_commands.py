"""Stage 9 commands: yarns, palette links, sett, picks per cm, structure."""

from __future__ import annotations

import dataclasses

import pytest

from tests.helpers import load_fixture
from thrums.app.commands import (
    AddYarn,
    LinkPaletteYarn,
    Region,
    RemoveYarn,
    SetPpcm,
    SetSett,
    SetStructure,
)
from thrums.app.document import Document
from thrums.core.sett import Structure
from thrums.core.yarn import CountSystem, Fiber, Yarn, YarnCount

YARN = Yarn(
    id="generic/linen-16-2",
    name="16/2 linen",
    fiber=Fiber.LINEN,
    count=YarnCount(CountSystem.LINEN, 16, 2),
)


def _doc() -> Document:
    return Document(load_fixture("twill_2_2").draft)


def test_add_link_remove_and_undo_everything() -> None:
    doc = _doc()
    start = doc.draft.copy()
    seen: list[frozenset[Region]] = []
    doc.on_changed(seen.append)
    assert doc.execute(AddYarn(YARN)) == []
    assert doc.execute(LinkPaletteYarn(0, YARN.id)) == []
    assert doc.draft.palette[0].yarn_id == YARN.id
    linked = doc.draft.copy()
    assert doc.execute(RemoveYarn(YARN.id)) == []
    assert doc.draft.yarns == {}
    assert doc.draft.palette[0].yarn_id is None  # the link goes with the yarn
    assert all(Region.CLOTH in r for r in seen)
    assert doc.undo()
    assert doc.draft == linked
    assert doc.undo()
    assert doc.undo()
    assert doc.draft == start


def test_adding_again_replaces_and_undo_restores() -> None:
    doc = _doc()
    doc.execute(AddYarn(YARN))
    edited = dataclasses.replace(YARN, wpi=24.0, source="measured")
    doc.execute(AddYarn(edited, label="Edit yarn"))
    assert doc.draft.yarns[YARN.id] == edited
    doc.undo()
    assert doc.draft.yarns[YARN.id] == YARN


def test_links_need_a_yarn_in_the_draft() -> None:
    doc = _doc()
    problems = doc.execute(LinkPaletteYarn(0, YARN.id))
    assert problems
    assert "add it first" in problems[0].message
    assert doc.execute(LinkPaletteYarn(5, None)) != []
    assert doc.execute(RemoveYarn("nope/nope")) != []


@pytest.mark.parametrize("cmd", [SetSett, SetPpcm])
def test_densities(cmd: type[SetSett] | type[SetPpcm]) -> None:
    doc = _doc()
    attr = "sett_epcm" if cmd is SetSett else "ppcm"
    assert doc.execute(cmd(8.0)) == []
    assert doc.execute(cmd(10.0)) == []
    assert getattr(doc.draft, attr) == 10.0
    doc.undo()
    assert getattr(doc.draft, attr) == 8.0  # each change is its own step
    for bad in (0.0, -2.0, float("inf"), float("nan")):
        assert doc.execute(cmd(bad)) != []
    assert getattr(doc.draft, attr) == 8.0
    assert doc.execute(cmd(None)) == []
    assert getattr(doc.draft, attr) is None


def test_structure() -> None:
    doc = _doc()
    doc.execute(SetStructure(Structure.TWILL))
    assert doc.draft.structure is Structure.TWILL
    doc.undo()
    assert doc.draft.structure is None


def test_sett_warning_appears_through_the_document() -> None:
    doc = _doc()
    measured = dataclasses.replace(YARN, wpi=20.0, source="measured")
    for cmd in (AddYarn(measured), LinkPaletteYarn(0, YARN.id), SetStructure(Structure.PLAIN)):
        doc.execute(cmd)
    doc.execute(SetSett(8.0))  # estimate: 10 epi = 3.94 epcm
    assert "sett_far_from_estimate" in {v.rule for v in doc.violations()}
    doc.execute(SetSett(4.0))
    assert "sett_far_from_estimate" not in {v.rule for v in doc.violations()}
