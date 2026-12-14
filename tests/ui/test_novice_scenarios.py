"""Novice-behavior scenarios for the core tasks (DECISIONS 2026-12-14): open a draft, edit
the threading, change a color, save, make a loom card. Each is run the way people new to
software, with weaker eyesight or a less steady hand, really work: double-clicks for
clicks, clicks just off target, repeated clicks, Cancel at every question, undo and redo
past the end, closing or quitting with unsaved work, steps in an unexpected order, 200%
interface scale, and the keyboard alone.

Passing means: no data loss, no crash, every surprise undoable, and the user can always
get back to a normal state (``User.assert_normal``). The click budgets in
tests/ui/click_budgets.py keep the core tasks from quietly getting longer.
"""

from __future__ import annotations

import copy
import os
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path

import numpy as np
import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QDialog
from pytestqt.qtbot import QtBot

from tests.helpers import load_fixture
from tests.ui.click_budgets import KEYBOARD, MOUSE
from tests.ui.novice import Accept, Button, User
from thrums.app import recovery
from thrums.app.document import Document
from thrums.core.model import Draft
from thrums.io import native
from thrums.ui.application import ThrumsApp
from thrums.ui.canvas import Cell
from thrums.ui.dialogs.loom_browser import ChooseLoomDialog
from thrums.ui.layout import Area

CTRL = Qt.KeyboardModifier.ControlModifier
SCALE = float(os.environ.get("THRUMS_EXPECT_SCALE", "1"))


@pytest.fixture
def user(thrums_app: ThrumsApp, qtbot: QtBot, monkeypatch: pytest.MonkeyPatch) -> Iterator[User]:
    quits: list[bool] = []
    monkeypatch.setattr(thrums_app.qapp, "quit", lambda: quits.append(True))
    monkeypatch.setattr(thrums_app.qapp, "exit", lambda code=0: quits.append(True))
    u = User(thrums_app, qtbot)
    u.quits = quits  # type: ignore[attr-defined]
    yield u
    u.stop()


@pytest.fixture
def saved(tmp_path: Path) -> Path:
    """A 2/2 twill with two colors, saved where the weaver keeps drafts."""
    path = tmp_path / "Twill.thrums"
    native.save(load_fixture("twill_2_2").draft, path)
    return path


def _open(user: User, path: Path) -> None:
    """Open ``path`` the usual way: File > Open..."""
    if not user.app.windows:
        user.open_window(Document(load_fixture("plain_weave").draft))
    user.answers.append(path)
    user.click_menu("File", "Open...")
    assert user.w.document.path == path


def _free_shaft(draft: Draft, end: int) -> int:
    """A shaft that ``end`` is not threaded on."""
    return int(np.flatnonzero(draft.threading[end] == 0)[0])


def _threading_cell(user: User, end: int = 0) -> Cell:
    return (Area.THREADING, end, _free_shaft(user.w.document.draft, end))


def _assert_scale(user: User) -> None:
    assert user.w.devicePixelRatioF() == SCALE


# ---------------------------------------------------------------- the core tasks


def test_core_tasks_with_the_mouse_within_budget(user: User, saved: Path, qtbot: QtBot) -> None:
    used: dict[str, int] = {}

    def task(name: str) -> Iterator[None]:
        before = user.steps
        yield
        used[name] = user.steps - before
        user.assert_normal()

    for _ in task("open a draft"):
        user.open_window(Document(load_fixture("plain_weave").draft))
        user.answers.append(saved)
        user.click_menu("File", "Open...")
    w = user.w
    _assert_scale(user)
    assert w.document.path == saved
    original = copy.deepcopy(w.document.draft)

    for _ in task("edit the threading"):
        cell = _threading_cell(user)
        user.click_cell(cell)
    assert w.document.draft.threading[0, cell[2]]

    for _ in task("change a thread color"):
        user.click(w.sidebar.palette_section.header)
        user.click(w.sidebar.palette_panel.chips[1])
        user.click_cell((Area.WARP_COLORS, 0, 0))
    assert w.document.draft.warp_colors[0] == 1

    for _ in task("save"):
        user.click_menu("File", "Save")
    assert native.load(saved) == w.document.draft
    assert not w.document.dirty

    cards = saved.with_name("Twill loom cards.pdf")
    for _ in task("make a loom card"):
        user.answers.append(Accept(cards))
        user.click_menu("File", "Export Loom Cards...")
    assert cards.read_bytes().startswith(b"%PDF")

    over = {k: (v, MOUSE[k]) for k, v in used.items() if v > MOUSE[k]}
    assert over == {}, "a core task got longer: (steps, budget)"
    assert user.counter.mouse == user.steps - user.typed  # every other step was a real click
    assert native.load(saved) != original  # the edits were kept


