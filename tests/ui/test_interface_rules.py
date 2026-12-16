"""Interface and text rules for weavers who are new to software, have weaker eyesight or
less precise hand control (DECISIONS 2026-12-14). Part of scripts/check.sh.

When a rule fails, fix the interface or the text, not the rule. A rule that seems wrong
is a question for the user.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
from PySide6.QtCore import QPoint, QRect, Qt
from PySide6.QtGui import QAction, QFontInfo
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (
    QAbstractButton,
    QAbstractSpinBox,
    QComboBox,
    QDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMenu,
    QMessageBox,
    QPushButton,
    QToolButton,
    QWidget,
)
from pytestqt.qtbot import QtBot

from tests.helpers import load_fixture
from tests.ui.gui import open_window
from tests.user_text import JARGON_ALLOWED, grade_level, jargon_in, user_texts
from thrums.app.settings import DEFAULT_CELL, Settings
from thrums.ui.application import ThrumsApp
from thrums.ui.cards_pdf import CARD_FONT_SIZES
from thrums.ui.dialogs.blocks import BlocksDialog
from thrums.ui.dialogs.colors import ColorDialog, ReplaceColorDialog, SequenceDialog
from thrums.ui.dialogs.export_image import ExportImageDialog
from thrums.ui.dialogs.loom_browser import ChooseLoomDialog
from thrums.ui.dialogs.loom_editor import LoomEditor
from thrums.ui.dialogs.new_draft import NewDraftDialog
from thrums.ui.dialogs.resize import ResizeDialog
from thrums.ui.dialogs.saved import SavedDialog
from thrums.ui.dialogs.transform import Kind, TransformDialog
from thrums.ui.dialogs.yarn_browser import YarnBrowser
from thrums.ui.dialogs.yarn_editor import YarnEditor
from thrums.ui.main_window import MainWindow
from thrums.ui.overlay import OVERLAY_FONT_PX, canvas_keys
from thrums.ui.render import NUMERAL_SIZE

MIN_TEXT_PX = 14  # the interface's body text; nothing smaller
MIN_CARD_TEXT_PT = 10  # printed loom cards, read at the loom
MIN_TARGET_PX = 24  # WCAG 2.2 target size (minimum), 2.5.8
MAX_GRADE = 8.0  # Flesch-Kincaid grade of each error or warning message
MIN_BUTTON_GAP_PX = 16  # between any two buttons side by side


def _no(_url: object) -> bool:
    return False


# ---------------------------------------------------------------- text


def test_no_programmer_words_in_user_text() -> None:
    found = [
        f"{t.where}: {words} in {t.text!r}"
        for t in user_texts()
        for words in [jargon_in(t.text)]
        if words and not any((w, t.where.split(":")[0]) in JARGON_ALLOWED for w in words)
    ]
    assert found == []


def test_error_and_warning_messages_read_at_about_grade_8() -> None:
    hard = [
        f"{t.where}: grade {grade_level(t.text):.1f}: {t.text!r}"
        for t in user_texts()
        if t.warning and grade_level(t.text) > MAX_GRADE
    ]
    assert hard == []


def test_the_text_checks_find_what_they_should() -> None:
    texts = user_texts()
    assert len(texts) > 500
    assert any(t.text == "Save the changes to {} before closing?" for t in texts)
    assert jargon_in("value must not be None") == ["None"]
    assert jargon_in("none of the shafts") == []
    assert jargon_in("bad JSON object") == ["JSON"]
    assert jargon_in("Ink Drawdown") == ["ink"]
    assert jargon_in("ink_soft") == []
    assert grade_level("The file is damaged.") < 4
    assert grade_level("Unsupported serialization configuration incompatibility.") > 12


# ---------------------------------------------------------------- reachability


def _menu_actions(window: MainWindow) -> set[object]:
    found: set[object] = set()

    def walk(menu: QMenu) -> None:
        for action in menu.actions():
            sub = action.menu()
            if isinstance(sub, QMenu):
                walk(sub)
            elif not action.isSeparator():
                found.add(action)

    for top in window.menuBar().actions():
        sub = top.menu()
        if isinstance(sub, QMenu):
            walk(sub)
    return found


def test_every_action_is_in_a_menu(thrums_app: ThrumsApp, qtbot: QtBot) -> None:
    w = open_window(thrums_app, qtbot)
    in_menus = _menu_actions(w)
    missing = [name for name, a in w.actions_by_name.items() if a not in in_menus]
    assert missing == []
    stray = [a.text() for a in w.actions() if a not in in_menus and not a.isSeparator()]
    assert stray == []  # no action that only a shortcut reaches


def test_menu_access_keys_are_unique(thrums_app: ThrumsApp, qtbot: QtBot) -> None:
    """Alt+letter opens a menu and a letter picks an item. Two items sharing a letter
    only move between them, so the keyboard alone can't choose either."""
    w = open_window(thrums_app, qtbot)
    problems: list[str] = []

    def check(where: str, actions: list[QAction]) -> None:
        seen: dict[str, str] = {}
        for action in actions:
            if action.isSeparator():
                continue
            match = re.search(r"&(\w)", action.text())
            if match is None:
                problems.append(f"{where}: {action.text()!r} has no access key")
            else:
                letter = match.group(1).lower()
                if letter in seen:
                    problems.append(f"{where}: {seen[letter]!r} and {action.text()!r}")
                seen[letter] = action.text()
            sub = action.menu()
            if isinstance(sub, QMenu):
                check(f"{where} > {action.text()}", sub.actions())

    check("menu bar", w.menuBar().actions())
    assert problems == []


