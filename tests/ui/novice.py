"""A scripted weaver for the novice scenarios (tests/ui/test_novice_scenarios.py).

``User`` drives Thrums with real mouse and key events on real menus, cells and
buttons, and counts every click, key press and typed answer, for the click budgets.
Where Thrums would show a native file chooser or a question box, the user's answer
comes from a queue, ``answers``. An empty queue means the user dismisses whatever
appears: Cancel, Escape, or closing it. So every question Thrums asks is noted in
``asked``, and a scenario that forgot one still ends safely.
"""

from __future__ import annotations

from collections import deque
from collections.abc import Callable
from pathlib import Path
from typing import Any

from PySide6.QtCore import QEvent, QObject, QPoint, QPointF, Qt, QUrl
from PySide6.QtGui import QAction, QMouseEvent
from PySide6.QtPrintSupport import QPrinter
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QDialog, QMenu, QMessageBox, QWidget
from pytestqt.qtbot import QtBot

from thrums.app.document import Document
from thrums.ui.application import ThrumsApp
from thrums.ui.canvas import Cell
from thrums.ui.main_window import MainWindow

Button = QMessageBox.StandardButton
Answer = Any  # a path, None, a Button, a bool, or a callable taking the dialog


class _InputCounter(QObject):
    """Counts real mouse presses and key presses anywhere in the application."""

    def __init__(self) -> None:
        super().__init__()
        self.mouse = 0
        self.keys = 0

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:  # noqa: N802 (Qt API)
        kind = event.type()
        if kind == QEvent.Type.MouseButtonPress and isinstance(watched, QWidget):
            self.mouse += 1
        elif (
            kind == QEvent.Type.KeyPress
            and isinstance(watched, QWidget)
            and not event.isAutoRepeat()  # type: ignore[attr-defined]
        ):
            self.keys += 1
        return False


