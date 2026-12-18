"""File format version 5 and yarn schema 2: a link, a put-up and a weight class on each
yarn (the Ravelry groundwork, DECISIONS 2026-12-18)."""

from __future__ import annotations

import copy
import json
from typing import Any

import pytest

from tests.helpers import load_fixture
from thrums.core.yarn import (
    CountSystem,
    Fiber,
    Yarn,
    YarnCount,
    YarnFileError,
    YarnPutUp,
    library_document,
    yarn_to_dict,
    yarns_from_document,
)
from thrums.io import native
from thrums.io.native import (
    CURRENT_VERSION,
    DraftFormatError,
    draft_from_dict,
    draft_to_dict,
    dumps,
    migrate_4_to_5,
)

PLAIN = Yarn(
    "test/cotton-8-2", "8/2 cotton", Fiber.COTTON, count=YarnCount(CountSystem.COTTON, 8, 2)
)
FULL = Yarn(
    "test/wool-dk",
    "Test DK",
    Fiber.WOOL,
    brand="Test Mill",
    link="https://example.com/yarns/test-dk",
    put_up=YarnPutUp(50, 120, "m"),
    weight_class="Test weight class",
    source="Test source",
)


def test_version_4_documents_migrate_unchanged_but_for_the_version() -> None:
    d = load_fixture("twill_2_2").draft
    d.yarns = {PLAIN.id: PLAIN}
    data: dict[str, Any] = draft_to_dict(d)
    data["version"] = 4
    before = copy.deepcopy(data)
    out = migrate_4_to_5(data)
    assert data == before
    assert out == before | {"version": 5}
    assert native.MIGRATIONS[4] is migrate_4_to_5
    assert CURRENT_VERSION == 5
    assert draft_from_dict(data).yarns == {PLAIN.id: PLAIN}


def test_the_new_fields_round_trip_in_drafts_and_yarn_files() -> None:
    d = load_fixture("twill_2_2").draft
    d.yarns = {FULL.id: FULL, PLAIN.id: PLAIN}
    data = json.loads(dumps(d))
    assert data["version"] == 5
    assert data["yarns"][FULL.id]["put_up"] == {"grams": 50, "length": 120, "unit": "m"}
    assert draft_from_dict(data) == d
    assert yarns_from_document(library_document([FULL, PLAIN])) == [FULL, PLAIN]


def test_a_yarn_without_the_new_fields_is_written_as_before() -> None:
    assert not {"link", "put_up", "weight_class"} & set(yarn_to_dict(PLAIN))


def test_yarn_files_of_version_1_still_read() -> None:
    document = library_document([PLAIN]) | {"schema_version": 1}
    assert yarns_from_document(document) == [PLAIN]


def test_grist_from_the_put_up_when_there_is_no_count() -> None:
    assert FULL.meters_per_kg() == pytest.approx(120 / 50 * 1000)
    yards = YarnPutUp(453.59237, 3360, "yd")  # one pound of 8/2 cotton
    assert yards.meters_per_kg() == pytest.approx(PLAIN.meters_per_kg())
    # A count, where there is one, comes first.
    both = Yarn("test/both", "Both", Fiber.COTTON, count=PLAIN.count, put_up=YarnPutUp(100, 1))
    assert both.meters_per_kg() == PLAIN.meters_per_kg()


@pytest.mark.parametrize(
    ("put_up", "message"),
    [
        ({"grams": 0, "length": 10}, "put_up.grams"),
        ({"grams": 50, "length": 10, "unit": "ft"}, "put_up.unit"),
        ({"grams": 50}, "length"),
    ],
)
def test_bad_put_ups_are_refused(put_up: dict[str, Any], message: str) -> None:
    item = yarn_to_dict(FULL) | {"put_up": put_up}
    with pytest.raises(YarnFileError, match=message):
        yarns_from_document(library_document([FULL]) | {"yarns": [item]})


def test_a_link_must_be_a_web_address() -> None:
    item = yarn_to_dict(FULL) | {"link": "ravelry yarn"}
    with pytest.raises(YarnFileError, match="link"):
        yarns_from_document(library_document([FULL]) | {"yarns": [item]})
    d = load_fixture("twill_2_2").draft
    data = json.loads(dumps(d))
    data["yarns"] = {FULL.id: item}
    with pytest.raises(DraftFormatError, match="link"):
        draft_from_dict(data)
    assert Yarn("t/x", "X", Fiber.WOOL, link="www.example.com").problems()
