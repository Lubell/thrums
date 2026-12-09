"""Resize Draft dialog: ends and picks. Shafts and treadles belong to the loom."""

from __future__ import annotations

from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from thrums.core.model import Draft
from thrums.ui.dialogs.common import tr
from thrums.ui.dialogs.new_draft import MAX_SIZE
from thrums.ui.widgets import WrappedLabel


class ResizeDialog(QDialog):
    def __init__(self, draft: Draft, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(tr("Resize Draft"))
        col = QVBoxLayout(self)
        form = QFormLayout()
        self.ends = QSpinBox()
        self.picks = QSpinBox()
        for box, value in ((self.ends, draft.num_ends), (self.picks, draft.num_picks)):
            box.setRange(1, MAX_SIZE)
            box.setValue(value)
        form.addRow(tr("Ends"), self.ends)
        form.addRow(tr("Picks"), self.picks)
        col.addLayout(form)
        note = WrappedLabel(
            tr(
                "Ends and picks are added or removed at the end. "
                "To change shafts or treadles, edit the loom."
            )
        )
        note.setProperty("role", "caption")
        col.addWidget(note)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        col.addWidget(buttons)

    def values(self) -> tuple[int, int]:
        """(ends, picks) as entered."""
        return self.ends.value(), self.picks.value()
