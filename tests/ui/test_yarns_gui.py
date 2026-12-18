"""Stage 9 in the window: yarn library, yarn editor, cloth panel, units, palette links."""

from __future__ import annotations

import dataclasses
import json
from collections.abc import Callable
from typing import Any

import pytest
from PySide6.QtWidgets import QDialog
from pytestqt.qtbot import QtBot

from tests.helpers import load_fixture
from tests.ui.gui import open_window
from thrums.core.model import Color, Draft, PaletteEntry
from thrums.core.sett import Structure
from thrums.core.yarn import CountSystem, Fiber, Yarn, load_yarn_file
from thrums.io.native import CURRENT_VERSION
from thrums.ui.application import ThrumsApp
from thrums.ui.dialogs.colors import ColorDialog
from thrums.ui.dialogs.yarn_browser import YarnBrowser
from thrums.ui.dialogs.yarn_editor import YarnEditor
from thrums.ui.main_window import MainWindow

LINEN = "generic/linen-16-2"


def _answer(dialog_type: type[QDialog], fill: Callable[[Any], bool]) -> Callable[[QDialog], bool]:
    def run(dialog: QDialog) -> bool:
        assert isinstance(dialog, dialog_type)
        return fill(dialog)

    return run


def _add_from_library(w: MainWindow, yarn_id: str) -> None:
    def choose(dialog: YarnBrowser) -> bool:
        assert dialog.select(yarn_id)
        return True

    w.run_dialog = _answer(YarnBrowser, choose)  # type: ignore[method-assign, assignment]
    w.sidebar.yarns_panel.library_button.click()


def _measure(w: MainWindow, yarn_id: str, wpi: float) -> None:
    def fill(editor: YarnEditor) -> bool:
        editor.wpi.setValue(wpi)
        # A measured WPI needs its own source: the built-in source covers only the grist.
        assert not editor.ok.isEnabled()
        assert "Source" in editor.problem.text()
        editor.source.setText("measured by me")
        assert editor.ok.isEnabled()
        return True

    w.run_dialog = _answer(YarnEditor, fill)  # type: ignore[method-assign, assignment]
    assert w.ask_edit_yarn(yarn_id)


def _link_warp(w: MainWindow, yarn_id: str) -> None:
    def fill(dialog: ColorDialog) -> bool:
        dialog.yarn.setCurrentIndex(dialog.yarn.findData(yarn_id))
        return True

    w.run_dialog = _answer(ColorDialog, fill)  # type: ignore[method-assign, assignment]
    assert w.edit_color(0)


def test_adding_a_yarn_and_seeing_the_estimate(thrums_app: ThrumsApp, qtbot: QtBot) -> None:
    """Stage 9 acceptance: add a yarn, then see the sett estimate."""
    w = open_window(thrums_app, qtbot)
    w.sidebar.cloth_section.header.click()  # starts collapsed: open it
    cloth = w.sidebar.cloth_panel
    assert "Link the warp color to a yarn" in cloth.estimate.text()
    _add_from_library(w, LINEN)
    assert LINEN in w.document.draft.yarns
    assert [r.yarn.id for r in w.sidebar.yarns_panel.rows] == [LINEN]
    assert w.sidebar.yarns_section.header.text() == "Yarns (1)"
    _link_warp(w, LINEN)
    assert w.document.draft.palette[0].yarn_id == LINEN
    assert "Choose the structure" in cloth.estimate.text()
    cloth.structure.setCurrentIndex(cloth.structure.findData(Structure.PLAIN))
    cloth.structure.activated.emit(cloth.structure.currentIndex())
    assert w.document.draft.structure is Structure.PLAIN
    # Stage 16: before measuring, the estimate comes from the count (Ashenhurst).
    text = cloth.estimate.text()
    assert text.startswith("Estimate for 16/2 linen: 8.7 ends per cm (22.0 per inch)")
    assert "Ashenhurst" in text
    assert "closest sett" in text
    _measure(w, LINEN, 20.0)
    text = cloth.estimate.text()
    assert text.startswith("Estimate for 16/2 linen: 3.9 ends per cm (10.0 per inch)")
    assert "Basis: WPI rule of thumb (plain weave = WPI / 2)." in text
    assert "weave a sample" in text
    assert cloth.use_estimate.isVisible()
    cloth.use_estimate.click()
    assert w.document.draft.sett_epcm == 3.9
    assert cloth.in_reed.text().startswith("1.0 cm")  # 4 ends at 3.9 per cm


def test_the_library_copy_stays_untouched(thrums_app: ThrumsApp, qtbot: QtBot) -> None:
    w = open_window(thrums_app, qtbot)
    _add_from_library(w, LINEN)
    _measure(w, LINEN, 20.0)
    assert thrums_app.yarns.get(LINEN).wpi is None  # type: ignore[union-attr]
    assert w.document.draft.yarns[LINEN].wpi == 20.0
    assert not w.add_yarn(w.document.draft.yarns[LINEN])  # already there, unchanged
    assert "already in this draft" in w.statusBar().currentMessage()


