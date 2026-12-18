"""Looking yarns up online (SPEC 7.6): the ``YarnSource`` interface and turning what a
source returns into a yarn for My Yarns.

Only these facts are kept from a source, as Ravelry allowed (DECISIONS 2026-12-18): the
name, the company, grams and length per ball or skein, WPI, the weight class, the fiber
and the link. Photos are never fetched or shown. A yarn is added only when the weaver
picks it, and it is marked with the source's name.

No source is built in yet: the Ravelry source will plug in here once Ravelry confirms
how Thrums gets access (``SOURCES`` stays empty until then). Tests use a fake source.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Protocol

from thrums.core.yarn import FIBER_LABELS, Fiber, Yarn, YarnPutUp, slug


@dataclass(frozen=True)
class YarnFacts:
    """One yarn as a source describes it: only the facts Thrums may keep."""

    key: str  # the source's own id for the yarn, stable between searches
    name: str
    company: str | None = None
    grams: float | None = None
    length: float | None = None  # per ball or skein, in ``length_unit``
    length_unit: str = "yd"
    wpi: float | None = None
    weight_class: str | None = None  # as the source names it ("Fingering", "DK")
    fiber: str | None = None  # as the source writes it ("100% Cotton", "Wool, Silk")
    link: str | None = None


class YarnSourceError(Exception):
    """A search could not be done (no connection, refused, unexpected answer). The
    message is for the weaver."""


class YarnSource(Protocol):
    """A place to look yarns up, such as Ravelry or a supplier's catalog."""

    @property
    def name(self) -> str:
        """Shown to the weaver ("Ravelry") and kept as each yarn's ``source``."""
        ...

    def search(self, text: str) -> list[YarnFacts]:
        """Yarns matching ``text``, best first. Raises ``YarnSourceError``."""
        ...


# The sources the app offers. Empty until a real source can be used.
SOURCES: list[YarnSource] = []


def fiber_of(text: str | None) -> Fiber:
    """The fiber a source's description names, when it names exactly one that Thrums
    knows ("100% Cotton" is cotton); two or more are a blend; anything else is other."""
    if not text:
        return Fiber.OTHER
    words = re.sub(r"[\d%]", " ", text.lower())
    known = {
        f
        for f, label in FIBER_LABELS.items()
        if f not in (Fiber.BLEND, Fiber.OTHER) and re.search(rf"\b{label.lower()}\b", words)
    }
    named = [w for w in re.split(r"[,/&+]| and ", words) if w.strip()]
    if len(named) > 1 or len(known) > 1:
        return Fiber.BLEND
    return known.pop() if known else Fiber.OTHER


def yarn_from_facts(facts: YarnFacts, source: str) -> Yarn:
    """A yarn for My Yarns from what ``source`` says. Its id is ``<source>/<company and
    name>``, so picking the same yarn again replaces the earlier copy."""
    put_up = (
        YarnPutUp(facts.grams, facts.length, facts.length_unit)
        if facts.grams and facts.length
        else None
    )
    title = " ".join(p for p in (facts.company, facts.name) if p)
    return Yarn(
        id=f"{slug(source)}/{slug(title) or slug(facts.key)}",
        name=facts.name,
        fiber=fiber_of(facts.fiber),
        brand=facts.company,
        fiber_detail=facts.fiber,
        wpi=facts.wpi,
        source=source,
        link=facts.link,
        put_up=put_up,
        weight_class=facts.weight_class,
    )
