"""Online yarn lookup without going online: the YarnSource interface, a fake source, and
what is kept of each yarn (SPEC 7.6, DECISIONS 2026-12-18)."""

from __future__ import annotations

import dataclasses

import pytest

from tests.fake_yarn_source import TEST_YARNS, FakeYarnSource
from thrums.app import my_yarns, yarn_sources
from thrums.app.yarn_sources import YarnFacts, YarnSource, fiber_of, yarn_from_facts
from thrums.core.yarn import Fiber, YarnPutUp, load_yarn_file


def test_no_real_source_is_built_in_yet() -> None:
    # Ravelry plugs in once it confirms how Thrums gets access; nothing goes online now.
    assert yarn_sources.SOURCES == []


def test_the_fake_source_is_a_yarn_source() -> None:
    source: YarnSource = FakeYarnSource()
    assert [y.name for y in source.search("test mill")] == ["Test Cotton 8/2", "Test Blend"]


def test_only_the_approved_facts_are_kept() -> None:
    kept = {f.name for f in dataclasses.fields(YarnFacts)}
    assert kept == {
        "key",
        "name",
        "company",
        "grams",
        "length",
        "length_unit",
        "wpi",
        "weight_class",
        "fiber",
        "link",
    }
    # No photos, ratings, descriptions or anything else a source might offer.
    assert not {"photo", "photos", "image", "rating", "description"} & kept


def test_a_picked_yarn_becomes_a_yarn_marked_with_its_source() -> None:
    yarn = yarn_from_facts(TEST_YARNS[0], "Ravelry")
    assert yarn.id == "ravelry/test-mill-test-cotton-8-2"
    assert (yarn.name, yarn.brand, yarn.fiber, yarn.fiber_detail) == (
        "Test Cotton 8/2",
        "Test Mill",
        Fiber.COTTON,
        "100% Cotton",
    )
    assert yarn.put_up == YarnPutUp(227, 840, "yd")
    assert (yarn.wpi, yarn.weight_class, yarn.link) == (
        28,
        "Test weight class",
        "https://example.com/yarns/test-cotton",
    )
    assert yarn.source == "Ravelry"
    # The source vouches for the WPI, so the yarn passes the library's rules.
    assert yarn.problems() == []
    # Grist comes from the put-up: 840 yd in 227 g.
    assert yarn.meters_per_kg() == pytest.approx(840 * 0.9144 / 227 * 1000)


def test_missing_facts_stay_empty() -> None:
    yarn = yarn_from_facts(TEST_YARNS[2], "Ravelry")
    assert yarn.id == "ravelry/test-mystery"
    assert (yarn.brand, yarn.put_up, yarn.wpi, yarn.link, yarn.fiber) == (
        None,
        None,
        None,
        None,
        Fiber.OTHER,
    )
    # A weight without a length (or the other way round) is no put-up.
    half = dataclasses.replace(TEST_YARNS[0], length=None)
    assert yarn_from_facts(half, "Ravelry").put_up is None


@pytest.mark.parametrize(
    ("text", "fiber"),
    [
        ("100% Cotton", Fiber.COTTON),
        ("Linen", Fiber.LINEN),
        ("Wool, Silk", Fiber.BLEND),
        ("50% Wool / 50% Alpaca", Fiber.BLEND),
        ("Merino", Fiber.OTHER),
        ("", Fiber.OTHER),
        (None, Fiber.OTHER),
    ],
)
def test_fiber_from_the_source_text(text: str | None, fiber: Fiber) -> None:
    assert fiber_of(text) is fiber


def test_a_picked_yarn_saves_to_my_yarns_and_reads_back(tmp_path: object) -> None:
    from pathlib import Path

    folder = Path(str(tmp_path))
    yarn = yarn_from_facts(TEST_YARNS[1], "Ravelry")
    saved, path = my_yarns.save(yarn, folder)
    assert path.name == "ravelry--other-test-mill-test-blend.json"
    assert load_yarn_file(path) == [saved]
    assert saved.fiber is Fiber.BLEND