def test_sett_far_from_estimate_shows_in_warnings(thrums_app: ThrumsApp, qtbot: QtBot) -> None:
    w = open_window(thrums_app, qtbot)
    _add_from_library(w, LINEN)
    _measure(w, LINEN, 20.0)
    _link_warp(w, LINEN)
    assert w.set_structure(Structure.PLAIN)
    assert w.set_sett(8.0)
    w.refresh_warnings()
    rules = [r.violation.rule for r in w.sidebar.warnings.rows]
    assert "sett_far_from_estimate" in rules
    thrums_app.settings.sett_margin = 2.0  # margin is a setting: 200%
    w.document.set_config(thrums_app.validation_config())
    w.refresh_warnings()
    assert "sett_far_from_estimate" not in [r.violation.rule for r in w.sidebar.warnings.rows]


def test_sett_box_and_units(thrums_app: ThrumsApp, qtbot: QtBot) -> None:
    w = open_window(thrums_app, qtbot)
    cloth = w.sidebar.cloth_panel
    cloth.sett.setValue(10.0)
    assert w.document.draft.sett_epcm == 10.0
    assert w.document.undo_label == "Set sett"
    assert cloth.sett.text() == "10.0 per cm"  # American number format, whatever the locale
    w.actions_by_name["units_imperial"].trigger()
    assert thrums_app.settings.units == "imperial"
    assert cloth.sett.text() == "25.4 per inch"
    assert cloth.in_reed.text() == "0.2 in (0.4 cm)"
    cloth.sett.setValue(20.0)  # per inch
    assert w.document.draft.sett_epcm == pytest.approx(20 / 2.54)
    cloth.sett.setValue(0.0)  # "Not set"
    assert w.document.draft.sett_epcm is None
    cloth.picks.setValue(25.4)
    assert w.document.draft.ppcm == pytest.approx(10.0)
    w.actions_by_name["units_metric"].trigger()
    assert cloth.picks.text() == "10.0 per cm"


def test_new_yarn_with_live_grist_and_save_to_my_yarns(thrums_app: ThrumsApp, qtbot: QtBot) -> None:
    w = open_window(thrums_app, qtbot)
    saved_paths: list[str] = []

    def fill(editor: YarnEditor) -> bool:
        editor.name.setText("Cottolin")
        editor.fiber.setCurrentIndex(editor.fiber.findData(Fiber.BLEND))
        editor.count.setText("22/2")
        assert editor.grist.text() == "Choose the count system."
        assert not editor.ok.isEnabled()
        editor.system.setCurrentIndex(editor.system.findData(CountSystem.COTTON))
        assert editor.grist.text() == "18,627 m/kg, 9,240 yd/lb"  # 22 * 840 / 2 = 9240
        editor.count.setText("Nm 34/2")
        assert "metric (Nm) count, not cotton" in editor.grist.text()
        editor.system.setCurrentIndex(0)
        assert editor.grist.text() == "17,000 m/kg, 8,433 yd/lb (read as Nm 34/2)"
        editor.wpi.setValue(30)
        assert editor.wpi_metric.text() == "about 11.8 wraps per cm"
        editor.source.setText("measured by me")
        editor.add_color(Color(200, 120, 60, "Rust"))
        editor.saved.connect(lambda p: saved_paths.append(str(p)))
        assert editor.save_to_my_yarns() is not None
        return True

    w.run_dialog = _answer(YarnEditor, fill)  # type: ignore[method-assign, assignment]
    assert w.ask_new_yarn()
    yarn = w.document.draft.yarns["my-yarns/cottolin"]
    assert yarn.count is not None
    assert yarn.count.label() == "Nm 34/2"
    assert yarn.colors == (Color(200, 120, 60, "Rust"),)
    assert saved_paths
    assert load_yarn_file(thrums_app.yarns_dir / "cottolin.json") == [yarn]
    assert thrums_app.yarns.get("my-yarns/cottolin") == yarn  # library reloaded


def test_choosing_a_yarn_offers_its_colors(thrums_app: ThrumsApp, qtbot: QtBot) -> None:
    d = load_fixture("twill_2_2").draft
    y = Yarn(
        id="my-yarns/a",
        name="A",
        fiber=Fiber.WOOL,
        colors=(Color(10, 20, 30, "Night"), Color(200, 190, 170, "Oat")),
    )
    d.yarns = {y.id: y}
    w = open_window(thrums_app, qtbot, d)

    def fill(dialog: ColorDialog) -> bool:
        assert dialog.yarn_color_buttons == []
        dialog.yarn.setCurrentIndex(dialog.yarn.findData(y.id))
        assert [b.text() for b in dialog.yarn_color_buttons] == ["Night", "Oat"]
        dialog.yarn_color_buttons[1].click()
        return True

    w.run_dialog = _answer(ColorDialog, fill)  # type: ignore[method-assign, assignment]
    assert w.edit_color(1)
    entry = w.document.draft.palette[1]
    assert entry == PaletteEntry(Color(200, 190, 170, "Oat"), y.id)
    row = w.sidebar.yarns_panel.rows[0]
    assert "4 picks" in row.detail.text()


