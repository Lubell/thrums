"""Substitute Blocks dialog (stage 18): read the draft as a profile and expand it."""

from __future__ import annotations

from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QVBoxLayout,
    QWidget,
)

from thrums.core.blocks import (
    BLOCK_LABELS,
    BLOCK_SOURCES,
    BlockStructure,
    num_blocks,
    shafts_needed,
    treadles_needed,
)
from thrums.core.loom import MAX_SHAFTS
from thrums.core.model import Draft
from thrums.ui.dialogs.common import tr
from thrums.ui.widgets import WrappedLabel


class BlocksDialog(QDialog):
    def __init__(self, profile: Draft, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(tr("Substitute Blocks"))
        self.setMinimumWidth(380)
        self.profile = profile
        col = QVBoxLayout(self)
        col.addWidget(
            WrappedLabel(
                tr(
                    "Reads this draft as a profile: each shaft is a block, each end and pick "
                    "one block square, and a filled tie-up square weaves the block as pattern. "
                    "The full draft opens in a new window."
                )
            )
        )
        form = QFormLayout()
        self.structure = QComboBox()
        for structure in BlockStructure:
            self.structure.addItem(tr(BLOCK_LABELS[structure].capitalize()), structure)
        form.addRow(tr("Structure:"), self.structure)
        col.addLayout(form)
        self.summary = WrappedLabel("")
        col.addWidget(self.summary)
        self.buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        col.addWidget(self.buttons)
        self.structure.currentIndexChanged.connect(self._update)
        self._update()

    def chosen(self) -> BlockStructure:
        value = self.structure.currentData()
        assert isinstance(value, BlockStructure)
        return value

    def _update(self) -> None:
        structure = self.chosen()
        blocks = num_blocks(self.profile)
        ok = self.buttons.button(QDialogButtonBox.StandardButton.Ok)
        if blocks == 0:
            self.summary.setText(tr("Thread the profile first: each shaft is one block."))
            ok.setEnabled(False)
            return
        shafts = shafts_needed(structure, blocks)
        if shafts > MAX_SHAFTS:
            self.summary.setText(
                tr("{0} blocks need {1} shafts; Thrums allows {2}.").format(
                    blocks, shafts, MAX_SHAFTS
                )
            )
            ok.setEnabled(False)
            return
        treadles = treadles_needed(structure, self.profile)
        how = tr("{0} treadles").format(treadles) if treadles is not None else tr("a liftplan")
        self.summary.setText(
            tr(
                "{0} blocks: {1} shafts and {2}. Each square becomes 4 ends and 4 picks. "
                "Source: {3}."
            ).format(blocks, shafts, how, BLOCK_SOURCES[structure])
        )
        ok.setEnabled(True)