def test_the_keyboard_alone_reaches_a_menu_item(thrums_app: ThrumsApp, qtbot: QtBot) -> None:
    w = open_window(thrums_app, qtbot)
    asked: list[bool] = []
    w.ask_cards_path = lambda: asked.append(True)  # type: ignore[method-assign]
    w.activateWindow()
    qtbot.waitUntil(w.isActiveWindow)
    w.canvas.setFocus()
    QTest.keyClick(w.canvas, Qt.Key.Key_F, Qt.KeyboardModifier.AltModifier)  # the File menu
    popup = thrums_app.qapp.activePopupWidget()
    assert isinstance(popup, QMenu)
    QTest.keyClick(popup, Qt.Key.Key_C)  # Export Loom Cards...
    assert asked == [True]


# What each canvas key does, reachable without the keyboard.
CANVAS_KEY_EQUIVALENTS = {
    "Arrow keys": "pointing at a cell",
    "Tab, Shift+Tab": "pointing at a cell",
    "Space or Enter": "clicking a cell",
    "Delete": "tool_erase",
    "Ctrl+wheel": "zoom_in",
    "Middle drag": "scroll bars",
}


def test_every_canvas_key_has_a_menu_or_mouse_equivalent(
    thrums_app: ThrumsApp, qtbot: QtBot
) -> None:
    w = open_window(thrums_app, qtbot)
    assert sorted(k for k, _ in canvas_keys()) == sorted(CANVAS_KEY_EQUIVALENTS)
    in_menus = _menu_actions(w)
    for equivalent in CANVAS_KEY_EQUIVALENTS.values():
        if equivalent in w.actions_by_name:
            assert w.actions_by_name[equivalent] in in_menus


def test_nothing_hides_behind_a_right_click(thrums_app: ThrumsApp, qtbot: QtBot) -> None:
    w = open_window(thrums_app, qtbot)
    for widget in w.findChildren(QWidget):
        policy = widget.contextMenuPolicy()
        assert policy.name in ("DefaultContextMenu", "NoContextMenu", "PreventContextMenu"), widget
        if policy.name == "DefaultContextMenu":
            cls = type(widget)
            overrides = "contextMenuEvent" in cls.__dict__ and cls.__module__.startswith("thrums")
            assert not overrides, f"{cls.__name__} has its own right-click menu"


