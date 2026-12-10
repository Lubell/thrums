"""Stage 15 in the window: the Quantities section, and ``thrums quantities``."""

from __future__ import annotations

import dataclasses
from pathlib import Path

import pytest
from pytestqt.qtbot import QtBot

from tests.helpers import load_fixture
from tests.ui.gui import open_window
from thrums.cli import main
from thrums.core.model import Draft, PutUp, PutUpUnit, QuantityPlan
from thrums.core.yarn import CountSystem, Fiber, Yarn, YarnCount
from thrums.io.native import save
from thrums.ui.application import ThrumsApp
from thrums.ui.main_window import MainWindow

YARN = Yarn(
    "test/cotton-8-2", "8/2 cotton", Fiber.COTTON, count=YarnCount(CountSystem.COTTON, 8, 2)
)


def _draft() -> Draft:
    d = Draft.new(load_fixture("twill_2_2").draft.loom, 200, 40)
    d.sett_epcm = 8.0
    d.ppcm = 8.0
    d.yarns = {YARN.id: YARN}
    d.palette = [dataclasses.replace(d.palette[0], yarn_id=YARN.id), d.palette[1]]
    return d


def _window(app: ThrumsApp, qtbot: QtBot) -> MainWindow:
    w = open_window(app, qtbot, _draft())
    w.sidebar.quantities_section.header.setChecked(True)
    return w


def test_entering_a_length_shows_the_warp(thrums_app: ThrumsApp, qtbot: QtBot) -> None:
    w = _window(thrums_app, qtbot)
    panel = w.sidebar.quantities_panel
    assert "Enter the finished length of a piece." in panel.results.text()
    assert panel.warp_pct.text() == "10.0%"
    panel.length.setValue(100.0)
    assert w.document.draft.plan.finished_length_cm == 100.0
    assert "Warp: 200 ends, 1.80 m (1.97 yd) long" in panel.results.text()
    assert "8/2 cotton: warp 200 ends" in panel.results.text()
    assert w.document.undo()
    assert w.document.draft.plan.finished_length_cm is None


def test_every_field_goes_into_the_plan(thrums_app: ThrumsApp, qtbot: QtBot) -> None:
    w = _window(thrums_app, qtbot)
    p = w.sidebar.quantities_panel
    p.length.setValue(150.0)
    p.pieces.setValue(3)
    p.extra.setValue(10.0)
    p.waste.setValue(80.0)
    p.warp_pct.setValue(12.5)
    p.weft_pct.setValue(7.0)
    plan = w.document.draft.plan
    assert (plan.finished_length_cm, plan.pieces, plan.extra_per_piece_cm) == (150.0, 3, 10.0)
    assert (plan.loom_waste_cm, plan.warp_allowance_pct, plan.weft_takeup_pct) == (80.0, 12.5, 7.0)
    p.length.setValue(0.0)  # "Not set"
    assert w.document.draft.plan.finished_length_cm is None


def test_put_up_rows_follow_the_yarns(thrums_app: ThrumsApp, qtbot: QtBot) -> None:
    w = _window(thrums_app, qtbot)
    p = w.sidebar.quantities_panel
    assert list(p._put_up_rows) == [YARN.id]
    box, unit = p._put_up_rows[YARN.id]
    p.length.setValue(100.0)
    box.setValue(454.0)
    assert w.document.draft.plan.put_ups == {YARN.id: PutUp(454.0, PutUpUnit.GRAMS)}
    assert "To buy: 1 of 454 g (16.0 oz) each" in p.results.text()
    box, unit = p._put_up_rows[YARN.id]
    unit.setCurrentIndex(unit.findData(PutUpUnit.METERS))
    unit.activated.emit(unit.currentIndex())
    assert w.document.draft.plan.put_ups[YARN.id].unit is PutUpUnit.METERS
    box, _ = p._put_up_rows[YARN.id]
    box.setValue(0.0)
    assert w.document.draft.plan.put_ups == {}


def test_imperial_units(thrums_app: ThrumsApp, qtbot: QtBot) -> None:
    thrums_app.set_units("imperial")
    w = _window(thrums_app, qtbot)
    p = w.sidebar.quantities_panel
    assert p.waste.text() == "27.0 in"
    p.length.setValue(36.0)  # inches
    assert w.document.draft.plan.finished_length_cm == pytest.approx(36 * 2.54)
    box, _ = p._put_up_rows[YARN.id]
    box.setValue(16.0)  # ounces
    put_up = w.document.draft.plan.put_ups[YARN.id]
    assert put_up.unit is PutUpUnit.GRAMS
    assert put_up.amount == pytest.approx(453.59, abs=0.01)


def test_measured_piece_can_set_the_next_plan(thrums_app: ThrumsApp, qtbot: QtBot) -> None:
    w = _window(thrums_app, qtbot)
    p = w.sidebar.quantities_panel
    assert not p.comparison.isVisible()
    assert not p.use_measured.isEnabled()
    p.on_loom.setValue(120.0)
    p.off_loom.setValue(110.0)
    p.finished.setValue(102.0)
    text = p.comparison.text()
    assert text == "Take-up 8.3%, shrinkage 7.3%, together 15.0% (planned 10%)."
    assert p.use_measured.isEnabled()
    p.use_measured.click()
    assert w.document.draft.plan.warp_allowance_pct == 15.0
    assert not p.use_measured.isEnabled()


def test_a_saved_plan_opens_again(thrums_app: ThrumsApp, qtbot: QtBot, tmp_path: Path) -> None:
    d = _draft()
    d.plan = QuantityPlan(finished_length_cm=90.0, pieces=2)
    path = tmp_path / "plan.thrums"
    save(d, path)
    w = thrums_app.open_path(path)
    assert w is not None
    assert w.document.draft.plan == d.plan
    assert w.sidebar.quantities_panel.length.text() == "90.0 cm"


def test_cli_prints_quantities(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    d = _draft()
    d.plan = QuantityPlan(finished_length_cm=100.0, put_ups={YARN.id: PutUp(454, PutUpUnit.GRAMS)})
    path = tmp_path / "plan.thrums"
    save(d, path)
    assert main(["quantities", str(path)]) == 0
    out = capsys.readouterr().out
    assert "Warp length: 1.80 m (1.97 yd)" in out
    assert "To buy: 1 of 454 g (16.0 oz) each" in out
    assert main(["quantities", str(path), "--units", "imperial"]) == 0
    assert "Warp length: 1.97 yd (1.80 m)" in capsys.readouterr().out
