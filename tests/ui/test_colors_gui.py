"""Stage 8 in the window: palette, painting color bands, eyedropper, sequences, thread mode."""

from __future__ import annotations

import numpy as np
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QDialog
from pytestqt.qtbot import QtBot

from tests.helpers import load_fixture
from tests.ui.gui import click, drag, open_window
from thrums.core.colors import SWATCHES
from thrums.core.model import Color, Draft, PaletteEntry
from thrums.ui.application import ThrumsApp
from thrums.ui.canvas import Cell, Tool
from thrums.ui.dialogs.colors import ColorDialog, ReplaceColorDialog, SequenceDialog
from thrums.ui.layout import Area
from thrums.ui.main_window import MainWindow
from thrums.ui.render import DrawdownMode, fabric_pixels, thread_pixels


def _draft() -> Draft:
    d = load_fixture("twill_2_2").draft
    d.palette = [*d.palette, PaletteEntry(SWATCHES[0]), PaletteEntry(SWATCHES[2])]
    return d


def test_painting_the_warp_band_is_one_undo_step(thrums_app: ThrumsApp, qtbot: QtBot) -> None:
    w = open_window(thrums_app, qtbot, _draft())
    before = w.document.draft.copy()
    w.sidebar.palette_panel.chips[2].click()
    assert w.canvas.current_color == 2
    drag(qtbot, w.canvas, [(Area.WARP_COLORS, e, 0) for e in range(4)])
    assert w.document.draft.warp_colors.tolist() == [2, 2, 2, 2]
    assert w.document.undo_label == "Color warp"
    w.actions_by_name["undo"].trigger()
    assert w.document.draft == before


def test_painting_the_weft_band(thrums_app: ThrumsApp, qtbot: QtBot) -> None:
    w = open_window(thrums_app, qtbot, _draft())
    w.set_current_color(3)
    click(qtbot, w.canvas, (Area.WEFT_COLORS, 1, 0))
    assert w.document.draft.weft_colors.tolist() == [1, 3, 1, 1]


def test_eyedropper_picks_the_visible_thread(thrums_app: ThrumsApp, qtbot: QtBot) -> None:
    d = _draft()
    d.warp_colors[:] = 2
    d.weft_colors[:] = 3
    w = open_window(thrums_app, qtbot, d)
    w.set_tool(Tool.PICK)
    dd = w.document.drawdown()
    pick, end = map(int, np.argwhere(dd)[0])  # a cell where the warp is on top
    click(qtbot, w.canvas, (Area.DRAWDOWN, pick, end))
    assert w.canvas.current_color == 2
    assert w.sidebar.palette_panel.current == 2
    pick, end = map(int, np.argwhere(~dd)[0])
    click(qtbot, w.canvas, (Area.DRAWDOWN, pick, end))
    assert w.canvas.current_color == 3
    assert w.document.draft == d  # picking never edits


def test_adding_a_swatch_makes_it_current(thrums_app: ThrumsApp, qtbot: QtBot) -> None:
    w = open_window(thrums_app, qtbot)
    n = len(w.document.draft.palette)
    w.sidebar.palette_panel.add_menu.actions()[4].trigger()  # Weld
    assert len(w.document.draft.palette) == n + 1
    assert w.document.draft.palette[-1].color == SWATCHES[4]
    assert w.canvas.current_color == n
    assert len(w.sidebar.palette_panel.chips) == n + 1
    assert w.sidebar.palette_panel.chips[n].isChecked()


def test_other_color_and_edit_use_the_color_dialog(thrums_app: ThrumsApp, qtbot: QtBot) -> None:
    w = open_window(thrums_app, qtbot)

    def fill(dialog: QDialog) -> bool:
        assert isinstance(dialog, ColorDialog)
        dialog.name.setText("Rust")
        dialog.hex.setText("#B5653A")
        dialog.hex.textEdited.emit("#B5653A")
        return True

    w.run_dialog = fill  # type: ignore[method-assign]
    assert w.add_color(None)
    assert w.document.draft.palette[-1].color == Color(0xB5, 0x65, 0x3A, "Rust")
    assert w.edit_color(0)
    assert w.document.draft.palette[0].color.name == "Rust"


def test_removing_a_used_color_asks_for_a_replacement(thrums_app: ThrumsApp, qtbot: QtBot) -> None:
    d = _draft()
    d.warp_colors[:2] = 2
    w = open_window(thrums_app, qtbot, d)
    before = w.document.draft.copy()
    seen: list[str] = []

    def choose(dialog: QDialog) -> bool:
        assert isinstance(dialog, ReplaceColorDialog)
        seen.append(dialog.findChildren(type(dialog.replacement))[0].currentText())
        dialog.replacement.setCurrentIndex(dialog.replacement.findData(3))
        return True

    w.run_dialog = choose  # type: ignore[method-assign]
    assert w.remove_color(2)
    assert seen
    assert len(w.document.draft.palette) == 3
    assert w.document.draft.warp_colors.tolist()[:2] == [2, 2]  # Madder, now color 3
    w.document.undo()
    assert w.document.draft == before