def test_every_tool_button_has_a_tooltip(thrums_app: ThrumsApp, qtbot: QtBot) -> None:
    w = _open_everything(thrums_app, qtbot)
    missing = [
        b.objectName() or b.text() or repr(b)
        for b in w.findChildren(QAbstractButton)
        if b.isVisible() and (isinstance(b, QToolButton) or not b.text()) and not b.toolTip()
    ]
    assert missing == []


# ---------------------------------------------------------------- sizes


def _open_everything(app: ThrumsApp, qtbot: QtBot) -> MainWindow:
    """A window with every sidebar section open."""
    w = open_window(app, qtbot, load_fixture("twill_2_2").draft)
    w.resize(1280, 900)
    for name in dir(w.sidebar):
        section = getattr(w.sidebar, name)
        if name.endswith("_section") and not section.header.isChecked():
            section.header.click()
    app.qapp.processEvents()
    return w


DIALOGS = [
    "New Draft",
    "Change Loom",
    "Edit Loom",
    "Resize",
    "Insert",
    "Repeat",
    "Export Image",
    "Substitute Blocks",
    "Color",
    "Replace Color",
    "Color Sequence",
    "Yarn Library",
    "New Yarn",
    "Fill to Edge",
    "Export Saved",
]


def _dialogs(w: MainWindow) -> Iterator[tuple[str, Callable[[], QDialog]]]:
    app, d = w.app, w.document.draft
    yield "New Draft", lambda: NewDraftDialog(app.library, None, w, looms_dir=app.looms_dir)
    yield "Change Loom", lambda: ChooseLoomDialog(app.library, d.loom.preset_id, w)
    yield "Edit Loom", lambda: LoomEditor(d.loom, w, looms_dir=app.looms_dir)
    yield "Resize", lambda: ResizeDialog(d, w)
    yield "Insert", lambda: TransformDialog(Kind.INSERT, d, None, w)
    yield "Repeat", lambda: TransformDialog(Kind.REPEAT, d, None, w)
    yield "Export Image", lambda: ExportImageDialog(d, w.canvas.options, parent=w)
    yield "Substitute Blocks", lambda: BlocksDialog(d, w)
    yield "Color", lambda: ColorDialog(d.palette[0].color, app.theme, w, title="Edit Color")
    yield "Replace Color", lambda: ReplaceColorDialog(d, 0, app.theme, w)
    yield "Color Sequence", lambda: SequenceDialog(d, app.theme, w)
    yield "Yarn Library", lambda: YarnBrowser(app.yarns, w)
    yield "New Yarn", lambda: YarnEditor(None, app.theme, w)
    yield "Fill to Edge", lambda: TransformDialog(Kind.FILL, d, None, w)
    yield (
        "Export Saved",
        lambda: SavedDialog(
            "Loom Cards Saved", "Loom cards saved to /tmp/cards.pdf", Path("/tmp/cards.pdf"), _no, w
        ),
    )


def _controls(root: QWidget) -> Iterator[QWidget]:
    for widget in root.findChildren(QWidget):
        if not widget.isVisible() or widget.objectName().startswith("qt_"):
            continue
        if isinstance(widget, (QAbstractButton, QComboBox, QAbstractSpinBox, QLineEdit)):
            yield widget


def _text_widgets(root: QWidget) -> Iterator[QWidget]:
    for widget in root.findChildren(QWidget):
        if widget.isVisible() and isinstance(
            widget, (QLabel, QAbstractButton, QComboBox, QAbstractSpinBox, QLineEdit)
        ):
            yield widget


def _small_text(root: QWidget) -> list[str]:
    return [
        f"{type(x).__name__} {x.objectName()!r}: {QFontInfo(x.font()).pixelSize()} px"
        for x in _text_widgets(root)
        if QFontInfo(x.font()).pixelSize() < MIN_TEXT_PX
    ]


