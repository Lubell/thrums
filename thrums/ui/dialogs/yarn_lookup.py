"""Find a yarn online and keep it in My Yarns (SPEC 7.6, DECISIONS 2026-12-18).

The weaver searches a ``YarnSource``, picks one result, and Thrums saves only the
approved facts (name, company, grams and length, WPI, weight name, fiber, link) to My
Yarns, marked with the source's name. Results are text only: no photos.
"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from thrums.app import my_yarns
from thrums.app.yarn_sources import YarnFacts, YarnSource, YarnSourceError, yarn_from_facts
from thrums.core.yarn import Yarn
from thrums.ui.dialogs.common import tr
from thrums.ui.widgets import WrappedLabel


def describe_facts(facts: YarnFacts) -> str:
    """What a source says about one yarn, one fact per line."""
    lines = [facts.name]
    if facts.company:
        lines.append(tr("Company: {0}").format(facts.company))
    if facts.weight_class:
        lines.append(tr("Weight: {0}").format(facts.weight_class))
    if facts.grams and facts.length:
        lines.append(
            tr("Ball or skein: {0:g} g, {1:g} {2}").format(
                facts.grams, facts.length, facts.length_unit
            )
        )
    if facts.wpi:
        lines.append(tr("WPI: {0:g}").format(facts.wpi))
    if facts.fiber:
        lines.append(tr("Fiber: {0}").format(facts.fiber))
    if facts.link:
        lines.append(facts.link)
    return "\n".join(lines)


class YarnLookup(QDialog):
    """Search ``source``; "Add to My Yarns" saves the chosen yarn and closes."""

    saved = Signal(Path)

    def __init__(
        self,
        source: YarnSource,
        parent: QWidget | None = None,
        *,
        yarns_dir: Path | None = None,
        text: str = "",
    ) -> None:
        super().__init__(parent)
        self.source = source
        self.yarns_dir = yarns_dir
        self.added: Yarn | None = None
        self.setWindowTitle(tr("Find on {0}").format(source.name))
        self.setMinimumSize(560, 400)
        col = QVBoxLayout(self)

        row = QHBoxLayout()
        self.search = QLineEdit(text)
        self.search.setPlaceholderText(tr("Yarn name or company"))
        self.search_button = QPushButton(tr("Search"))
        self.search_button.setDefault(True)
        row.addWidget(self.search, 1)
        row.addWidget(self.search_button)
        col.addLayout(row)

        self.status = WrappedLabel()
        col.addWidget(self.status)
        body = QHBoxLayout()
        self.list = QListWidget()
        self.list.setMinimumWidth(240)
        self.details = WrappedLabel()
        self.details.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        self.details.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        body.addWidget(self.list, 1)
        body.addWidget(self.details, 1)
        col.addLayout(body, 1)
        note = QLabel(
            tr("Only the name, company, ball size, WPI, weight, fiber and link are kept.")
        )
        note.setProperty("role", "caption")
        col.addWidget(note)

        self.buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Cancel)
        self.add_button = QPushButton(tr("Add to My Yarns"))
        self.buttons.addButton(self.add_button, QDialogButtonBox.ButtonRole.AcceptRole)
        self.buttons.accepted.connect(self.add_chosen)
        self.buttons.rejected.connect(self.reject)
        col.addWidget(self.buttons)

        self.search_button.clicked.connect(self.run_search)
        self.search.returnPressed.connect(self.run_search)
        self.list.currentItemChanged.connect(self._show_details)
        self.list.itemDoubleClicked.connect(lambda _i: self.add_chosen())
        self.status.setText(tr("Type a yarn name or company, then Search."))
        self._show_details()

    def results(self) -> list[YarnFacts]:
        return [self.list.item(i).data(Qt.ItemDataRole.UserRole) for i in range(self.list.count())]

    def chosen(self) -> YarnFacts | None:
        item = self.list.currentItem()
        if item is None:
            return None
        facts: YarnFacts = item.data(Qt.ItemDataRole.UserRole)
        return facts

    def run_search(self) -> bool:
        """Search the source for the text in the box. False if it could not."""
        text = self.search.text().strip()
        self.list.clear()
        if not text:
            self.status.setText(tr("Type a yarn name or company, then Search."))
            self._show_details()
            return False
        try:
            found = self.source.search(text)
        except YarnSourceError as exc:
            self.status.setText(tr("Could not search {0}: {1}").format(self.source.name, str(exc)))
            self._show_details()
            return False
        for facts in found:
            label = " · ".join(p for p in (facts.name, facts.company, facts.weight_class) if p)
            item = QListWidgetItem(label)
            item.setData(Qt.ItemDataRole.UserRole, facts)
            self.list.addItem(item)
        if found:
            self.status.setText(tr("{0} yarns found. Choose one to add.").format(len(found)))
            self.list.setCurrentRow(0)
        else:
            self.status.setText(tr("No yarns found. Try fewer or other words."))
        self._show_details()
        return True

    def _show_details(self) -> None:
        facts = self.chosen()
        self.add_button.setEnabled(facts is not None)
        self.details.setText(describe_facts(facts) if facts else "")

    def add_chosen(self) -> bool:
        """Save the chosen yarn to My Yarns and close. False if nothing is chosen or it
        could not be saved (the reason shows in the dialog)."""
        facts = self.chosen()
        if facts is None:
            return False
        try:
            yarn, path = my_yarns.save(yarn_from_facts(facts, self.source.name), self.yarns_dir)
        except (OSError, ValueError) as exc:
            self.status.setText(tr("Could not save the yarn: {0}").format(exc))
            return False
        self.added = yarn
        self.saved.emit(path)
        self.accept()
        return True
