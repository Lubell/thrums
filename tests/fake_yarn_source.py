"""A yarn source for tests: answers from a fixed list, records what was searched, and
can be told to fail. Its yarns are made up and named so (no real yarn data)."""

from __future__ import annotations

from dataclasses import dataclass, field

from thrums.app.yarn_sources import YarnFacts, YarnSourceError

TEST_YARNS = (
    YarnFacts(
        key="1001",
        name="Test Cotton 8/2",
        company="Test Mill",
        grams=227,
        length=840,
        length_unit="yd",
        wpi=28,
        weight_class="Test weight class",
        fiber="100% Cotton",
        link="https://example.com/yarns/test-cotton",
    ),
    YarnFacts(
        key="1002",
        name="Test Blend",
        company="Other Test Mill",
        grams=50,
        length=150,
        length_unit="m",
        fiber="Wool, Silk",
        link="https://example.com/yarns/test-blend",
    ),
    YarnFacts(key="1003", name="Test Mystery"),
)


@dataclass
class FakeYarnSource:
    name: str = "Ravelry"
    yarns: tuple[YarnFacts, ...] = TEST_YARNS
    fail_with: str | None = None
    searches: list[str] = field(default_factory=list)

    def search(self, text: str) -> list[YarnFacts]:
        self.searches.append(text)
        if self.fail_with:
            raise YarnSourceError(self.fail_with)
        words = text.casefold().split()
        return [
            y
            for y in self.yarns
            if all(w in f"{y.company or ''} {y.name}".casefold() for w in words)
        ]