def _small_targets(root: QWidget) -> list[str]:
    return [
        f"{type(x).__name__} {x.objectName() or getattr(x, 'text', lambda: '')()!r}: "
        f"{x.width()} x {x.height()} px"
        for x in _controls(root)
        if x.width() < MIN_TARGET_PX or x.height() < MIN_TARGET_PX
    ]


def _tight_buttons(root: QWidget, kinds: tuple[type, ...] = (QPushButton,)) -> list[str]:
    """Any two buttons side by side that are closer than the minimum.

    Side by side means their rows overlap and no other button sits between them.
    """
    buttons = [
        b
        for b in root.findChildren(QAbstractButton)
        if isinstance(b, kinds) and b.isVisible() and not b.objectName().startswith("qt_")
    ]
    rects = {b: QRect(b.mapTo(root, QPoint(0, 0)), b.size()) for b in buttons}
    out = []
    for a in buttons:
        ra = rects[a]
        right = [
            b
            for b in buttons
            if b is not a
            and rects[b].left() >= ra.left() + ra.width() // 2
            and rects[b].top() < ra.bottom()
            and rects[b].bottom() > ra.top()
        ]
        if not right:
            continue
        b = min(right, key=lambda x: rects[x].left())
        gap = rects[b].left() - (ra.left() + ra.width())
        if gap < MIN_BUTTON_GAP_PX:
            out.append(f"{_label(a)} and {_label(b)}: {gap} px apart")
    return out


def _label(button: QAbstractButton) -> str:
    return repr(button.text() or button.toolTip() or button.objectName())


def test_message_box_buttons_are_far_enough_apart(thrums_app: ThrumsApp, qtbot: QtBot) -> None:
    """Questions such as Unsaved Changes (Save, Discard, Cancel) use the same spacing."""
    box = QMessageBox(
        QMessageBox.Icon.Question,
        "Unsaved Changes",
        "Save the changes?",
        QMessageBox.StandardButton.Save
        | QMessageBox.StandardButton.Discard
        | QMessageBox.StandardButton.Cancel,
    )
    qtbot.addWidget(box)
    box.show()
    qtbot.waitExposed(box)
    assert len(box.buttons()) == 3
    assert _tight_buttons(box) == []


def test_text_is_large_enough(thrums_app: ThrumsApp, qtbot: QtBot) -> None:
    w = _open_everything(thrums_app, qtbot)
    assert _small_text(w) == []


def test_click_targets_are_large_enough(thrums_app: ThrumsApp, qtbot: QtBot) -> None:
    w = _open_everything(thrums_app, qtbot)
    assert _small_targets(w) == []


@pytest.mark.parametrize("which", DIALOGS)
def test_dialog_text_and_targets_are_large_enough(
    which: str, thrums_app: ThrumsApp, qtbot: QtBot
) -> None:
    w = open_window(thrums_app, qtbot)
    factories = dict(_dialogs(w))
    assert sorted(factories) == sorted(DIALOGS)
    make = factories[which]
    dialog = make()
    dialog.show()
    qtbot.waitExposed(dialog)
    try:
        assert len(list(_controls(dialog))) >= 2  # the check sees the dialog's controls
        assert _small_text(dialog) == []
        assert _small_targets(dialog) == []
        assert _tight_buttons(dialog) == []
        for button in dialog.findChildren(QPushButton):
            if button.isVisible():
                assert button.text() or button.toolTip(), "a button with no words"
    finally:
        dialog.reject()


@pytest.mark.parametrize("size", ["normal", "larger"])
def test_buttons_side_by_side_are_far_enough_apart(
    size: str, thrums_app: ThrumsApp, qtbot: QtBot
) -> None:
    """Change... and Edit... in the Loom section, and every other pair (DECISIONS 2026-12-15)."""
    thrums_app.set_text_size(size)
    w = _open_everything(thrums_app, qtbot)
    try:
        assert _tight_buttons(w) == []
    finally:
        thrums_app.set_text_size("normal")


