"""The reference corpus (tests/corpus/README.md): real and constructed drafts with
expected drawdowns worked out independently of Thrums (build.py)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from tests.helpers import parse_ascii
from thrums.convention import AMERICAN, EUROPEAN, Convention
from thrums.core.drawdown import compute_drawdown
from thrums.core.model import BoolGrid, ControlMode, Draft, ShedType
from thrums.io.native import load
from thrums.io.wif import load_wif
from thrums.ui.layout import Area
from thrums.ui.render import RenderOptions, layout_for, render_image
from thrums.ui.theme import LIGHT

CORPUS = Path(__file__).parent
DRAFTS = CORPUS / "drafts"
MANIFEST: dict[str, Any] = json.loads((CORPUS / "corpus.json").read_text(encoding="utf-8"))
ENTRIES: list[dict[str, Any]] = MANIFEST["drafts"]
NAMES = [e["name"] for e in ENTRIES]
LICENSES = {"MIT", "GPL-2.0-or-later", "CC-BY-4.0", "GPL-3.0-or-later"}  # GPL-3 compatible


def _open(entry: dict[str, Any]) -> Draft:
    path = DRAFTS / entry["file"]
    if path.suffix == ".wif":
        draft, _notes = load_wif(path)
        return draft
    return load(path)


def _expected(name: str) -> dict[str, Any]:
    data: dict[str, Any] = json.loads(
        (CORPUS / "expected" / f"{name}.json").read_text(encoding="utf-8")
    )
    return data


DRAFTS_BY_NAME = {e["name"]: _open(e) for e in ENTRIES}


# ---------------------------------------------------------------- the corpus itself


def test_every_file_is_listed_once_with_its_source_and_license() -> None:
    files = sorted(p.name for p in DRAFTS.iterdir())
    assert sorted(e["file"] for e in ENTRIES) == files
    assert len(set(NAMES)) == len(NAMES)
    for e in ENTRIES:
        assert e["source"], e["name"]
        assert e["license"] in LICENSES, e["name"]
        if e["program"] != "Thrums":
            assert e["url"], e["name"]
            assert (CORPUS / e["license_file"]).is_file(), e["name"]
        assert (CORPUS / "expected" / f"{e['name']}.json").is_file(), e["name"]


def test_the_corpus_covers_what_it_should() -> None:
    drafts = list(DRAFTS_BY_NAME.values())
    assert 20 <= len(drafts) <= 30
    shafts = {d.loom.num_shafts for d in drafts}
    assert min(shafts) == 2
    assert max(shafts) == 32
    assert {d.control_mode for d in drafts} == set(ControlMode)
    assert {d.loom.shed_type for d in drafts} == set(ShedType)
    liftplans = [d for d in drafts if d.control_mode is ControlMode.LIFTPLAN]
    assert any(d.loom.shed_type is ShedType.SINKING for d in liftplans)
    assert any(len(set(d.warp_colors) | set(d.weft_colors)) >= 3 for d in drafts)
    assert any(d.yarns and any(p.yarn_id for p in d.palette) for d in drafts)
    assert any(d.drawing is not None for d in drafts)
    assert any(not d.threading.any(axis=1).all() for d in drafts)  # unthreaded ends
    assert any((d.threading.sum(axis=1) > 1).any() for d in drafts)  # ends on two shafts
    programs = {e["program"] for e in ENTRIES if e["file"].endswith(".wif")}
    assert len(programs) >= 3


# ---------------------------------------------------------------- drawdowns and colors


@pytest.mark.parametrize("name", NAMES)
def test_drawdown_matches_the_reference(name: str) -> None:
    draft = DRAFTS_BY_NAME[name]
    expected = parse_ascii(_expected(name)["drawdown"])
    np.testing.assert_array_equal(compute_drawdown(draft), expected)


def _hex(draft: Draft, indices: Any) -> list[str]:
    colors = [draft.palette[i].color for i in indices]
    return [f"#{c.r:02x}{c.g:02x}{c.b:02x}" for c in colors]


@pytest.mark.parametrize("name", NAMES)
def test_thread_colors_match_the_reference(name: str) -> None:
    draft = DRAFTS_BY_NAME[name]
    expected = _expected(name)
    if expected["warp_colors"] is None and expected["weft_colors"] is None:
        pytest.skip("the file does not say what color its threads are")
    if expected["warp_colors"] is not None:
        assert _hex(draft, draft.warp_colors) == expected["warp_colors"]
    if expected["weft_colors"] is not None:
        assert _hex(draft, draft.weft_colors) == expected["weft_colors"]


# ---------------------------------------------------------------- conventions

CELL = 6


def _position(area: Area, r: int, c: int, draft: Draft, cv: Convention) -> tuple[int, int]:
    """Displayed (row, column) of data cell (r, c), from the convention's own words
    (SPEC section 15), not from the layout's mapping."""
    ends, picks, shafts = draft.num_ends, draft.num_picks, draft.num_shafts

    def end_col(e: int) -> int:  # end 1 at the right or at the left
        return ends - 1 - e if cv.end1_right else e

    def pick_row(p: int) -> int:  # pick 1 at the top or at the bottom
        return p if cv.picks_top_down else picks - 1 - p

    def shaft_row(s: int) -> int:  # shaft 1 next to the drawdown
        return shafts - 1 - s if cv.threading_above else s

    if area is Area.DRAWDOWN:
        return pick_row(r), end_col(c)
    if area is Area.THREADING:
        return shaft_row(c), end_col(r)
    if area is Area.TIEUP:
        return shaft_row(c), r  # treadle 1 next to the drawdown
    return pick_row(r), c  # treadling or liftplan: treadle or shaft 1 next to the drawdown


