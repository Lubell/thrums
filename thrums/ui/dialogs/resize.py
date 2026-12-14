"""Resize Draft dialog: ends and picks. Shafts and treadles belong to the loom.

When the draft grows, it asks what goes in the new ends and picks: the pattern
continued (the default) or nothing (DECISIONS 2026-12-14, persona fixes).
"""

from __future__ import annotations

from PySide6.QtWidgets import (
    QButtonGroup,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLabel,
    QRadioButton,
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
        self.draft = draft
        self.setWindowTitle(tr("Resize Draft"))
        col = QVBoxLayout(self)
        form = QFormLayout()
        self.ends = QSpinBox()
        self.picks = QSpinBox()
        for box, value in ((self.ends, draft.num_ends), (self.picks, draft.num_picks)):
            box.setRange(1, MAX_SIZE)
            box.setValue(value)
            box.valueChanged.connect(self._refresh)
        form.addRow(tr("Ends"), self.ends)
        form.addRow(tr("Picks"), self.picks)
        col.addLayout(form)

        self.question = QLabel(tr("What goes in the new ends and picks?"))
        self.continue_button = QRadioButton(tr("Continue the pattern"))
        self.empty_button = QRadioButton(tr("Leave them empty"))
        self.continue_button.setChecked(True)
        group = QButtonGroup(self)
        group.addButton(self.continue_button)
        group.addButton(self.empty_button)
        col.addWidget(self.question)
        col.addWidget(self.continue_button)
        col.addWidget(self.empty_button)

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
        self._refresh()

    def grows(self) -> bool:
        return self.ends.value() > self.draft.num_ends or self.picks.value() > self.draft.num_picks

    def _refresh(self) -> None:
        grows = self.grows()
        for widget in (self.question, self.continue_button, self.empty_button):
            widget.setEnabled(grows)

    def values(self) -> tuple[int, int]:
        """(ends, picks) as entered."""
        return self.ends.value(), self.picks.value()

    def continue_pattern(self) -> bool:
        """Fill the added ends and picks with the pattern (only matters if it grows)."""
        return self.continue_button.isChecked()
