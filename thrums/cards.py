"""Loom cards (stage 14): what to read at the loom, as data and as plain text (no Qt).

A threading card (the shafts for each end), a treadling card (the treadles
for each pick, or the shafts on a liftplan loom) and the tie-up. Every end and
pick gets its own entry, so the weaver can tick them off; where a sequence
repeats, the start of each repeat is marked. ``ui/cards_pdf.py`` lays the
same content out on paper.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from thrums.core.analysis import repeat_length
from thrums.core.drawcloth import misfit
from thrums.core.loom import LoomType
from thrums.core.model import BoolGrid, ControlMode, Draft, ShedType
from thrums.textview import describe_loom

ENDS_PER_LINE = 8  # threading entries per line
MIN_MARKED_REPEAT = 4  # shorter repeats are summed up once instead of marked each time


@dataclass(frozen=True)
class Step:
    """One end or pick: its 1-based number and the 1-based shafts or treadles."""

    number: int
    items: tuple[int, ...]


@dataclass(frozen=True)
class RepeatMark:
    """The start of a repeat: steps ``first`` to ``last`` (1-based, inclusive)."""

    index: int  # 1-based
    count: int  # repeats in all, the last one possibly partial
    first: int
    last: int
    partial: bool


@dataclass(frozen=True)
class Sequence:
    """The steps of one card, and how they repeat."""

    steps: tuple[Step, ...]
    period: int  # repeat length; len(steps) when the sequence does not repeat

    @property
    def repeats(self) -> bool:
        return 0 < self.period < len(self.steps)

    def marks(self) -> list[RepeatMark]:
        """One mark per repeat; none when the sequence does not repeat or the repeat is short."""
        if not self.repeats or self.period < MIN_MARKED_REPEAT:
            return []
        n, p = len(self.steps), self.period
        count = -(-n // p)
        return [
            RepeatMark(i + 1, count, i * p + 1, min(n, (i + 1) * p), (i + 1) * p > n)
            for i in range(count)
        ]

    def lines(self, per_line: int) -> list[tuple[RepeatMark | None, tuple[Step, ...]]]:
        """Steps in lines of at most ``per_line``, breaking at each repeat.

        Each line comes with the repeat mark that starts there, if any.
        """
        marks = {m.first: m for m in self.marks()}
        out: list[tuple[RepeatMark | None, tuple[Step, ...]]] = []
        line: list[Step] = []
        mark: RepeatMark | None = None
        for step in self.steps:
            starts = marks.get(step.number)
            if line and (starts is not None or len(line) == per_line):
                out.append((mark, tuple(line)))
                line, mark = [], None
            if starts is not None:
                mark = starts
            line.append(step)
        if line:
            out.append((mark, tuple(line)))
        return out


@dataclass(frozen=True)
class TieupLine:
    treadle: int  # 1-based
    shafts: tuple[int, ...]  # tied to move with the shed
    others: tuple[int, ...]  # countermarch only: tied to move the other way


@dataclass(frozen=True)
class LoomCards:
    title: str
    loom: str
    size: str
    threading: Sequence
    treadling: Sequence
    treadling_heading: str
    treadling_item: str  # "treadle" or "shaft"
    tieup: tuple[TieupLine, ...]  # empty on a liftplan loom
    tieup_heading: str
    tieup_verbs: tuple[str, str]  # countermarch lines: ("raises", "lowers") or the reverse
    notes: tuple[str, ...]


def _sequence(grid: BoolGrid) -> Sequence:
    steps = tuple(
        Step(i + 1, tuple(int(j) + 1 for j in np.flatnonzero(row))) for i, row in enumerate(grid)
    )
    return Sequence(steps, repeat_length(grid))


def loom_cards(draft: Draft) -> LoomCards:
    """The cards for ``draft``, from its threading, tie-up and treadling or liftplan."""
    rising = draft.loom.shed_type is ShedType.RISING
    treadle = draft.control_mode is ControlMode.TREADLE
    tieup: tuple[TieupLine, ...] = ()
    countermarch = draft.loom.loom_type is LoomType.FLOOR_COUNTERMARCH
    if treadle:
        all_shafts = set(range(1, draft.num_shafts + 1))
        lines = []
        for t in range(draft.num_treadles):
            shafts = tuple(int(s) + 1 for s in np.flatnonzero(draft.tieup[t]))
            others = tuple(sorted(all_shafts - set(shafts))) if countermarch and shafts else ()
            lines.append(TieupLine(t + 1, shafts, others))
        tieup = tuple(lines)
    verb, other = ("raises", "lowers") if rising else ("lowers", "raises")
    if countermarch:
        tieup_heading = "Tie-up: what each treadle does"
    else:
        tieup_heading = f"Tie-up: the shafts each treadle {verb}"
    if treadle:
        heading = "Treadling: the treadles for each pick, pick 1 first"
        item = "treadle"
        selection = draft.treadling
    else:
        heading = (
            f"Liftplan: the shafts to {'raise' if rising else 'lower'} for each pick, pick 1 first"
        )
        item = "shaft"
        selection = draft.liftplan
    notes: list[str] = []
    need = misfit(draft)
    if need is not None:
        notes.append(
            "The drawing needs more shafts or treadles than the loom has, so these cards "
            "show the last threading and treadling that fit."
        )
    return LoomCards(
        title=draft.meta.title or "Untitled draft",
        loom=describe_loom(draft),
        size=f"{draft.num_ends} ends, {draft.num_picks} picks",
        threading=_sequence(draft.threading),
        treadling=_sequence(selection),
        treadling_heading=heading,
        treadling_item=item,
        tieup=tieup,
        tieup_heading=tieup_heading,
        tieup_verbs=(verb, other),
        notes=tuple(notes),
    )


# ---------------------------------------------------------------- plain text


def repeat_text(seq: Sequence, unit: str) -> str | None:
    """ "Repeats every 4 picks, 3 times." (``unit`` plural); None if it does not repeat."""
    if not seq.repeats:
        return None
    n, p = len(seq.steps), seq.period
    full, rest = divmod(n, p)
    every = f"Repeats every {p} {unit}" if p > 1 else f"The same for all {n} {unit}"
    if p == 1:
        return every + "."
    if rest == 0:
        return f"{every}, {full} times."
    more = f"{rest} {unit[:-1] if rest == 1 else unit} more"
    return f"{every}, {full} {'time' if full == 1 else 'times'} and {more}."


def end_text(step: Step) -> str:
    """The shafts of one end: "3", "1+3" for more than one, "-" when unthreaded."""
    return "+".join(str(s) for s in step.items) if step.items else "-"


def items_text(items: tuple[int, ...]) -> str:
    return ", ".join(str(i) for i in items) if items else "none"


def mark_text(mark: RepeatMark, unit: str) -> str:
    """ "Repeat 2 of 6: picks 9-16" (or "... (part)" for a partial last repeat)."""
    span = f"{unit} {mark.first}" if mark.first == mark.last else f"{unit} {mark.first}-{mark.last}"
    part = " (part)" if mark.partial else ""
    return f"Repeat {mark.index} of {mark.count}{part}: {span}"


def tieup_text(line: TieupLine, verbs: tuple[str, str]) -> str:
    """ "Treadle 1: 1, 2", or on a countermarch loom "Treadle 1: raises 1, 2; lowers 3, 4"."""
    if line.others:
        return (
            f"Treadle {line.treadle}: {verbs[0]} {items_text(line.shafts)}; "
            f"{verbs[1]} {items_text(line.others)}"
        )
    return f"Treadle {line.treadle}: {items_text(line.shafts)}"


def cards_text(cards: LoomCards) -> str:
    """The cards as plain text."""
    out = [cards.title, cards.loom, cards.size]
    out += [f"Note: {n}" for n in cards.notes]
    if cards.tieup:
        out += ["", cards.tieup_heading.upper()]
        out += [tieup_text(line, cards.tieup_verbs) for line in cards.tieup]

    out += ["", "THREADING: THE SHAFTS FOR EACH END, END 1 FIRST"]
    if not cards.threading.steps:
        out.append("No ends.")
    summary = repeat_text(cards.threading, "ends")
    if summary:
        out.append(summary)
    width = max((len(end_text(s)) for s in cards.threading.steps), default=1)
    last = len(cards.threading.steps)
    label_width = len(f"Ends {last}-{last}")
    for mark, line in cards.threading.lines(ENDS_PER_LINE):
        if mark is not None:
            out.append(f"-- {mark_text(mark, 'ends')} --")
        a, b = line[0].number, line[-1].number
        label = f"End {a}" if a == b else f"Ends {a}-{b}"
        out.append(f"{label:<{label_width}}  " + " ".join(f"{end_text(s):>{width}}" for s in line))

    out += ["", cards.treadling_heading.upper()]
    if not cards.treadling.steps:
        out.append("No picks.")
    summary = repeat_text(cards.treadling, "picks")
    if summary:
        out.append(summary)
    label_width = len(f"Pick {len(cards.treadling.steps)}")
    for mark, line in cards.treadling.lines(1):
        if mark is not None:
            out.append(f"-- {mark_text(mark, 'picks')} --")
        step = line[0]
        out.append(f"{f'Pick {step.number}':<{label_width}}  {items_text(step.items)}")
    return "\n".join(out) + "\n"