def _inked(draft: Draft, convention: Convention) -> dict[Area, BoolGrid]:
    """Which cells of each grid are drawn dark, read back from a render."""
    options = RenderOptions(convention=convention, cell=CELL, grain=False)
    image = render_image(draft, LIGHT, options)
    layout = layout_for(draft, options)
    above = layout[Area.THREADING].y < layout[Area.DRAWDOWN].y
    assert above is convention.threading_above
    shapes = {
        Area.THREADING: draft.threading.shape,
        Area.DRAWDOWN: (draft.num_picks, draft.num_ends),
    }
    if draft.control_mode is ControlMode.LIFTPLAN:
        shapes[Area.LIFTPLAN] = draft.liftplan.shape
    else:
        shapes[Area.TIEUP] = draft.tieup.shape
        shapes[Area.TREADLING] = draft.treadling.shape
    out: dict[Area, BoolGrid] = {}
    for area, (rows, cols) in shapes.items():
        block = layout[area]
        grid = np.zeros((rows, cols), dtype=np.bool_)
        for r in range(rows):
            for c in range(cols):
                dr, dc = _position(area, r, c, draft, convention)
                px = image.pixelColor(
                    int((block.x + dc + 0.5) * CELL), int((block.y + dr + 0.5) * CELL)
                )
                grid[r, c] = px.lightness() < 128
        out[area] = grid
    return out


@pytest.mark.parametrize("convention", [AMERICAN, EUROPEAN], ids=["american", "european"])
@pytest.mark.parametrize("name", NAMES)
def test_the_drawing_shows_the_draft_in_each_convention(
    name: str, convention: Convention, qapp: Any
) -> None:
    draft = DRAFTS_BY_NAME[name]
    shed = draft.loom.shed_type
    inked = _inked(draft, convention)
    np.testing.assert_array_equal(inked[Area.DRAWDOWN], parse_ascii(_expected(name)["drawdown"]))
    np.testing.assert_array_equal(inked[Area.THREADING], draft.threading)
    if draft.control_mode is ControlMode.LIFTPLAN:
        shown = convention.displayed_selection(draft.liftplan, shed)
        np.testing.assert_array_equal(inked[Area.LIFTPLAN], shown)
    else:
        shown = convention.displayed_selection(draft.tieup, shed)
        np.testing.assert_array_equal(inked[Area.TIEUP], shown)
        np.testing.assert_array_equal(inked[Area.TREADLING], draft.treadling)