def test_core_tasks_with_the_keyboard_alone(user: User, saved: Path, qtbot: QtBot) -> None:
    used: dict[str, int] = {}

    def task(name: str) -> Iterator[None]:
        before = user.steps
        yield
        used[name] = user.steps - before
        user.assert_normal()

    user.open_window(Document(load_fixture("plain_weave").draft))
    for _ in task("open a draft"):
        user.answers.append(saved)
        user.key(Qt.Key.Key_O, CTRL)
    w = user.w
    assert w.document.path == saved
    qtbot.waitUntil(w.isActiveWindow)
    w.canvas.setFocus()

    for _ in task("edit the threading"):
        user.key(Qt.Key.Key_Right)  # places the cell cursor on end 1, shaft 1
        user.key(Qt.Key.Key_Up)
        user.key(Qt.Key.Key_Space)
    assert w.document.can_undo
    edited = copy.deepcopy(w.document.draft)

    for _ in task("change a thread color"):
        user.key(Qt.Key.Key_BracketRight)  # Tools > Next Color
        for _tab in range(3):
            user.key(Qt.Key.Key_Tab)
        assert w.canvas.cursor_cell is not None
        assert w.canvas.cursor_cell[0] is Area.WARP_COLORS
        user.key(Qt.Key.Key_Space)
    assert w.document.draft != edited
    assert 1 in w.document.draft.warp_colors

    for _ in task("save"):
        user.key(Qt.Key.Key_S, CTRL)
    assert native.load(saved) == w.document.draft

    cards = saved.with_name("Twill loom cards.pdf")
    for _ in task("make a loom card"):
        user.answers.append(Accept(cards))
        user.key(Qt.Key.Key_F, Qt.KeyboardModifier.AltModifier)
        user.key(Qt.Key.Key_C)
    assert cards.exists()

    over = {k: (v, KEYBOARD[k]) for k, v in used.items() if v > KEYBOARD[k]}
    assert over == {}, "a core task got longer: (steps, budget)"
    assert user.counter.mouse == 0


# ---------------------------------------------------------------- imprecise hands


def test_a_double_click_counts_as_one_click(user: User, saved: Path) -> None:
    """The second click of a double-click is ignored, so it can't undo the first, or
    land on the cell next door when the hand moves."""
    _open(user, saved)
    doc = user.w.document
    before = copy.deepcopy(doc.draft)
    cell = _threading_cell(user)
    user.click_cell(cell, double=True)
    assert doc.draft.threading[0, cell[2]], "the second click undid the first"
    user.key(Qt.Key.Key_Z, CTRL)
    assert doc.draft == before
    user.assert_normal()


def test_a_double_click_on_a_color_band_paints_once(user: User, saved: Path) -> None:
    _open(user, saved)
    w = user.w
    w.set_current_color(1)
    user.click_cell((Area.WEFT_COLORS, 2, 0), double=True)
    assert w.document.draft.weft_colors[2] == 1
    user.key(Qt.Key.Key_Z, CTRL)
    assert w.document.draft.weft_colors[2] == 0 or not w.document.dirty


@pytest.mark.parametrize(
    "where", ["top left", "bottom right", "left edge", "right edge", "on the left line"]
)
def test_clicks_just_off_target(user: User, saved: Path, where: str) -> None:
    """Near a cell's edge the click lands in one cell, never two, and undo restores."""
    _open(user, saved)
    doc = user.w.document
    before = copy.deepcopy(doc.draft)
    user.click_cell(_threading_cell(user, end=1), where=where)
    changed = np.argwhere(doc.draft.threading != before.threading)
    ends = {int(e) for e, _ in changed}
    assert len(ends) <= 1, "one click changed more than one end"
    if ends:
        user.key(Qt.Key.Key_Z, CTRL)
    assert doc.draft == before
    user.assert_normal()


def test_a_shaky_drag_that_never_lets_go(user: User, saved: Path) -> None:
    """The button stays down while the hand wanders; then the weaver undoes."""
    _open(user, saved)
    doc = user.w.document
    before = copy.deepcopy(doc.draft)
    cells: list[Cell] = [(Area.TIEUP, s, t) for s, t in [(0, 0), (1, 1), (2, 1), (3, 2)]]
    user.press_and_move(cells)
    user.release(cells[-1])
    assert doc.draft != before
    user.key(Qt.Key.Key_Z, CTRL)  # the whole stroke is one undo
    assert doc.draft == before
    user.assert_normal()