def test_sequence_dialog_repeats_an_order(thrums_app: ThrumsApp, qtbot: QtBot) -> None:
    w = open_window(thrums_app, qtbot, _draft())

    def fill(dialog: QDialog) -> bool:
        assert isinstance(dialog, SequenceDialog)
        dialog.order.setText("1 Indigo, 1 Madder")
        assert dialog.buttons.button(dialog.buttons.StandardButton.Ok).isEnabled()
        return True

    w.run_dialog = fill  # type: ignore[method-assign]
    w.actions_by_name["color_sequence"].trigger()
    assert w.document.draft.warp_colors.tolist() == [2, 3, 2, 3]
    assert w.document.undo_label == "Warp color sequence"
    w.actions_by_name["weft_as_warp"].trigger()
    assert w.document.draft.weft_colors.tolist() == [2, 3, 2, 3]


def test_sequence_dialog_shows_problems(thrums_app: ThrumsApp, qtbot: QtBot) -> None:
    dialog = SequenceDialog(_draft(), thrums_app.theme)
    qtbot.addWidget(dialog)
    ok = dialog.buttons.button(dialog.buttons.StandardButton.Ok)
    dialog.order.setText("3 Woad")
    assert not ok.isEnabled()
    assert "Woad" in dialog.problem.text()
    dialog.weft.setChecked(True)
    dialog.order.setText("2 Indigo")
    dialog.first.setValue(3)
    assert ok.isEnabled()
    warp, indices, colors = dialog.result_colors()
    assert (warp, indices, colors) == (False, [2, 3], [2, 2])


def test_thread_drawdown_from_the_view_menu(thrums_app: ThrumsApp, qtbot: QtBot) -> None:
    w = open_window(thrums_app, qtbot)
    w.actions_by_name["drawdown_thread"].trigger()
    assert thrums_app.settings.drawdown == "thread"
    assert w.canvas.options.drawdown is DrawdownMode.THREAD
    assert w.actions_by_name["drawdown_thread"].isChecked()


def test_thread_pixels_show_top_thread_and_shadowed_crossing() -> None:
    part = np.array([[True, False]])
    warp = np.array([[200, 0, 0], [200, 0, 0]], np.float32)
    weft = np.array([[0, 0, 200]], np.float32)
    px = thread_pixels(part, warp, weft, 10)
    assert px.shape == (10, 20)

    def rgb(v: int) -> tuple[int, int, int]:
        return (v >> 16) & 0xFF, (v >> 8) & 0xFF, v & 0xFF

    center_warp = rgb(int(px[5, 5]))
    assert center_warp[0] > 180  # warp on top, nearly full color
    assert center_warp[2] == 0
    edge = rgb(int(px[5, 0]))
    assert edge[2] > 0  # the weft shows in the gap beside the warp
    assert edge[0] == 0
    center_weft = rgb(int(px[5, 15]))
    assert center_weft[2] > 180  # second cell: weft on top
    assert rgb(int(px[5, 1]))[0] < center_warp[0]  # shaded toward the edge


def _hover(qtbot: QtBot, w: MainWindow, cell: Cell) -> None:
    QTest.mouseMove(w.canvas.viewport(), w.canvas.cell_center(cell))
    qtbot.wait(10)


def test_hovering_a_band_names_the_color(thrums_app: ThrumsApp, qtbot: QtBot) -> None:
    w = open_window(thrums_app, qtbot, _draft())
    _hover(qtbot, w, (Area.WARP_COLORS, 2, 0))
    assert w.canvas.hover_cell == (Area.WARP_COLORS, 2, 0)
    name = w.document.draft.palette[0].color.name or "Color 1"
    assert w.canvas.color_tip == f"End 3, {name}"
    assert w.position_label.text() == w.canvas.color_tip
    # Painting under the pointer updates the tip at once.
    w.set_current_color(3)
    click(qtbot, w.canvas, (Area.WARP_COLORS, 2, 0))
    assert w.canvas.color_tip == "End 3, Madder"
    # The threading has no color tip.
    _hover(qtbot, w, (Area.THREADING, 0, 0))
    assert w.canvas.color_tip == ""


def test_eyedropper_hover_names_the_thread_on_top(thrums_app: ThrumsApp, qtbot: QtBot) -> None:
    d = _draft()
    d.warp_colors[:] = 2
    w = open_window(thrums_app, qtbot, d)
    _hover(qtbot, w, (Area.DRAWDOWN, 0, 0))
    assert w.canvas.color_tip == ""  # only while picking
    w.set_tool(Tool.PICK)
    pick, end = map(int, np.argwhere(w.document.drawdown())[0])
    _hover(qtbot, w, (Area.DRAWDOWN, pick, end))
    assert w.canvas.color_tip == f"End {end + 1}, Pick {pick + 1}: Indigo on top"