def test_removing_a_yarn_unlinks_and_undoes(thrums_app: ThrumsApp, qtbot: QtBot) -> None:
    d: Draft = load_fixture("twill_2_2").draft
    y = Yarn(id="my-yarns/a", name="A", fiber=Fiber.WOOL)
    d.yarns = {y.id: y}
    d.palette = [dataclasses.replace(d.palette[0], yarn_id=y.id), d.palette[1]]
    w = open_window(thrums_app, qtbot, d)
    w.sidebar.yarns_section.header.click()  # starts collapsed: open it
    before = w.document.draft.copy()
    w.sidebar.yarns_panel.select(y.id)
    w.sidebar.yarns_panel.remove_button.click()
    assert w.document.draft.yarns == {}
    assert w.document.draft.palette[0].yarn_id is None
    assert w.sidebar.yarns_panel.empty.isVisible()
    w.actions_by_name["undo"].trigger()
    assert w.document.draft == before


def test_browser_filters(thrums_app: ThrumsApp, qtbot: QtBot) -> None:
    b = YarnBrowser(thrums_app.yarns, imperial=True)
    qtbot.addWidget(b)
    assert len(b.visible_yarns()) == 12
    b.fiber.setCurrentIndex(b.fiber.findData(Fiber.LINEN))
    assert {y.fiber for y in b.visible_yarns()} == {Fiber.LINEN}
    b.fiber.setCurrentIndex(0)
    b.system.setCurrentIndex(b.system.findData(CountSystem.COTTON))
    assert len(b.visible_yarns()) == 5
    b.system.setCurrentIndex(0)
    b.min_grist.setValue(3000)  # yd/lb, because the browser shows imperial
    b.max_grist.setValue(4000)
    assert sorted(y.id for y in b.visible_yarns()) == [
        "generic/cotton-8-2-unmercerized",
        "generic/linen-20-2",
    ]
    b.search.setText("zzz")
    assert b.visible_yarns() == []
    assert not b.add_button.isEnabled()
    assert "No yarns match" in b.details.text()


def test_drafts_with_yarns_save_and_open(
    thrums_app: ThrumsApp, qtbot: QtBot, tmp_path: object
) -> None:
    from pathlib import Path

    w = open_window(thrums_app, qtbot)
    _add_from_library(w, LINEN)
    _link_warp(w, LINEN)
    w.set_structure(Structure.TWILL)
    w.set_sett(12.0)
    path = Path(str(tmp_path)) / "linen.thrums"
    w.ask_save_path = lambda: path  # type: ignore[method-assign]
    assert w.save()
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["version"] == CURRENT_VERSION  # saved in today's format
    assert data["cloth"] == {"sett_epcm": 12.0, "ppcm": None, "structure": "TWILL"}
    assert list(data["yarns"]) == [LINEN]


def test_colors_menu_links_palette_colors_to_the_yarn(thrums_app: ThrumsApp, qtbot: QtBot) -> None:
    w = open_window(thrums_app, qtbot)
    panel = w.sidebar.yarns_panel
    _add_from_library(w, LINEN)
    assert "not linked to a color yet" in panel.rows[0].detail.text()
    assert "Use Colors in the Yarns section" in w.statusBar().currentMessage()
    panel.fill_colors_menu()
    actions = [a for a in panel.colors_menu.actions() if a.isCheckable()]
    assert [a.text() for a in actions] == [
        f"{i + 1}  {e.color.name}" for i, e in enumerate(w.document.draft.palette)
    ]
    assert not any(a.isChecked() for a in actions)
    actions[0].setChecked(True)
    assert w.document.draft.palette[0].yarn_id == LINEN
    assert w.document.undo_label == "Link color to yarn"
    assert "4 ends" in panel.rows[0].detail.text()
    assert "Choose the structure" in w.sidebar.cloth_panel.estimate.text()
    panel.fill_colors_menu()
    actions = [a for a in panel.colors_menu.actions() if a.isCheckable()]
    assert actions[0].isChecked()
    actions[0].setChecked(False)
    assert w.document.draft.palette[0].yarn_id is None
    assert w.document.undo_label == "Unlink color from yarn"
    w.actions_by_name["undo"].trigger()
    assert w.document.draft.palette[0].yarn_id == LINEN


def test_colors_menu_names_a_color_another_yarn_has(thrums_app: ThrumsApp, qtbot: QtBot) -> None:
    d = load_fixture("twill_2_2").draft
    a = Yarn(id="my-yarns/a", name="A", fiber=Fiber.WOOL)
    b = Yarn(id="my-yarns/b", name="B", fiber=Fiber.WOOL)
    d.yarns = {a.id: a, b.id: b}
    d.palette = [dataclasses.replace(d.palette[0], yarn_id=b.id), d.palette[1]]
    w = open_window(thrums_app, qtbot, d)
    panel = w.sidebar.yarns_panel
    panel.select(a.id)
    panel.fill_colors_menu()
    first = next(x for x in panel.colors_menu.actions() if x.isCheckable())
    assert first.text().endswith("(now B)")
    first.setChecked(True)  # moves the color from B to A
    assert w.document.draft.palette[0].yarn_id == a.id
    panel.select(None)
    assert not panel.colors_button.isEnabled()
