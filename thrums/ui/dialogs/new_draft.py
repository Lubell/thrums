"""New Draft dialog: loom, size, and title (DECISIONS 2026-12-09)."""

from __future__ import annotations

from pathlib import Path

import numpy as np
from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from thrums.core.loom import LoomProfile, PresetLibrary
from thrums.core.model import MAX_THREADS, Draft
from thrums.ui.dialogs.common import loom_summary, tr
from thrums.ui.dialogs.loom_browser import LoomBrowser
from thrums.ui.dialogs.loom_editor import LoomEditor
from thrums.ui.widgets import WrappedLabel

DEFAULT_LOOM_ID = "generic/jack-4s-6t"  # until the user has chosen one
DEFAULT_SIZE = 24
MAX_SIZE = MAX_THREADS


class NewDraftDialog(QDialog):
    looms_saved = Signal(Path)  # a loom was saved to My Looms from the editor

    def __init__(
        self,
        library: PresetLibrary,
        last_loom: str | None = None,
        parent: QWidget | None = None,
        *,
        looms_dir: Path | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle(tr("New Draft"))
        self.resize(600, 620)
        self.looms_dir = looms_dir
        self.custom: LoomProfile | None = None
        col = QVBoxLayout(self)

        heading = QLabel(tr("Loom"))
        heading.setProperty("role", "heading")
        col.addWidget(heading)
        self.browser = LoomBrowser(library, self)
        if not (last_loom and self.browser.select(last_loom)):
            self.browser.select(DEFAULT_LOOM_ID)
        col.addWidget(self.browser, 1)

        custom_row = QHBoxLayout()
        self.custom_label = WrappedLabel()
        self.custom_button = QPushButton(tr("Custom Loom..."))
        self.custom_button.clicked.connect(self.edit_custom)
        custom_row.addWidget(self.custom_label, 1)
        custom_row.addWidget(self.custom_button)
        col.addLayout(custom_row)

        form = QFormLayout()
        self.ends = QSpinBox()
        self.picks = QSpinBox()
        for box in (self.ends, self.picks):
            box.setRange(1, MAX_SIZE)
            box.setValue(DEFAULT_SIZE)
        self.title = QLineEdit()
        self.title.setPlaceholderText(tr("Untitled draft"))
        form.addRow(tr("Ends"), self.ends)
        form.addRow(tr("Picks"), self.picks)
        form.addRow(tr("Title"), self.title)
        col.addLayout(form)
        self.draw_cloth = QCheckBox(tr("Start by drawing the cloth"))
        self.draw_cloth.setToolTip(
            tr("Draw the drawdown; Thrums works out the threading, tie-up and treadling")
        )
        col.addWidget(self.draw_cloth)

        self.buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        self.ok = self.buttons.button(QDialogButtonBox.StandardButton.Ok)
        self.ok.setText(tr("Create Draft"))
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        col.addWidget(self.buttons)

        self.browser.selection_changed.connect(self._on_preset)
        self.browser.activated.connect(self.accept)
        self._update()

    def _on_preset(self) -> None:
        self.custom = None  # choosing a preset replaces a custom loom
        self._update()

    def _update(self) -> None:
        if self.custom is not None:
            self.custom_label.setText(
                tr("Custom loom: {0}").format(self.custom.name or loom_summary(self.custom))
            )
        else:
            self.custom_label.setText(tr("Or set up a loom that is not in the list."))
        self.ok.setEnabled(self.loom() is not None)

    def edit_custom(self) -> None:
        editor = self.make_editor()
        if self.run_editor(editor):
            self.custom = editor.profile()
            self.browser.list.clearSelection()
            self._update()

    def make_editor(self) -> LoomEditor:
        preset = self.browser.selected()
        start = self.custom or (preset.to_profile() if preset else None)
        if start is None:
            start = next(iter(self.browser.library.presets.values())).to_profile()
        editor = LoomEditor(start, self, looms_dir=self.looms_dir, title=tr("Custom Loom"))
        editor.saved.connect(self.looms_saved.emit)
        return editor

    def run_editor(self, editor: LoomEditor) -> bool:
        """Replaceable in tests."""
        return editor.exec() == QDialog.DialogCode.Accepted

    def loom(self) -> LoomProfile | None:
        if self.custom is not None:
            return self.custom
        preset = self.browser.selected()
        return preset.to_profile() if preset is not None else None

    def preset_id(self) -> str | None:
        """The chosen preset (to remember), or None for a custom loom."""
        if self.custom is not None:
            return self.custom.preset_id
        preset = self.browser.selected()
        return preset.id if preset else None

    def draft(self) -> Draft:
        loom = self.loom()
        if loom is None:
            raise ValueError("no loom chosen")
        draft = Draft.new(loom, self.ends.value(), self.picks.value())
        draft.meta.title = self.title.text().strip()
        if self.draw_cloth.isChecked():  # draw cloth mode, starting from a blank drawing
            draft.drawing = np.zeros((draft.num_picks, draft.num_ends), dtype=bool)
        return draft