def test_sequence_dialog_offers_the_palette_names(thrums_app: ThrumsApp, qtbot: QtBot) -> None:
    dialog = SequenceDialog(_draft(), thrums_app.theme)
    qtbot.addWidget(dialog)
    assert [b.text() for b in dialog.color_buttons][2:] == ["3  Indigo", "4  Madder"]
    dialog.color_buttons[2].click()
    dialog.color_buttons[3].click()
    assert dialog.order.text() == "1 Indigo, 1 Madder"
    assert dialog.result_colors()[2] == [2, 3, 2, 3]
    dialog.show()
    qtbot.waitExposed(dialog)
    dialog.order.setText("2 blue")
    qtbot.wait(20)
    assert "The palette has" in dialog.problem.text()
    assert "Indigo, Madder" in dialog.problem.text()
    # The dialog grows for the message instead of squeezing the buttons.
    for button in dialog.color_buttons:
        assert button.height() >= button.minimumSizeHint().height()
    assert dialog.problem.height() >= dialog.problem.heightForWidth(dialog.problem.width())


def test_fabric_simulation_from_the_view_menu(thrums_app: ThrumsApp, qtbot: QtBot) -> None:
    w = open_window(thrums_app, qtbot)
    w.actions_by_name["drawdown_fabric"].trigger()
    assert thrums_app.settings.drawdown == "fabric"
    assert w.canvas.options.drawdown is DrawdownMode.FABRIC
    assert w.actions_by_name["drawdown_fabric"].isChecked()
    assert not w.actions_by_name["drawdown_thread"].isChecked()
    assert w.statusBar().currentMessage().startswith("Fabric simulation: Set the sett")


def test_fabric_pixels_widths_and_holes() -> None:
    part = np.array([[True]])
    warp = np.array([[200, 0, 0]], np.float32)
    weft = np.array([[0, 0, 200]], np.float32)
    narrow = np.array([0.4], np.float32)
    px = fabric_pixels(part, warp, weft, 10, narrow, narrow)
    assert px.shape == (10, 10)

    def rgb(v: int) -> tuple[int, int, int]:
        return (v >> 16) & 0xFF, (v >> 8) & 0xFF, v & 0xFF

    def alpha(v: int) -> int:
        return (v >> 24) & 0xFF

    assert rgb(int(px[5, 5]))[0] > 100  # the warp, on top, in the middle
    assert int(px[0, 0]) == 0  # a corner neither thread covers: transparent
    assert alpha(int(px[5, 0])) == 255
    assert rgb(int(px[5, 0]))[2] > 0  # the weft beneath, beside the narrow warp
    assert rgb(int(px[0, 5]))[0] > 0  # the warp runs the cell's full length
    # With full cover, fabric shows no holes.
    full = np.array([1.0], np.float32)
    px = fabric_pixels(part, warp, weft, 10, full, full)
    assert all(alpha(int(v)) == 255 for v in px.ravel())


def test_fabric_with_guessed_widths_matches_the_thread_drawdown() -> None:
    part = np.array([[True, False], [False, True]])
    warp = np.array([[200, 0, 0], [0, 150, 0]], np.float32)
    weft = np.array([[0, 0, 200], [90, 90, 90]], np.float32)
    usual = np.full(2, 0.84, np.float32)
    guessed = np.zeros(2, np.bool_)
    fabric = fabric_pixels(part, warp, weft, 12, usual, usual, guessed, guessed)
    assert np.array_equal(fabric, thread_pixels(part, warp, weft, 12))


def test_fabric_holes_show_what_is_behind(qapp: object) -> None:
    """The canvas paints its paper (and grain) first, then the draft without a background:
    fabric holes must be left unpainted so that paper shows through, not a flat color."""
    from PySide6.QtGui import QImage, QPainter

    from thrums.core.yarn import Fiber, Yarn
    from thrums.ui.render import RenderOptions, image_size, paint_draft
    from thrums.ui.theme import LIGHT

    d = load_fixture("plain_weave").draft
    y = Yarn("t/m", "Thin", Fiber.COTTON, wpi=40.0, source="measured")
    d.yarns = {y.id: y}
    d.palette = [PaletteEntry(e.color, y.id) for e in d.palette]
    d.sett_epcm = d.ppcm = 4.0  # cover 0.25: wide holes

    def transparent_pixels(mode: DrawdownMode) -> int:
        options = RenderOptions(
            drawdown=mode, cloth_only=True, cell=40, header=False, background=False
        )
        width, height = image_size(d, options)
        image = QImage(width, height, QImage.Format.Format_ARGB32_Premultiplied)
        image.fill(0)
        painter = QPainter(image)
        paint_draft(painter, d, LIGHT, options)
        painter.end()
        alpha = np.frombuffer(image.constBits(), np.uint32).reshape(height, width) >> 24
        return int((alpha == 0).sum())

    thread = transparent_pixels(DrawdownMode.THREAD)  # only the margin around the cloth
    fabric = transparent_pixels(DrawdownMode.FABRIC)
    assert fabric > thread + 4 * 40 * 40 * 0.3  # the holes, about half of every cell