class User:
    def __init__(self, app: ThrumsApp, qtbot: QtBot) -> None:
        self.app = app
        self.qtbot = qtbot
        self.steps = 0  # clicks, key presses and answers to questions
        self.typed = 0  # steps taken in native file choosers, which the tests replace
        self.answers: deque[Answer] = deque()
        self.asked: list[str] = []
        self.opened: list[str] = []  # files and folders the weaver asked to see
        self.counter = _InputCounter()
        app.qapp.installEventFilter(self.counter)
        app.show_warning = self._warning  # type: ignore[method-assign]
        self.warnings: list[tuple[str, str]] = []
        real_new_window = app.new_window

        def new_window(document: Document, recovery_id: str | None = None) -> MainWindow:
            window = real_new_window(document, recovery_id)
            self._install(window)
            return window

        app.new_window = new_window  # type: ignore[method-assign]

    def stop(self) -> None:
        self.app.qapp.removeEventFilter(self.counter)
        grabber = QWidget.mouseGrabber()
        if grabber is not None:  # a test that failed with the button still down
            grabber.releaseMouse()

    # ------------------------------------------------------------ windows

    @property
    def w(self) -> MainWindow:
        """The window the user is looking at: the newest one."""
        assert self.app.windows, "every window is closed"
        return self.app.windows[-1]

    def open_window(self, document: Document) -> MainWindow:
        window = self.app.new_window(document)
        window.resize(1100, 760)
        window.canvas.animate_zoom = False
        self.qtbot.waitExposed(window)
        self._activate(window)
        return window

    def _activate(self, window: MainWindow) -> None:
        """Bring ``window`` to the front, as the window manager does for a new window."""
        if not window.isActiveWindow():
            window.activateWindow()
            self.qtbot.waitUntil(window.isActiveWindow, timeout=2000)

    def _install(self, w: MainWindow) -> None:
        """Replace the native choosers and question boxes with the answer queue."""
        w.canvas.animate_zoom = False
        w.ask_open_path = lambda: self._path("Open")  # type: ignore[method-assign]
        w.ask_save_path = lambda: self._path("Save")  # type: ignore[method-assign]
        w.ask_cards_path = lambda: self._path("Export Loom Cards")  # type: ignore[method-assign]
        w.ask_export_path = lambda: self._path("Export WIF")  # type: ignore[method-assign]
        w.ask_image_path = lambda fmt: self._path("Export Image")  # type: ignore[method-assign]
        w.run_dialog = self._dialog  # type: ignore[method-assign]
        w.ask_unsaved = lambda: self._button("Unsaved Changes", Button.Cancel)  # type: ignore[method-assign]
        w.confirm = lambda title, text, ok_text: self._bool(title)  # type: ignore[method-assign]
        w.confirm_removal = lambda title, items: self._bool(title)  # type: ignore[method-assign]
        w.show_error = lambda title, text: self._note(title, text)  # type: ignore[method-assign]
        w.show_blocked = lambda title, problems: self._note(title, "")  # type: ignore[method-assign]
        w.show_notes = lambda title, text: self._note(title, text)  # type: ignore[method-assign]
        w.ask_printer = self._printer  # type: ignore[method-assign]
        w.open_location = self._open_location  # type: ignore[method-assign]

    def _printer(self) -> QPrinter | None:
        """The print dialog: Cancel, or Print (1 step) to a PDF file standing in for
        the printer."""
        answer = self._take("Print")
        self.steps += 1
        if answer is _DISMISS or answer is None:
            return None
        printer = QPrinter()
        printer.setOutputFormat(QPrinter.OutputFormat.PdfFormat)
        printer.setOutputFileName(str(answer.path if isinstance(answer, Accept) else answer))
        return printer

    def _open_location(self, url: QUrl) -> bool:
        self.opened.append(url.toLocalFile())
        return True

    def _take(self, question: str) -> Answer:
        self.asked.append(question)
        return self.answers.popleft() if self.answers else _DISMISS

    def _path(self, question: str) -> Path | None:
        """A file chooser: Cancel, a typed name then Save or Open (2 steps), or
        ``Accept(path)``, the name Thrums suggested (1 step)."""
        answer = self._take(question)
        if answer is _DISMISS or answer is None:
            self.steps += 1  # Cancel
            return None
        if isinstance(answer, Accept):
            self.steps += 1
            self.typed += 1
            return answer.path
        self.steps += 2
        self.typed += 2
        return Path(answer)

    def _button(self, question: str, dismiss: Button) -> Button:
        answer = self._take(question)
        self.steps += 1
        return dismiss if answer is _DISMISS else answer

    def _bool(self, question: str) -> bool:
        answer = self._take(question)
        self.steps += 1
        return False if answer is _DISMISS else bool(answer)

    def _note(self, title: str, text: str) -> None:
        self.asked.append(title)
        self.warnings.append((title, text))
        self.steps += 1  # OK

    def _warning(self, title: str, text: str, parent: QWidget | None = None) -> None:
        self._note(title, text)

    def _dialog(self, dialog: QDialog) -> bool:
        """Show the real dialog. The answer works it like a person; with no answer the
        user presses Escape, which is how most people close a box they did not want."""
        answer = self._take(dialog.windowTitle())
        dialog.show()
        self.qtbot.waitExposed(dialog)
        if answer is _DISMISS:
            self.key(Qt.Key.Key_Escape, widget=dialog)
        else:
            answer(self, dialog)
        accepted = dialog.result() == QDialog.DialogCode.Accepted
        dialog.hide()
        return accepted

    # ------------------------------------------------------------ hands

    def click(self, widget: QWidget, pos: QPoint | None = None, *, double: bool = False) -> None:
        self.steps += 1
        if pos is None:
            pos = widget.rect().center()
        left, none = Qt.MouseButton.LeftButton, Qt.KeyboardModifier(0)
        QTest.mouseClick(widget, left, none, pos)
        if double:
            # What a mouse sends for the second click of a double-click: no second
            # press, but a double-click event, then the release.
            event = QMouseEvent(
                QEvent.Type.MouseButtonDblClick,
                QPointF(pos),
                QPointF(widget.mapToGlobal(pos)),
                left,
                left,
                none,
            )
            QApplication.sendEvent(widget, event)
            QTest.mouseRelease(widget, left, none, pos)

    def key(
        self,
        key: Qt.Key,
        modifier: Qt.KeyboardModifier = Qt.KeyboardModifier.NoModifier,
        *,
        widget: QWidget | None = None,
    ) -> None:
        self.steps += 1
        QTest.keyClick(widget or self._focus(), key, modifier)

    def _focus(self) -> QWidget:
        popup = QApplication.activePopupWidget()
        if popup is not None:
            return popup
        modal = QApplication.activeModalWidget()
        if modal is not None:
            return modal
        if self.app.windows:
            self._activate(self.w)
        focus = QApplication.focusWidget()
        return focus if focus is not None else self.w

    def click_menu(self, *path: str) -> None:
        """Click through the menus by their visible text, as a person reads them."""
        self._activate(self.w)
        bar = self.w.menuBar()
        top = _find(bar.actions(), path[0])
        self.click(bar, bar.actionGeometry(top).center())
        menu = top.menu()
        for text in path[1:]:
            assert isinstance(menu, QMenu), f"{path}: not a menu"
            assert menu.isVisible(), f"{path}: menu did not open"
            action = _find(menu.actions(), text)
            self.click(menu, menu.actionGeometry(action).center())
            menu = action.menu()

    def click_cell(self, cell: Cell, *, where: str = "center", double: bool = False) -> None:
        """Click a cell of the canvas: in the middle, or 1 px inside a corner or edge
        (a hand that is not quite on target)."""
        canvas = self.w.canvas
        rect = canvas.cell_rect(cell)
        x0, y0, x1, y1 = rect.left(), rect.top(), rect.right(), rect.bottom()
        points = {
            "center": rect.center(),
            "top left": QPointF(x0 + 1, y0 + 1),
            "bottom right": QPointF(x1 - 1, y1 - 1),
            "left edge": QPointF(x0 + 1, rect.center().y()),
            "right edge": QPointF(x1 - 1, rect.center().y()),
            "on the left line": QPointF(x0, rect.center().y()),
        }
        self.click(canvas.viewport(), points[where].toPoint(), double=double)

    def press_and_move(self, cells: list[Cell]) -> None:
        """Start a drag and stop moving, without letting go of the button."""
        canvas = self.w.canvas
        vp = canvas.viewport()
        self.steps += 1
        start = canvas.cell_center(cells[0])
        QTest.mousePress(vp, Qt.MouseButton.LeftButton, Qt.KeyboardModifier(0), start)
        for cell in cells[1:]:
            QTest.mouseMove(vp, canvas.cell_center(cell))

    def release(self, cell: Cell) -> None:
        canvas = self.w.canvas
        QTest.mouseRelease(
            canvas.viewport(),
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier(0),
            canvas.cell_center(cell),
        )

    # ------------------------------------------------------------ checks

    def assert_normal(self) -> None:
        """No menu or box left open, no stroke half done, and a sound draft."""
        QApplication.processEvents()
        assert QApplication.activePopupWidget() is None, "a menu is still open"
        modal = QApplication.activeModalWidget()
        assert modal is None, f"{modal.windowTitle()!r} is still open"
        for w in self.app.windows:
            assert w.isVisible()
            assert w.canvas._stroke is None, "a stroke is still in progress"
            w.document.draft.check_shapes()


_DISMISS = object()


class Accept:
    """The user accepts the file name Thrums suggested (which is ``path``)."""

    def __init__(self, path: Path) -> None:
        self.path = path


def _find(actions: list[QAction], text: str) -> QAction:
    for action in actions:
        if action.text().replace("&", "") == text or action.text() == text:
            return action
    shown = [a.text().replace("&", "") for a in actions if not a.isSeparator()]
    raise AssertionError(f"no {text!r} in {shown}")


def answer_with(*steps: Callable[[User, QDialog], None]) -> Callable[[User, QDialog], None]:
    def run(user: User, dialog: QDialog) -> None:
        for step in steps:
            step(user, dialog)

    return run
