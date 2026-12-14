"""Build the reference corpus's constructed drafts and every expected drawdown.

Not collected by pytest. Run ``uv run python -m tests.corpus.build`` from the repository
root after adding or changing a corpus entry, then review the diff of ``expected/``.

The expected drawdowns are worked out here from the definitions alone, by a small reader
and weaver that share no code with Thrums's WIF reader or drawdown, so the corpus tests
check Thrums against an independent answer rather than against itself:

- an end is up on a pick when any shaft it is threaded on is raised;
- the raised shafts are the selected ones (tie-up of the pick's treadles, or the
  liftplan) on a rising shed, and all the others on a sinking shed (WIF 1.1, [WEAVING]
  Rising Shed);
- in WIF, a missing Rising Shed means a rising shed, as Thrums decided (DECISIONS
  2026-12-14, replacing the stage 12 default); only sections that [CONTENTS] lists as
  true count;
- a draw cloth draft's drawdown is its drawing.

Constructed drafts are written with Thrums (they are inputs) from the same 1-based lists
that the reference weaves, never read back for the expected answer.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from tests.helpers import make_draft
from thrums.core.drawcloth import rederive
from thrums.core.loom import LoomProfile, LoomType
from thrums.core.model import Color, ControlMode, Draft, PaletteEntry, ShedType
from thrums.core.sett import Structure
from thrums.core.yarn import yarns_from_document
from thrums.io.native import save

CORPUS = Path(__file__).parent
DRAFTS = CORPUS / "drafts"
EXPECTED = CORPUS / "expected"
MANIFEST = CORPUS / "corpus.json"
BUILTIN_YARNS = CORPUS.parents[1] / "thrums" / "resources" / "yarns" / "builtin.json"

RGB = tuple[int, int, int]
TRUE = {"true", "on", "yes", "1"}


# ---------------------------------------------------------------- reference weaver


@dataclass
class Weave:
    """A draft reduced to what decides the cloth, all numbers 1-based."""

    shafts: int
    rising: bool
    threading: list[set[int]]  # shafts of each end
    selected: list[set[int]]  # shafts each pick selects
    drawing: list[set[int]] | None = None  # ends up on each pick (draw cloth mode)
    warp: list[RGB] | None = None  # color of each end, when the draft says
    weft: list[RGB] | None = None


def drawdown_rows(w: Weave) -> list[str]:
    """One string per pick (pick 1 first), one character per end (end 1 first):
    ``X`` where the warp is on top."""
    ends = len(w.threading)
    if w.drawing is not None:
        return ["".join("X" if e + 1 in up else "." for e in range(ends)) for up in w.drawing]
    every = set(range(1, w.shafts + 1))
    rows = []
    for chosen in w.selected:
        raised = chosen if w.rising else every - chosen
        rows.append("".join("X" if shafts & raised else "." for shafts in w.threading))
    return rows


def expected_document(w: Weave) -> dict[str, object]:
    def hexes(colors: list[RGB] | None) -> list[str] | None:
        return None if colors is None else [f"#{r:02x}{g:02x}{b:02x}" for r, g, b in colors]

    return {
        "drawdown": drawdown_rows(w),
        "warp_colors": hexes(w.warp),
        "weft_colors": hexes(w.weft),
    }


# ---------------------------------------------------------------- reference WIF reader


def wif_sections(text: str) -> dict[str, dict[str, str]]:
    """Sections that [CONTENTS] lists as true, keys lowercased, first key wins,
    ';' comments removed."""
    sections: dict[str, dict[str, str]] = {}
    current: dict[str, str] | None = None
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith(";"):
            continue
        if line.startswith("[") and line.endswith("]"):
            current = sections.setdefault(line[1:-1].strip().lower(), {})
            continue
        if current is None or "=" not in line:
            continue
        key, value = line.split("=", 1)
        current.setdefault(key.strip().lower(), value.split(";", 1)[0].strip())
    listed = {k for k, v in sections.get("contents", {}).items() if v.lower() in TRUE}
    return {name: keys for name, keys in sections.items() if name in listed or name == "wif"}


def _numbers(value: str) -> list[int]:
    return [int(v) for v in value.split(",") if v.strip()]


def _lines(section: dict[str, str], count: int) -> list[set[int]]:
    out: list[set[int]] = [set() for _ in range(count)]
    for key, value in section.items():
        if key.isdigit() and 1 <= int(key) <= count:
            out[int(key) - 1] = {n for n in _numbers(value) if n != 0}
    return out


def _thread_colors(
    s: dict[str, dict[str, str]], side: str, count: int, table: dict[int, RGB]
) -> list[RGB] | None:
    per_thread = {
        int(k): _numbers(v)[0]
        for k, v in s.get(f"{side} colors", {}).items()
        if k.isdigit() and _numbers(v)
    }
    default = s.get(side, {}).get("color")
    if default is None and len(per_thread) < count:
        return None  # WIF does not say what color the rest are
    first = _numbers(default)[0] if default else 0
    return [table[per_thread.get(t, first)] for t in range(1, count + 1)]


def weave_from_wif(text: str) -> Weave:
    s = wif_sections(text)
    weaving = s["weaving"]
    shafts = int(weaving["shafts"])
    treadles = int(weaving.get("treadles", "0") or 0)
    rising = weaving.get("rising shed", "true").lower() in TRUE
    ends = int(s["warp"]["threads"])
    picks = int(s["weft"]["threads"])
    threading = _lines(s.get("threading", {}), ends)
    if "treadling" in s:
        tieup = _lines(s.get("tieup", {}), treadles)
        treadling = _lines(s["treadling"], picks)
        selected = [set().union(*(tieup[t - 1] for t in pick)) for pick in treadling]
    else:
        selected = _lines(s.get("liftplan", {}), picks)
    warp = weft = None
    if "color table" in s:
        lo, hi = _numbers(s.get("color palette", {}).get("range", "0,255"))[:2]
        table: dict[int, RGB] = {}
        for key, value in s["color table"].items():
            if key.isdigit():
                r, g, b = (round((v - lo) * 255 / (hi - lo)) for v in _numbers(value)[:3])
                table[int(key)] = (r, g, b)
        warp = _thread_colors(s, "warp", ends, table)
        weft = _thread_colors(s, "weft", picks, table)
    return Weave(shafts, rising, threading, selected, warp=warp, weft=weft)


# ---------------------------------------------------------------- constructed drafts


@dataclass
class Spec:
    """A constructed draft: 1-based lists, written as a .thrums file."""

    name: str
    title: str
    source: str
    shafts: int
    rising: bool
    threading: list[list[int]]
    tieup: list[list[int]] | None = None  # None: liftplan
    treadling: list[list[int]] | None = None
    liftplan: list[list[int]] | None = None
    palette: list[RGB] = field(default_factory=lambda: [(47, 42, 38), (244, 237, 225)])
    warp_colors: list[int] | None = None  # 0-based palette indices
    weft_colors: list[int] | None = None
    drawing: list[list[int]] | None = None  # ends up on each pick
    yarns: dict[int, str] = field(default_factory=dict)  # palette index -> built-in yarn id
    cloth: tuple[float, float, Structure] | None = None  # sett, picks per cm, structure

    @property
    def treadle_mode(self) -> bool:
        return self.tieup is not None

    def picks(self) -> int:
        if self.drawing is not None:
            return len(self.drawing)
        rows = self.treadling if self.treadle_mode else self.liftplan
        assert rows is not None
        return len(rows)

    def weave(self) -> Weave:
        if self.tieup is not None:
            assert self.treadling is not None
            selected = [
                set().union(*(set(self.tieup[t - 1]) for t in pick)) for pick in self.treadling
            ]
        elif self.liftplan is not None:
            selected = [set(p) for p in self.liftplan]
        else:
            selected = [set() for _ in range(self.picks())]
        ends, picks = len(self.threading), self.picks()
        warp = [self.palette[i] for i in (self.warp_colors or [0] * ends)]
        weft = [self.palette[i] for i in (self.weft_colors or [1] * picks)]
        drawing = None if self.drawing is None else [set(p) for p in self.drawing]
        return Weave(
            self.shafts,
            self.rising,
            [set(t) for t in self.threading],
            selected,
            drawing=drawing,
            warp=warp,
            weft=weft,
        )

    def draft(self) -> Draft:
        mode = ControlMode.TREADLE if self.treadle_mode else ControlMode.LIFTPLAN
        treadles = len(self.tieup) if self.tieup is not None else None
        per_pick = max((len(p) for p in self.treadling or []), default=1)
        loom = LoomProfile(
            f"{self.shafts}-shaft loom",
            LoomType.CUSTOM,
            self.shafts,
            treadles,
            mode,
            ShedType.RISING if self.rising else ShedType.SINKING,
            max_treadles_per_pick=max(1, per_pick),
        )
        if self.drawing is not None:
            picks = self.picks()
            draft = make_draft(
                loom,
                self.threading,
                tieup=[] if self.treadle_mode else None,
                treadling=[[] for _ in range(picks)] if self.treadle_mode else None,
                liftplan=None if self.treadle_mode else [[] for _ in range(picks)],
            )
        else:
            draft = make_draft(
                loom,
                self.threading,
                tieup=self.tieup,
                treadling=self.treadling,
                liftplan=self.liftplan,
            )
        yarns = {y.id: y for y in yarns_from_document(json.loads(BUILTIN_YARNS.read_text()))}
        draft.palette = [
            PaletteEntry(Color(*rgb), self.yarns.get(i)) for i, rgb in enumerate(self.palette)
        ]
        draft.yarns = {yid: yarns[yid] for yid in self.yarns.values()}
        draft.warp_colors = np.array(self.warp_colors or [0] * draft.num_ends, dtype=np.intp)
        draft.weft_colors = np.array(self.weft_colors or [1] * draft.num_picks, dtype=np.intp)
        if self.cloth is not None:
            draft.sett_epcm, draft.ppcm, draft.structure = self.cloth
        draft.meta.title = self.title
        draft.meta.notes = self.source
        if self.drawing is not None:
            grid = np.zeros((draft.num_picks, draft.num_ends), dtype=np.bool_)
            for p, ends in enumerate(self.drawing):
                grid[p, [e - 1 for e in ends]] = True
            draft.drawing = grid
            draft = rederive(draft)
        draft.check_shapes()
        return draft


def _cycle(n: int, length: int, start: int = 1) -> list[int]:
    """start, start+1, ... wrapping at n, ``length`` values (1-based)."""
    return [(start - 1 + i) % n + 1 for i in range(length)]


def _point(n: int) -> list[int]:
    """1, 2, ..., n, n-1, ..., 2: a point draw on n shafts."""
    return [*range(1, n + 1), *range(n - 1, 1, -1)]


def _twill_lifts(n: int, up: list[int], picks: int) -> list[list[int]]:
    """Liftplan of a straight twill on n shafts: pick p raises the shafts at offsets
    ``up`` from shaft p, wrapping."""
    return [sorted((p + o) % n + 1 for o in up) for p in range(picks)]


def _satin(n: int, move: int, picks: int) -> list[list[int]]:
    """Satin: one shaft per pick, advancing by the move number (counter)."""
    return [[(p * move) % n + 1] for p in range(picks)]


DEFINITION = "Constructed by Thrums from the structure's definition"


def specs() -> list[Spec]:
    log_cabin_ends = [0, 1] * 4 + [1, 0] * 4  # dark/light alternation, then reversed
    return [
        Spec(
            "constructed-twill-3-shaft",
            "1/2 twill on 3 shafts, three-color warp stripes",
            f"{DEFINITION}: 1/2 straight twill.",
            3,
            True,
            [[s] for s in _cycle(3, 12)],
            tieup=[[1], [2], [3]],
            treadling=[[t] for t in _cycle(3, 9)],
            palette=[(160, 40, 40), (240, 235, 220), (40, 70, 140)],
            warp_colors=[0] * 4 + [2] * 4 + [0] * 4,
            weft_colors=[1] * 9,
        ),
        Spec(
            "constructed-log-cabin",
            "Log cabin, plain weave color-and-weave",
            f"{DEFINITION}: plain weave with alternating dark and light threads that "
            "change phase every 8 threads.",
            2,
            True,
            [[s] for s in _cycle(2, 16)],
            tieup=[[1], [2]],
            treadling=[[t] for t in _cycle(2, 16)],
            warp_colors=log_cabin_ends,
            weft_colors=log_cabin_ends,
        ),
        Spec(
            "constructed-satin-8",
            "8-shaft satin, move 3",
            f"{DEFINITION}: 8-end satin with counter 3.",
            8,
            True,
            [[s] for s in _cycle(8, 16)],
            tieup=[[(t * 3) % 8 + 1] for t in range(8)],
            treadling=[[t] for t in _cycle(8, 16)],
        ),
        Spec(
            "constructed-satin-16-liftplan-sinking",
            "16-shaft satin, move 3, liftplan on a sinking shed",
            f"{DEFINITION}: 16-end satin with counter 3; the one selected shaft sinks.",
            16,
            False,
            [[s] for s in _cycle(16, 32)],
            liftplan=_satin(16, 3, 32),
        ),
        Spec(
            "constructed-point-twill-12-sinking",
            "12-shaft point twill on a countermarch (sinking shed)",
            f"{DEFINITION}: 4/8 twill tie-up, point threading and treadling.",
            12,
            False,
            [[s] for s in _point(12)],
            tieup=[_cycle(12, 4, t) for t in range(1, 13)],
            treadling=[[t] for t in _point(12)],
        ),
        Spec(
            "constructed-twill-20-liftplan-sinking",
            "20-shaft twill, liftplan on a sinking shed, weft stripes",
            f"{DEFINITION}: 5/5/2/8 straight twill.",
            20,
            False,
            [[s] for s in _cycle(20, 40)],
            liftplan=_twill_lifts(20, [0, 1, 2, 3, 4, 10, 11], 20),
            palette=[(30, 30, 30), (230, 225, 210), (190, 120, 40)],
            weft_colors=[1, 1, 2, 2, 1] * 4,
        ),
        Spec(
            "constructed-twill-24-liftplan",
            "24-shaft 12/12 twill, liftplan",
            f"{DEFINITION}: 12/12 straight twill.",
            24,
            True,
            [[s] for s in _cycle(24, 48)],
            liftplan=_twill_lifts(24, list(range(12)), 24),
        ),
        Spec(
            "constructed-twill-32-liftplan",
            "32-shaft twill, liftplan, four-color warp",
            f"{DEFINITION}: 8/8/4/12 straight twill.",
            32,
            True,
            [[s] for s in _cycle(32, 32)],
            liftplan=_twill_lifts(32, [*range(8), *range(16, 20)], 32),
            palette=[(20, 40, 90), (235, 230, 215), (150, 30, 60), (60, 120, 60), (200, 160, 40)],
            warp_colors=[0, 2, 3, 4] * 8,
        ),
        Spec(
            "constructed-twill-yarns",
            "2/2 twill with yarns, sett and picks per cm",
            f"{DEFINITION}: 2/2 straight twill. Yarns are Thrums's built-in "
            "10/2 pearl cotton and 16/2 linen.",
            4,
            True,
            [[s] for s in _cycle(4, 16)],
            tieup=[[1, 2], [2, 3], [3, 4], [4, 1]],
            treadling=[[t] for t in _cycle(4, 16)],
            yarns={0: "generic/pearl-cotton-10-2", 1: "generic/linen-16-2"},
            cloth=(9.5, 9.0, Structure.TWILL),
        ),
        Spec(
            "constructed-skeleton-gaps",
            "Skeleton tie-up, unthreaded ends, doubled ends and blank picks",
            f"{DEFINITION}: a 6-shaft skeleton tie-up with two treadles a pick, "
            "plus ends on no shaft or on two shafts and picks with no treadle.",
            6,
            True,
            [[1], [2], [], [3], [4, 5], [6], [], [1, 6], [2], [3]],
            tieup=[[1], [2], [3], [4], [5], [6]],
            treadling=[[1, 4], [2, 5], [], [3, 6], [1, 2], [], [4, 5, 6], [6]],
        ),
        Spec(
            "constructed-draw-cloth",
            "Draw cloth: a small diamond drawn directly",
            "Drawn by hand for Thrums's draw cloth mode (DECISIONS, stage 11); the grids "
            "are derived from the drawing.",
            8,
            True,
            [[] for _ in range(9)],
            tieup=[[] for _ in range(8)],
            treadling=[],
            drawing=[
                [5],
                [4, 6],
                [3, 7],
                [2, 8],
                [1, 9],
                [2, 8],
                [3, 7],
                [4, 6],
                [5],
            ],
        ),
    ]


# ---------------------------------------------------------------- build


def main() -> None:
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    EXPECTED.mkdir(exist_ok=True)
    for spec in specs():
        save(spec.draft(), DRAFTS / f"{spec.name}.thrums", backup=False)
    built = {spec.name: spec for spec in specs()}
    for entry in manifest["drafts"]:
        name = entry["name"]
        if name in built:
            weave = built[name].weave()
        else:
            text = (DRAFTS / entry["file"]).read_bytes().decode("utf-8", errors="replace")
            weave = weave_from_wif(text)
        out = EXPECTED / f"{name}.json"
        out.write_text(json.dumps(expected_document(weave), indent=1) + "\n", encoding="utf-8")
    print(f"wrote {len(manifest['drafts'])} expected drawdowns")


if __name__ == "__main__":
    main()