def test_repeated_clicks_and_repeated_commands(user: User, saved: Path) -> None:
    _open(user, saved)
    doc = user.w.document
    before = copy.deepcopy(doc.draft)
    cell = _threading_cell(user)
    for _ in range(5):
        user.click_cell(cell)  # Thread, then ignored: the end is already there
    assert doc.draft.threading[0, cell[2]]
    for _ in range(3):
        user.click_menu("File", "Save")
    assert native.load(saved) == doc.draft
    cards = saved.with_name("cards.pdf")
    for _ in range(2):
        user.answers.append(Accept(cards))
        user.click_menu("File", "Export Loom Cards...")
    assert cards.exists()
    while doc.can_undo:
        user.key(Qt.Key.Key_Z, CTRL)
    assert doc.draft == before
    user.assert_normal()


# ---------------------------------------------------------------- questions and undo


def test_cancel_or_close_at_every_question(user: User, saved: Path) -> None:
    """Every menu item, answered with Escape or Cancel wherever it asks something,
    leaves the draft as it was. Items that change the draft without asking can be
    undone in one step."""
    _open(user, saved)
    w = user.w
    original = copy.deepcopy(w.document.draft)
    skip = {"close", "quit"}  # tested below, with unsaved changes
    for name, action in w.actions_by_name.items():
        if name in skip or not action.isEnabled():
            continue
        user.asked.clear()
        action.trigger()
        QApplication.processEvents()
        if user.asked:
            assert w.document.draft == original, f"{name}: Cancel changed the draft"
        elif w.document.draft != original:
            w.document.undo()
            assert w.document.draft == original, f"{name}: one undo did not restore"
        while len(user.app.windows) > 1:
            user.app.windows[-1].close_without_prompt()
        if w.overlay.isVisible():
            user.key(Qt.Key.Key_Escape, widget=w.overlay)
        user.assert_normal()
    assert native.load(saved) == original  # nothing was saved by accident


def test_undo_and_redo_past_the_ends(user: User, saved: Path) -> None:
    _open(user, saved)
    doc = user.w.document
    before = copy.deepcopy(doc.draft)
    for end in range(4):
        user.click_cell(_threading_cell(user, end))
    after = copy.deepcopy(doc.draft)
    for _ in range(10):
        user.key(Qt.Key.Key_Z, CTRL)
    assert doc.draft == before
    assert not doc.dirty
    for _ in range(10):
        user.key(Qt.Key.Key_Z, CTRL | Qt.KeyboardModifier.ShiftModifier)
    assert doc.draft == after
    user.click_menu("Edit", "Undo Thread")  # the menu says what it will undo
    for _ in range(3):
        user.key(Qt.Key.Key_Z, CTRL)
    assert doc.draft == before
    user.assert_normal()


# ---------------------------------------------------------------- unsaved work


def test_closing_with_unsaved_changes(user: User, saved: Path) -> None:
    _open(user, saved)
    w = user.w
    user.click_cell(_threading_cell(user))
    edited = copy.deepcopy(w.document.draft)

    user.key(Qt.Key.Key_W, CTRL)  # no answer: Cancel
    assert user.asked[-1] == "Unsaved Changes"
    assert w.isVisible()
    assert w.document.draft == edited

    user.answers.extend([Button.Save])  # Save, to the file it came from
    user.key(Qt.Key.Key_W, CTRL)
    assert not user.app.windows
    assert native.load(saved) == edited


def test_closing_a_new_draft_then_cancelling_the_file_name(user: User, tmp_path: Path) -> None:
    """Save, then Cancel at the file name: the window stays, with the work in it."""
    user.open_window(Document(load_fixture("twill_2_2").draft))
    w = user.w
    user.click_cell(_threading_cell(user))
    user.answers.extend([Button.Save, None])
    user.key(Qt.Key.Key_W, CTRL)
    assert user.asked[-2:] == ["Unsaved Changes", "Save"]
    assert w.isVisible()
    assert w.document.dirty
    user.answers.extend([Button.Save, tmp_path / "First draft.thrums"])
    user.key(Qt.Key.Key_W, CTRL)
    assert native.load(tmp_path / "First draft.thrums").threading.any()


def _another_session(monkeypatch: pytest.MonkeyPatch) -> None:
    """Make recovery copies look as if a session that has ended left them."""
    monkeypatch.setattr(recovery, "_alive", lambda pid: False)


