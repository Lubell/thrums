"""Stage 14: loom cards on paper (``ui/cards_pdf.py``), in the window and from the CLI."""

from __future__ import annotations

import re
from pathlib import Path

import numpy as np
import pytest
from pytestqt.qtbot import QtBot

from tests.helpers import load_fixture
from tests.ui.gui import open_window
from thrums.cards import loom_cards
from thrums.cli import main
from thrums.core.loom import LoomProfile, LoomType
from thrums.core.model import ControlMode, Draft, ShedType
from thrums.io.native import save
from thrums.ui.application import ThrumsApp
from thrums.ui.cards_pdf import MARGIN, Box, Op, Text, cards_pdf_bytes, layout_pages, page_points
from thrums.ui.export import Paper


def _long_draft(ends: int = 200, picks: int = 300) -> Draft:
    loom = LoomProfile("Jack", LoomType.FLOOR_JACK, 4, 4, ControlMode.TREADLE, ShedType.RISING)
    d = Draft.new(loom, ends, picks)
    d.meta.title = "Rosepath"
    order = [0, 1, 2, 3, 0, 3, 2, 1]
    d.threading[np.arange(ends), [order[i % 8] for i in range(ends)]] = True
    for t in range(4):
        d.tieup[t, [t, (t + 1) % 4]] = True
    d.treadling[np.arange(picks), [[0, 1, 2, 3, 2, 1][i % 6] for i in range(picks)]] = True
    return d


def _texts(pages: list[list[Op]]) -> list[str]:
    return [op.text for page in pages for op in page if isinstance(op, Text)]


def _page_count(pdf: bytes) -> int:
    return len(re.findall(rb"/Type\s*/Page\b", pdf))


def test_every_pick_gets_a_box_and_every_end_a_number(qapp: object) -> None:
    d = _long_draft()
    pages = layout_pages(loom_cards(d))
    assert len(pages) > 1
    boxes = sum(isinstance(op, Box) for page in pages for op in page)
    assert boxes == d.num_picks
    texts = _texts(pages)
    for n in (1, 150, 300):
        assert texts.count(f"Pick {n}") == 1
    assert "Ends 1-8" in texts
    assert "Ends 193-200" in texts
    assert "Repeat 50 of 50" in texts  # picks repeat every 6
    assert "Repeat 25 of 25" in texts  # ends repeat every 8


def test_everything_stays_inside_the_margins(qapp: object) -> None:
    for paper in (Paper.LETTER, Paper.A4):
        width, height = page_points(paper)
        for page in layout_pages(loom_cards(_long_draft()), paper):
            for op in page:
                if isinstance(op, Text | Box):
                    r = op.rect
                    assert r.left() >= MARGIN - 0.01
                    assert r.top() >= MARGIN - 0.01
                    assert r.bottom() <= height - MARGIN + 0.01
                    if isinstance(op, Box) or op.text.startswith(("Pick", "Ends", "Treadle")):
                        assert r.left() < width - MARGIN


def test_pdf_pages_and_paper(qapp: object) -> None:
    cards = loom_cards(_long_draft())
    letter = cards_pdf_bytes(cards, Paper.LETTER)
    assert letter.startswith(b"%PDF")
    assert _page_count(letter) == len(layout_pages(cards, Paper.LETTER))
    assert b"/MediaBox [0 0 612" in letter
    a4 = cards_pdf_bytes(cards, Paper.A4)
    assert b"/MediaBox [0 0 595" in a4
    with pytest.raises(ValueError, match="Letter or A4"):
        page_points(Paper.FIT)


def test_a_small_draft_fits_on_one_page(qapp: object) -> None:
    cards = loom_cards(load_fixture("twill_2_2").draft)
    assert len(layout_pages(cards)) == 1
    assert _page_count(cards_pdf_bytes(cards)) == 1


def test_export_cards_from_the_window(thrums_app: ThrumsApp, qtbot: QtBot, tmp_path: Path) -> None:
    w = open_window(thrums_app, qtbot, load_fixture("point_twill").draft)
    assert w.actions_by_name["export_cards"].text() == "Export Loom &Cards..."
    target = tmp_path / "cards.pdf"
    w.ask_cards_path = lambda: target  # type: ignore[method-assign]
    w.actions_by_name["export_cards"].trigger()
    data = target.read_bytes()
    assert data.startswith(b"%PDF")
    assert b"/MediaBox [0 0 595" in data  # A4 with metric units
    assert not w.document.dirty
    assert "Exported cards.pdf" in w.statusBar().currentMessage()


def test_export_cards_failure_is_explained(
    thrums_app: ThrumsApp, qtbot: QtBot, tmp_path: Path
) -> None:
    w = open_window(thrums_app, qtbot, load_fixture("twill_2_2").draft)
    errors: list[str] = []
    w.show_error = lambda title, text: errors.append(text)  # type: ignore[method-assign]
    w.ask_cards_path = lambda: tmp_path / "missing" / "cards.pdf"  # type: ignore[method-assign]
    assert not w.export_cards()
    assert len(errors) == 1
    assert "could not write" in errors[0]


@pytest.fixture
def twill(tmp_path: Path) -> Path:
    path = tmp_path / "twill.thrums"
    save(load_fixture("twill_2_2").draft, path)
    return path


def test_cli_prints_text_cards(twill: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["cards", str(twill)]) == 0
    out = capsys.readouterr().out
    assert "THREADING: THE SHAFTS FOR EACH END, END 1 FIRST" in out
    assert "Pick 1" in out


def test_cli_writes_text_and_pdf(
    qapp: object, twill: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    txt, pdf = tmp_path / "cards.txt", tmp_path / "cards.pdf"
    assert main(["cards", str(twill), "-o", str(txt)]) == 0
    assert txt.read_text(encoding="utf-8").startswith("2/2 twill")
    assert main(["cards", str(twill), "-o", str(pdf), "--paper", "a4"]) == 0
    assert b"/MediaBox [0 0 595" in pdf.read_bytes()
    assert main(["cards", str(twill), "-o", str(pdf)]) == 2
    assert "already exists; use --force" in capsys.readouterr().err


@pytest.mark.parametrize(
    ("args", "message"),
    [
        (["-o", "cards.doc"], "loom cards are written as .txt or .pdf"),
        (["-o", "cards.txt", "--paper", "a4"], "--paper is only for .pdf output"),
        (["--paper", "a4"], "--paper is only for .pdf output"),
    ],
)
def test_cli_rejects_bad_options(
    twill: Path,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    args: list[str],
    message: str,
) -> None:
    args = [str(tmp_path / a) if a.startswith("cards.") else a for a in args]
    assert main(["cards", str(twill), *args]) == 2
    assert message in capsys.readouterr().err
