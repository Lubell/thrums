"""Global error handling (SPEC 14.2).

An unexpected exception is logged with its traceback, every open draft with
unsaved changes is copied to the recovery folder, and a plain-language dialog
offers to keep working or quit. Qt's own warnings go to the log too.
"""

from __future__ import annotations

import logging
import sys
import traceback
from collections.abc import Callable
from types import TracebackType

from PySide6.QtCore import QCoreApplication, QMessageLogContext, QtMsgType, qInstallMessageHandler
from PySide6.QtWidgets import QMessageBox, QWidget

from thrums.app.logs import log_path

log = logging.getLogger("thrums.crash")

ExceptHook = Callable[[type[BaseException], BaseException, TracebackType | None], None]

KEEP_WORKING = "keep"
QUIT = "quit"


class CrashHandler:
    def __init__(
        self,
        save_recovery: Callable[[], list[str]],
        quit_app: Callable[[], None],
        parent: Callable[[], QWidget | None] = lambda: None,
    ) -> None:
        self.save_recovery = save_recovery
        self.quit_app = quit_app
        self.parent = parent
        self._busy = False
        self._previous: ExceptHook | None = None
        self.ask: Callable[[str, str], str] = self._ask  # replaced in tests

    def install(self) -> None:
        self._previous = sys.excepthook
        sys.excepthook = self.handle
        qInstallMessageHandler(_qt_message)

    def uninstall(self) -> None:
        if self._previous is not None:
            sys.excepthook = self._previous
        qInstallMessageHandler(None)

    def handle(
        self, kind: type[BaseException], exc: BaseException, tb: TracebackType | None
    ) -> None:
        if issubclass(kind, KeyboardInterrupt):
            sys.__excepthook__(kind, exc, tb)
            return
        log.error(
            "unexpected error:\n%s", "".join(traceback.format_exception(kind, exc, tb)).rstrip()
        )
        if self._busy:
            return  # an error while the dialog is up: logged, nothing more
        self._busy = True
        try:
            try:
                saved = self.save_recovery()
            except Exception:
                log.exception("could not write recovery copies")
                saved = []
            t = QCoreApplication.translate
            if saved:
                kept = t(
                    "Crash",
                    "Your unsaved work has been kept, and Thrums will offer it back next time.",
                )
            else:
                kept = t("Crash", "There was no unsaved work to keep.")
            text = t(
                "Crash",
                "Thrums ran into a problem it did not expect. {0}\n\n"
                "Details are in the log file:\n{1}",
            ).format(kept, log_path())
            if self.ask(t("Crash", "Something went wrong"), text) == QUIT:
                self.quit_app()
        finally:
            self._busy = False

    def _ask(self, title: str, text: str) -> str:
        box = QMessageBox(self.parent())
        box.setIcon(QMessageBox.Icon.Warning)
        box.setWindowTitle(title)
        box.setText(text)
        t = QCoreApplication.translate
        keep = box.addButton(t("Crash", "Keep Working"), QMessageBox.ButtonRole.AcceptRole)
        box.addButton(t("Crash", "Quit"), QMessageBox.ButtonRole.DestructiveRole)
        box.setDefaultButton(keep)
        box.exec()
        return KEEP_WORKING if box.clickedButton() is keep else QUIT


def _qt_message(kind: QtMsgType, context: QMessageLogContext, message: str) -> None:
    level = {
        QtMsgType.QtDebugMsg: logging.DEBUG,
        QtMsgType.QtInfoMsg: logging.INFO,
        QtMsgType.QtWarningMsg: logging.WARNING,
        QtMsgType.QtCriticalMsg: logging.ERROR,
        QtMsgType.QtFatalMsg: logging.CRITICAL,
    }.get(kind, logging.WARNING)
    logging.getLogger("qt").log(level, "%s", message)