def test_the_button_gap_check_finds_what_it_should(qtbot: QtBot) -> None:
    holder = QWidget()
    qtbot.addWidget(holder)
    row = QHBoxLayout(holder)
    row.setSpacing(4)
    row.addWidget(QPushButton("Change..."))
    row.addWidget(QPushButton("Edit..."))
    holder.show()
    qtbot.waitExposed(holder)
    assert _tight_buttons(holder) == ["'Change...' and 'Edit...': 4 px apart"]
    row.setSpacing(MIN_BUTTON_GAP_PX)
    holder.adjustSize()
    QTest.qWait(10)
    assert _tight_buttons(holder) == []


def test_draft_cells_and_numbers_are_large_enough_at_the_start() -> None:
    assert Settings().cell == DEFAULT_CELL
    assert DEFAULT_CELL >= MIN_TARGET_PX  # each cell is a click target
    assert DEFAULT_CELL * NUMERAL_SIZE >= MIN_TEXT_PX  # shaft, end and pick numbers


def test_painted_text_is_large_enough() -> None:
    assert min(OVERLAY_FONT_PX.values()) >= MIN_TEXT_PX  # the keyboard shortcuts sheet


def test_loom_card_text_is_large_enough_to_read_at_the_loom() -> None:
    small = {name: size for name, size in CARD_FONT_SIZES.items() if size < MIN_CARD_TEXT_PT}
    assert small == {}


# ---------------------------------------------------------------- results


RESULT_WORDS = re.compile(r"\b(saved|exported|sent|printed|could not)\b", re.IGNORECASE)
OTHER_CHANNELS = {
    "show_error",
    "show_saved",
    "show_notes",
    "show_warning",
    "show_blocked",
    "report_problems",
    "_report_saved",
    "_refresh_all",  # the sidebar's File row and the window title
}


def _status_only_results(source: str) -> list[str]:
    """Functions that put a result (a save, an export, a print, a failure) in the status
    bar without also reporting it somewhere the weaver will see it."""
    import ast

    out = []
    for fn in ast.walk(ast.parse(source)):
        if not isinstance(fn, ast.FunctionDef):
            continue
        calls = [n for n in ast.walk(fn) if isinstance(n, ast.Call)]
        names = {
            c.func.attr if isinstance(c.func, ast.Attribute) else getattr(c.func, "id", "")
            for c in calls
        }
        for call in calls:
            if not (isinstance(call.func, ast.Attribute) and call.func.attr == "showMessage"):
                continue
            arg = ast.unparse(call.args[0]) if call.args else ""
            if ("problems" in arg or RESULT_WORDS.search(arg)) and not names & OTHER_CHANNELS:
                out.append(f"{fn.name}: {arg}")
    return out


def test_results_are_never_only_in_the_status_bar() -> None:
    """Saves, exports, prints and failures also show in a dialog, a note or the sidebar.
    (A refused click on the grid flashes the cell where the weaver is looking.)"""
    from pathlib import Path

    import thrums.ui.application as application
    import thrums.ui.main_window as main_window

    found = []
    for module in (main_window, application):
        found += _status_only_results(Path(module.__file__ or "").read_text())
    assert found == []


def test_the_status_bar_rule_finds_what_it_should() -> None:
    bad = (
        "def f(self):\n    self.statusBar().showMessage(self.tr('Saved {0}'))\n"
        "def g(self):\n    self.statusBar().showMessage(problems[0].message)\n"
        "def h(self):\n    self.statusBar().showMessage('Saved')\n    self.show_error('a', 'b')\n"
        "def k(self):\n    self.statusBar().showMessage('Painting with red')\n"
    )
    assert [line.split(":")[0] for line in _status_only_results(bad)] == ["f", "g"]


# ---------------------------------------------------------------- contrast


MIN_CONTRAST = 4.5  # WCAG 2.2 AA for text, 1.4.3


