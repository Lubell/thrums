"""The yarn library browser: search and filter, then "Add to Draft" (SPEC 7.5)."""

from __future__ import annotations

from collections.abc import Callable, Sequence

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from thrums.app.yarn_sources import YarnSource
from thrums.core.yarn import (
    FIBER_LABELS,
    SYSTEM_LABELS,
    CountSystem,
    Fiber,
    Yarn,
    YarnLibrary,
    m_per_kg_to_yd_per_lb,
    yd_per_lb_to_m_per_kg,
)
from thrums.ui.dialogs.common import sentence as _sentence
from thrums.ui.dialogs.common import tr
from thrums.ui.dialogs.yarn_editor import grist_text, put_up_grist_text
from thrums.ui.widgets import WrappedLabel


def describe_yarn(yarn: Yarn, builtin: bool) -> str:
    lines = [yarn.name]
    fiber = tr(FIBER_LABELS[yarn.fiber])
    if yarn.fiber_detail:
        fiber += f" ({yarn.fiber_detail})"
    lines.append(tr("Fiber: {0}").format(fiber))
    if yarn.brand:
        lines.append(tr("Brand: {0}").format(yarn.brand))
    if yarn.weight_class:
        lines.append(tr("Weight: {0}").format(yarn.weight_class))
    if yarn.count:
        lines.append(tr("Count: {0}; {1}").format(yarn.count.label(), grist_text(yarn.count)))
    elif yarn.put_up:
        lines.append(tr("Grist: {0}").format(put_up_grist_text(yarn.put_up)))
    else:
        lines.append(tr("Count: not known"))
    if yarn.put_up:
        lines.append(tr("Ball or skein: {0}").format(yarn.put_up.label()))
    lines.append(tr("WPI: {0:g}").format(yarn.wpi) if yarn.wpi else tr("WPI: not measured yet"))
    if yarn.suggested_sett_epcm:
        o, b, d = yarn.suggested_sett_epcm
        lines.append(tr("Suggested sett: {0:g}, {1:g}, {2:g} ends per cm").format(o, b, d))
    if yarn.source:
        lines.append(tr("Source: {0}").format(yarn.source))
    if yarn.link:
        lines.append(yarn.link)
    if yarn.notes:
        lines.append(yarn.notes)
    lines.append(tr("Built in") if builtin else tr("From your yarns"))
    return "\n".join(lines)


