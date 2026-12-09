"""The loom preset browser: filter by maker, type, and shafts (SPEC 6.2, stage 7)."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QVBoxLayout,
    QWidget,
)

from thrums.core.loom import LoomPreset, LoomType, PresetLibrary
from thrums.ui.dialogs.common import loom_summary, loom_type_name, tr
from thrums.ui.widgets import WrappedLabel

_ID = Qt.ItemDataRole.UserRole


class LoomBrowser(QWidget):
    """A filtered list of presets with details of the selected one."""

    activated = Signal()  # double-click or Enter on a preset
    selection_changed = Signal()

    def __init__(self, library: PresetLibrary, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.library = library
        col = QVBoxLayout(self)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(8)

        filters = QHBoxLayout()
        self.maker = QComboBox()
        self.loom_type = QComboBox()
        self.shafts = QComboBox()
        for box, label in (
            (self.maker, tr("Maker")),
            (self.loom_type, tr("Type")),
            (self.shafts, tr("Shafts")),
        ):
            caption = QLabel(label)
            caption.setProperty("role", "caption")
            caption.setBuddy(box)
            filters.addWidget(caption)
            filters.addWidget(box, 1)
            box.currentIndexChanged.connect(self._fill)
        col.addLayout(filters)

        self.list = QListWidget()
        self.list.setObjectName("PresetList")
        self.list.currentItemChanged.connect(self._on_current)
        self.list.itemActivated.connect(lambda _item: self.activated.emit())
        col.addWidget(self.list, 1)

        self.details = WrappedLabel()
        self.details.setTextFormat(Qt.TextFormat.RichText)
        self.details.setOpenExternalLinks(True)
        self.details.setMinimumHeight(64)
        self.details.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        col.addWidget(self.details)

        self._fill_filters()
        self._fill()

    # ------------------------------------------------------------ filters

    def _fill_filters(self) -> None:
        presets = list(self.library.presets.values())
        self.maker.addItem(tr("All makers"), None)
        for m in sorted({p.manufacturer for p in presets}, key=str.casefold):
            self.maker.addItem(m, m)
        self.loom_type.addItem(tr("All types"), None)
        for t in LoomType:
            if any(p.profile.loom_type is t for p in presets):
                self.loom_type.addItem(loom_type_name(t), t)
        self.shafts.addItem(tr("Any number"), None)
        for n in sorted({p.profile.num_shafts for p in presets}):
            self.shafts.addItem(str(n), n)

    def set_filters(
        self,
        *,
        manufacturer: str | None = None,
        loom_type: LoomType | None = None,
        shafts: int | None = None,
    ) -> None:
        for box, value in (
            (self.maker, manufacturer),
            (self.loom_type, loom_type),
            (self.shafts, shafts),
        ):
            i = box.findData(value)
            box.setCurrentIndex(max(0, i))

    def visible_presets(self) -> list[LoomPreset]:
        return self.library.filter(
            manufacturer=self.maker.currentData(),
            loom_type=self.loom_type.currentData(),
            shafts=self.shafts.currentData(),
        )

    def _fill(self) -> None:
        keep = self.selected_id()
        self.list.blockSignals(True)
        self.list.clear()
        for p in self.visible_presets():
            item = QListWidgetItem(p.display_name)
            item.setToolTip(loom_summary(p.profile))
            item.setData(_ID, p.id)
            self.list.addItem(item)
        self.list.blockSignals(False)
        if keep is not None:
            self.select(keep)
        if self.list.currentItem() is None and self.list.count():
            self.list.setCurrentRow(0)
        self._on_current()

    # ------------------------------------------------------------ selection

    def selected_id(self) -> str | None:
        item = self.list.currentItem() if hasattr(self, "list") else None
        return None if item is None else str(item.data(_ID))

    def selected(self) -> LoomPreset | None:
        pid = self.selected_id()
        return None if pid is None else self.library.get(pid)

    def select(self, preset_id: str) -> bool:
        """Select a preset by id if it is visible under the current filters."""
        for i in range(self.list.count()):
            if self.list.item(i).data(_ID) == preset_id:
                self.list.setCurrentRow(i)
                return True
        return False

    def _on_current(self, *_args: object) -> None:
        self.details.setText(self._details(self.selected()))
        self.selection_changed.emit()

    def _details(self, p: LoomPreset | None) -> str:
        if p is None:
            return tr("No loom matches these filters.")
        prof = p.profile
        lines = [f"<b>{_esc(p.display_name)}</b>", _esc(loom_summary(prof))]
        extra = []
        if prof.max_treadles_per_pick > 1:
            extra.append(tr("up to {0} treadles per pick").format(prof.max_treadles_per_pick))
        if prof.max_dobby_bars:
            extra.append(tr("{0} dobby bars").format(prof.max_dobby_bars))
        if prof.weaving_width_cm:
            extra.append(tr("{0} cm weaving width").format(f"{prof.weaving_width_cm:g}"))
        if extra:
            lines.append(_esc(", ".join(extra).capitalize()))
        shafts = p.upgradable_to.get("num_shafts")
        if shafts:
            lines.append(
                _esc(tr("Can be upgraded to {0} shafts.").format(", ".join(map(str, shafts))))
            )
        if p.source_url:
            note = (
                tr("Specifications checked by a person.") if p.verified else tr("Not checked yet.")
            )
            lines.append(f'<a href="{_esc(p.source_url)}">{_esc(tr("Source"))}</a> · {_esc(note)}')
        if p.discontinued:
            lines.append(_esc(tr("No longer made.")))
        if p.notes:
            lines.append(_esc(p.notes))
        return "<br>".join(lines)


def _esc(text: str) -> str:
    return (
        text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")
    )


class ChooseLoomDialog(QDialog):
    """Pick a preset to move the current draft to (Draft > Change Loom)."""

    def __init__(
        self, library: PresetLibrary, current_id: str | None, parent: QWidget | None = None
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle(tr("Change Loom"))
        self.resize(560, 520)
        col = QVBoxLayout(self)
        self.browser = LoomBrowser(library, self)
        if current_id:
            self.browser.select(current_id)
        col.addWidget(self.browser, 1)
        self.buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        ok = self.buttons.button(QDialogButtonBox.StandardButton.Ok)
        ok.setText(tr("Use This Loom"))
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        self.browser.activated.connect(self.accept)
        self.browser.selection_changed.connect(
            lambda: ok.setEnabled(self.browser.selected() is not None)
        )
        ok.setEnabled(self.browser.selected() is not None)
        col.addWidget(self.buttons)

    def preset(self) -> LoomPreset | None:
        return self.browser.selected()