def test_text_colors_meet_aa_in_both_themes() -> None:
    """Every text color on every background it is drawn on, including grey secondary
    text and the tints behind a hovered or selected item."""
    from thrums.ui.style import surfaces
    from thrums.ui.theme import THEMES, contrast_ratio

    low = []
    for t in THEMES.values():
        c = t.colors
        backgrounds = {"paper": c.paper, "paper_shade": c.paper_shade}
        pairs = [
            (fg, bg_name, bg)
            for fg in ("ink", "ink_soft", "error", "accent")
            for bg_name, bg in backgrounds.items()
        ]
        pairs += [("ink", name, value) for name, value in surfaces(t).items()]
        for fg, bg_name, bg in pairs:
            ratio = contrast_ratio(getattr(c, fg), bg)
            if ratio < MIN_CONTRAST:
                low.append(f"{t.name}: {fg} on {bg_name} is {ratio:.2f}:1")
    assert low == []


def _low_contrast(root: QWidget) -> list[str]:
    """Text widgets whose color, against the background actually painted behind them,
    is below AA. Disabled controls are exempt (WCAG 1.4.3)."""
    from collections import Counter

    from thrums.ui.theme import contrast_ratio

    image = root.grab().toImage()
    out = []
    for x in _text_widgets(root):
        if not x.isEnabled():
            continue
        text = x.currentText() if isinstance(x, QComboBox) else getattr(x, "text", str)()
        if not isinstance(text, str) or not text.strip():
            continue
        fg = x.palette().color(x.foregroundRole()).name().upper()
        top_left = x.mapTo(root, x.rect().topLeft())
        seen: Counter[str] = Counter()
        dpr = image.devicePixelRatio()  # the grab is in device pixels (200% scale)
        for yy in range(top_left.y(), top_left.y() + x.height(), 2):
            for xx in range(top_left.x(), top_left.x() + x.width(), 2):
                px, py = round(xx * dpr), round(yy * dpr)
                if 0 <= px < image.width() and 0 <= py < image.height():
                    seen[image.pixelColor(px, py).name().upper()] += 1
        if not seen:
            continue
        bg = seen.most_common(1)[0][0]
        ratio = contrast_ratio(fg, bg)
        if ratio < MIN_CONTRAST:
            out.append(f"{type(x).__name__} {text[:30]!r}: {fg} on {bg}, {ratio:.2f}:1")
    return out


@pytest.mark.parametrize("theme", ["light", "dark"])
def test_window_text_contrast_as_drawn(theme: str, thrums_app: ThrumsApp, qtbot: QtBot) -> None:
    thrums_app.set_theme(theme)
    w = _open_everything(thrums_app, qtbot)
    w.statusBar().showMessage("Painting with Red (color 2 of 3)")
    assert len(list(_text_widgets(w))) > 20  # the check sees the window
    assert _low_contrast(w) == []


@pytest.mark.parametrize("theme", ["light", "dark"])
def test_dialog_text_contrast_as_drawn(theme: str, thrums_app: ThrumsApp, qtbot: QtBot) -> None:
    thrums_app.set_theme(theme)
    w = open_window(thrums_app, qtbot)
    low = []
    for name, make in _dialogs(w):
        dialog = make()
        if isinstance(dialog, SavedDialog):  # with its error line showing
            dialog.open_file()
        dialog.show()
        qtbot.waitExposed(dialog)
        low += [f"{name}: {line}" for line in _low_contrast(dialog)]
        dialog.reject()
    assert low == []


def test_the_contrast_check_finds_what_it_should(qtbot: QtBot) -> None:
    holder = QWidget()
    holder.setStyleSheet("background: #FFFFFF;")
    faint = QLabel("Faint words", holder)
    faint.setStyleSheet("color: #BBBBBB; background: #FFFFFF;")
    clear = QLabel("Clear words", holder)
    clear.setStyleSheet("color: #222222; background: #FFFFFF;")
    clear.move(0, 40)
    qtbot.addWidget(holder)
    holder.show()
    qtbot.waitExposed(holder)
    assert [line.split(":")[0] for line in _low_contrast(holder)] == ["QLabel 'Faint words'"]


# ---------------------------------------------------------------- text size and small windows

SMALL_WINDOWS = [(1100, 760), (1024, 700)]


