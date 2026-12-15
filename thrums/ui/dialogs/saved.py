"""The note after an export: where the file went, with Open and Show in Folder.

It does not block: the weaver can leave it open and keep working, so a task takes
no extra clicks (DECISIONS 2026-12-14, persona fixes). Important results are never
reported only in the status bar.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import QCoreApplication, QUrl
from PySide6.QtWidgets import QDialog, QDialogButtonBox, QPushButton, QVBoxLayout, QWidget

from thrums.ui.widgets import WrappedLabel

Opener = Callable[[QUrl], bool]


def tr(text: str) -> str:
    return QCoreApplication.translate("Saved", text)


class SavedDialog(QDialog):
    """``text`` names the file; ``opener`` opens a URL (QDesktopServices.openUrl)."""

    def __init__(
        self,
        title: str,
        text: str,
        path: Path,
        opener: Opener,
        parent: QWidget | None = None,
        *,
        note: str = "",
    ) -> None:
        super().__init__(parent)
        self.path = path
        self.opener = opener
        self.setWindowTitle(title)
        self.setModal(False)
        col = QVBoxLayout(self)
        col.setSpacing(12)
        self.message = WrappedLabel(text)
        self.message.setMinimumWidth(380)
        col.addWidget(self.message)
        self.note = WrappedLabel(note)
        self.note.setVisible(bool(note))
        col.addWidget(self.note)
        self.problem = WrappedLabel("")
        self.problem.setProperty("role", "error")
        self.problem.setVisible(False)
        col.addWidget(self.problem)
        self.buttons = QDialogButtonBox()
        self.open_button: QPushButton = self.buttons.addButton(
            tr("Open"), QDialogButtonBox.ButtonRole.AcceptRole
        )
        self.folder_button: QPushButton = self.buttons.addButton(
            tr("Show in Folder"), QDialogButtonBox.ButtonRole.ActionRole
        )
        self.close_button: QPushButton = self.buttons.addButton(
            tr("Close"), QDialogButtonBox.ButtonRole.RejectRole
        )
        self.open_button.setDefault(True)
        self.open_button.clicked.connect(self.open_file)
        self.folder_button.clicked.connect(self.show_folder)
        self.close_button.clicked.connect(self.reject)
        col.addWidget(self.buttons)

    def _open(self, target: Path) -> bool:
        if self.opener(QUrl.fromLocalFile(str(target))):
            return True
        self.problem.setText(
            tr("Thrums could not open {0}. Open it from your file manager instead.").format(target)
        )
        self.problem.setVisible(True)
        return False

    def open_file(self) -> bool:
        """Open the file in the program the system uses for it (a PDF viewer, say)."""
        if self._open(self.path):
            self.accept()
            return True
        return False

    def show_folder(self) -> bool:
        """Open the folder that holds the file."""
        if self._open(self.path.parent):
            self.accept()
            return True
        return False