class YarnBrowser(QDialog):
    """Pick yarns from the library. ``chosen()`` is the selected yarn."""

    def __init__(
        self,
        library: YarnLibrary,
        parent: QWidget | None = None,
        *,
        imperial: bool = False,
        sources: Sequence[YarnSource] = (),
        find_online: Callable[[YarnSource, str], tuple[YarnLibrary, Yarn] | None] | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle(tr("Yarn Library"))
        self.setMinimumSize(620, 440)
        self.library = library
        self.imperial = imperial
        col = QVBoxLayout(self)

        filters = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setPlaceholderText(tr("Search names, brands and counts"))
        self.search.setClearButtonEnabled(True)
        self.fiber = QComboBox()
        self.fiber.addItem(tr("Any fiber"), None)
        for f in Fiber:
            self.fiber.addItem(tr(FIBER_LABELS[f]), f)
        self.system = QComboBox()
        self.system.addItem(tr("Any count system"), None)
        for s in CountSystem:
            self.system.addItem(_sentence(tr(SYSTEM_LABELS[s])), s)
        filters.addWidget(self.search, 1)
        filters.addWidget(self.fiber)
        filters.addWidget(self.system)
        col.addLayout(filters)

        grist = QHBoxLayout()
        unit = tr("yd/lb") if imperial else tr("m/kg")
        self.min_grist = self._grist_box()
        self.max_grist = self._grist_box()
        grist.addWidget(QLabel(tr("Grist from")))
        grist.addWidget(self.min_grist)
        grist.addWidget(QLabel(tr("to")))
        grist.addWidget(self.max_grist)
        grist.addWidget(QLabel(unit))
        grist.addStretch(1)
        col.addLayout(grist)

        body = QHBoxLayout()
        self.list = QListWidget()
        self.list.setMinimumWidth(260)
        self.details = WrappedLabel()
        self.details.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        self.details.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        body.addWidget(self.list, 1)
        body.addWidget(self.details, 1)
        col.addLayout(body, 1)
        self.count_label = QLabel()
        self.count_label.setProperty("role", "caption")
        footer = QHBoxLayout()
        footer.addWidget(self.count_label, 1)
        # One button per online source; none until a source can be used (SPEC 7.6).
        self.find_online = find_online
        self.source_buttons: list[QPushButton] = []
        for source in sources if find_online else ():
            button = QPushButton(tr("Find on {0}...").format(source.name))
            button.clicked.connect(lambda _c=False, s=source: self.ask_find_online(s))
            footer.addWidget(button)
            self.source_buttons.append(button)
        col.addLayout(footer)

        self.buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Cancel)
        self.add_button = QPushButton(tr("Add to Draft"))
        self.add_button.setDefault(True)
        self.buttons.addButton(self.add_button, QDialogButtonBox.ButtonRole.AcceptRole)
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        col.addWidget(self.buttons)

        self.search.textChanged.connect(self.refresh)
        self.fiber.currentIndexChanged.connect(self.refresh)
        self.system.currentIndexChanged.connect(self.refresh)
        self.min_grist.valueChanged.connect(self.refresh)
        self.max_grist.valueChanged.connect(self.refresh)
        self.list.currentItemChanged.connect(self._show_details)
        self.list.itemDoubleClicked.connect(lambda _i: self.accept())
        self.refresh()

    def _grist_box(self) -> QDoubleSpinBox:
        box = QDoubleSpinBox()
        box.setRange(0, 200_000)
        box.setDecimals(0)
        box.setSingleStep(100)
        box.setSpecialValueText(tr("Any"))
        box.setKeyboardTracking(False)
        return box

    def _grist_m_per_kg(self, box: QDoubleSpinBox) -> float | None:
        v = box.value()
        if not v:
            return None
        return yd_per_lb_to_m_per_kg(v) if self.imperial else v

    def set_grist_range(self, low_m_per_kg: float | None, high_m_per_kg: float | None) -> None:
        for box, v in ((self.min_grist, low_m_per_kg), (self.max_grist, high_m_per_kg)):
            box.setValue(0 if v is None else (m_per_kg_to_yd_per_lb(v) if self.imperial else v))

    def visible_yarns(self) -> list[Yarn]:
        return [self.list.item(i).data(Qt.ItemDataRole.UserRole) for i in range(self.list.count())]

    def refresh(self) -> None:
        current = self.chosen()
        found = self.library.filter(
            text=self.search.text(),
            fiber=self.fiber.currentData(),
            system=self.system.currentData(),
            min_m_per_kg=self._grist_m_per_kg(self.min_grist),
            max_m_per_kg=self._grist_m_per_kg(self.max_grist),
        )
        self.list.blockSignals(True)
        self.list.clear()
        for y in found:
            detail = y.count.label() if y.count else tr(FIBER_LABELS[y.fiber])
            item = QListWidgetItem(f"{y.name}  ·  {detail}")
            item.setData(Qt.ItemDataRole.UserRole, y)
            self.list.addItem(item)
        self.list.blockSignals(False)
        ids = [y.id for y in found]
        self.list.setCurrentRow(ids.index(current.id) if current and current.id in ids else 0)
        self._show_details()
        total = len(self.library.yarns)
        self.count_label.setText(tr("{0} of {1} yarns").format(len(found), total))

    def ask_find_online(self, source: YarnSource) -> bool:
        """Look a yarn up in ``source``; one that was added to My Yarns is then chosen."""
        if self.find_online is None:
            return False
        result = self.find_online(source, self.search.text().strip())
        if result is None:
            return False
        self.library, yarn = result
        self.search.clear()
        self.fiber.setCurrentIndex(0)
        self.system.setCurrentIndex(0)
        self.refresh()
        return self.select(yarn.id)

    def select(self, yarn_id: str) -> bool:
        for i in range(self.list.count()):
            if self.list.item(i).data(Qt.ItemDataRole.UserRole).id == yarn_id:
                self.list.setCurrentRow(i)
                return True
        return False

    def chosen(self) -> Yarn | None:
        item = self.list.currentItem()
        if item is None:
            return None
        yarn: Yarn = item.data(Qt.ItemDataRole.UserRole)
        return yarn

    def _show_details(self) -> None:
        y = self.chosen()
        self.add_button.setEnabled(y is not None)
        if y is None:
            self.details.setText(tr("No yarns match. Clear a filter, or make a new yarn."))
            return
        self.details.setText(describe_yarn(y, self.library.is_builtin(y.id)))