def test_quitting_mid_task(user: User, saved: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Quit in the middle of a drag, Cancel, finish; quit again and the edits are kept
    in the recovery copy until the weaver decides."""
    _another_session(monkeypatch)
    _open(user, saved)
    w = user.w
    cells: list[Cell] = [(Area.TIEUP, s, 3) for s in range(4)]
    user.press_and_move(cells)
    user.key(Qt.Key.Key_Q, CTRL)  # Cancel
    assert user.quits == []  # type: ignore[attr-defined]
    user.release(cells[-1])
    user.assert_normal()
    edited = copy.deepcopy(w.document.draft)
    assert w.autosave() is not None
    entries = recovery.pending()
    assert [recovery.load(e) for e in entries] == [edited]

    user.answers.append(Button.Discard)  # the weaver chose to lose it
    user.key(Qt.Key.Key_Q, CTRL)
    assert user.quits == [True]  # type: ignore[attr-defined]
    assert recovery.pending() == []
    assert native.load(saved) != edited


def test_a_crash_mid_task_keeps_a_copy(
    user: User, saved: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _another_session(monkeypatch)
    _open(user, saved)
    w = user.w
    user.click_cell(_threading_cell(user))
    user.app.write_all_recovery()  # what Thrums does when it fails
    user.app.quit_after_crash()
    (entry,) = recovery.pending()
    assert recovery.load(entry) == w.document.draft


# ---------------------------------------------------------------- unexpected order


def test_save_before_naming_and_cards_before_saving(user: User, tmp_path: Path) -> None:
    user.open_window(Document(load_fixture("twill_2_2").draft))
    w = user.w
    user.click_menu("File", "Save")  # no name yet: Thrums asks; the weaver cancels
    assert user.asked[-1] == "Save"
    assert w.document.path is None
    cards = tmp_path / "cards.pdf"
    user.answers.append(cards)
    user.click_menu("File", "Export Loom Cards...")  # before the draft has a name
    assert cards.exists()
    user.answers.append(tmp_path / "Named later.thrums")
    user.click_menu("File", "Save")
    assert w.document.path == tmp_path / "Named later.thrums"
    user.assert_normal()


def test_change_the_loom_halfway(user: User, saved: Path) -> None:
    _open(user, saved)
    w = user.w
    doc = w.document
    user.click_cell(_threading_cell(user))
    halfway = copy.deepcopy(doc.draft)

    def choose_table_loom(u: User, dialog: QDialog) -> None:
        assert isinstance(dialog, ChooseLoomDialog)
        assert dialog.browser.select("generic/table-8s")
        u.key(Qt.Key.Key_Return, widget=dialog)

    user.answers.append(choose_table_loom)
    user.click_menu("Draft", "Change Loom...")
    assert doc.draft.loom.preset_id == "generic/table-8s"
    user.click_cell((Area.LIFTPLAN, 0, 5))  # carry on in the new loom's grid
    user.key(Qt.Key.Key_Z, CTRL)
    user.key(Qt.Key.Key_Z, CTRL)
    assert doc.draft == halfway
    user.assert_normal()


def test_open_a_damaged_file_then_carry_on(user: User, saved: Path, tmp_path: Path) -> None:
    _open(user, saved)
    broken = tmp_path / "Broken.thrums"
    broken.write_text("{ not finished", encoding="utf-8")
    user.answers.append(broken)
    user.click_menu("File", "Open...")
    assert user.warnings
    assert user.warnings[-1][0] == "Could Not Open"
    assert user.w.document.path == saved
    user.assert_normal()


# ---------------------------------------------------------------- 200% scale


@pytest.mark.skipif(SCALE != 1, reason="this is the test that starts the 200% run")
def test_the_scenarios_at_200_percent_scale(tmp_path: Path) -> None:
    """Run the core tasks and the imprecise-hand scenarios again at 200% interface
    scale, in a fresh process (Qt reads the scale once, at startup)."""
    env = dict(os.environ, QT_SCALE_FACTOR="2", THRUMS_EXPECT_SCALE="2")
    env["QT_QPA_PLATFORM"] = "offscreen"
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "pytest",
            __file__,
            "-q",
            "-p",
            "no:cov",
            "-p",
            "no:cacheprovider",
            "-k",
            "core_tasks or double_click or off_target or shaky or interface_rules",
            "tests/ui/test_interface_rules.py",
        ],
        env=env,
        cwd=Path(__file__).parents[2],
        capture_output=True,
        text=True,
        timeout=300,
    )
    assert result.returncode == 0, result.stdout[-4000:] + result.stderr[-2000:]
    assert " passed" in result.stdout