@pytest.mark.parametrize("size", ["normal", "large", "larger"])
def test_text_size_scales_the_interface_text(
    size: str, thrums_app: ThrumsApp, qtbot: QtBot
) -> None:
    from thrums.app.settings import TEXT_SIZES

    w = open_window(thrums_app, qtbot)
    w.actions_by_name[f"text_{size}"].trigger()
    scale = TEXT_SIZES[size]
    assert thrums_app.settings.text_size == size
    assert w.actions_by_name[f"text_{size}"].isChecked()
    expected = round(MIN_TEXT_PX * scale)
    for widget in (
        w.menuBar(),
        w.sidebar.size_value,
        w.zoom_label,
        w.sidebar.change_loom_button,
    ):
        assert QFontInfo(widget.font()).pixelSize() == expected, widget
    dialog = ResizeDialog(w.document.draft, w)
    qtbot.addWidget(dialog)
    assert QFontInfo(dialog.continue_button.font()).pixelSize() == expected
    assert w.overlay.scale == scale
    w.actions_by_name["text_normal"].trigger()


@pytest.mark.parametrize("size", ["normal", "large", "larger"])
@pytest.mark.parametrize("window", SMALL_WINDOWS, ids=lambda s: f"{s[0]}x{s[1]}")
def test_no_sidebar_heading_is_cut_off(
    window: tuple[int, int], size: str, thrums_app: ThrumsApp, qtbot: QtBot
) -> None:
    """Each section heading can be seen whole, scrolling the sidebar if needed, and is
    never squeezed or shortened. At Normal size in the smaller window, every heading
    shows without scrolling."""
    thrums_app.set_text_size(size)
    w = open_window(thrums_app, qtbot)
    w.resize(*window)
    thrums_app.qapp.processEvents()
    sidebar = w.sidebar
    viewport = sidebar.viewport()
    sections = [s for n in dir(sidebar) if n.endswith("_section") for s in [getattr(sidebar, n)]]
    assert len(sections) == 8
    problems = []
    for section in sections:
        header = section.header
        if header.height() < header.sizeHint().height():
            problems.append(f"{section.title}: squeezed")
        if not header.text().startswith(section.title):
            problems.append(f"{section.title}: shown as {header.text()!r}")
    if size == "normal":
        for section in sections:
            top = section.header.mapTo(viewport, section.header.rect().topLeft()).y()
            if top < 0 or top + section.header.height() > viewport.height():
                problems.append(f"{section.title}: off the bottom without scrolling")
    for section in sections:
        sidebar.ensureWidgetVisible(section.header, 0, 0)
        thrums_app.qapp.processEvents()
        top = section.header.mapTo(viewport, section.header.rect().topLeft()).y()
        if top < 0 or top + section.header.height() > viewport.height():
            problems.append(f"{section.title}: cannot be scrolled into view")
    thrums_app.set_text_size("normal")
    assert problems == []


@pytest.mark.parametrize("size", ["normal", "large", "larger"])
@pytest.mark.parametrize("window", SMALL_WINDOWS, ids=lambda s: f"{s[0]}x{s[1]}")
def test_every_shortcut_can_be_reached_on_the_sheet(
    window: tuple[int, int], size: str, thrums_app: ThrumsApp, qtbot: QtBot
) -> None:
    """The shortcuts sheet fits the window, or scrolls to its last line with the keys."""
    thrums_app.set_text_size(size)
    w = open_window(thrums_app, qtbot)
    w.resize(*window)
    w.show_shortcuts()
    sheet = w.overlay
    card = sheet.card_rect()
    assert card.top() >= 0
    assert card.bottom() <= sheet.height()
    if sheet.max_offset() > 0:
        QTest.keyClick(sheet, Qt.Key.Key_End)
        assert sheet.isVisible()
        assert sheet.offset == sheet.max_offset()
    QTest.keyClick(sheet, Qt.Key.Key_Escape)
    assert not sheet.isVisible()
    thrums_app.set_text_size("normal")
