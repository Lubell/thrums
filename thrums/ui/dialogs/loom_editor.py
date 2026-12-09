"""The loom editor: set up a loom by hand, use it, and optionally keep it in My Looms."""

from __future__ import annotations

import dataclasses
from pathlib import Path

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFormLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from thrums.app import my_looms
from thrums.core.loom import DEFAULT_MODES, MAX_SHAFTS, MIN_SHAFTS, LoomProfile, LoomType
from thrums.core.model import ControlMode, ShedType
from thrums.ui.dialogs.common import loom_type_name, tr

MAX_TREADLES = 64
MAX_DOBBY_BARS = 9999


class LoomEditor(QDialog):
    """Edit a loom profile. ``profile()`` is the result; ``saved`` fires after
    "Save to My Looms" writes a preset file."""

    saved = Signal(Path)

    def __init__(
        self,
        profile: LoomProfile,
        parent: QWidget | None = None,
        *,
        looms_dir: Path | None = None,
        title: str | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle(title or tr("Edit Loom"))
        self.setMinimumWidth(460)
        self.original = profile
        self.looms_dir = looms_dir
        self._saved_id: str | None = None
        col = QVBoxLayout(self)
        form = QFormLayout()
        form.setVerticalSpacing(8)
        col.addLayout(form)

        self.name = QLineEdit(profile.name)
        self.name.setPlaceholderText(tr("For example, My floor loom"))
        self.loom_type = QComboBox()
        for t in LoomType:
            self.loom_type.addItem(loom_type_name(t), t)
        self.control = QComboBox()
        self.control.addItem(tr("Treadles and tie-up"), ControlMode.TREADLE)
        self.control.addItem(tr("Liftplan"), ControlMode.LIFTPLAN)
        self.shed = QComboBox()
        self.shed.addItem(tr("Rising"), ShedType.RISING)
        self.shed.addItem(tr("Sinking"), ShedType.SINKING)
        self.shafts = QSpinBox()
        self.shafts.setRange(MIN_SHAFTS, MAX_SHAFTS)
        self.treadles = QSpinBox()
        self.treadles.setRange(1, MAX_TREADLES)
        self.per_pick = QSpinBox()
        self.per_pick.setRange(1, 4)
        self.dobby_bars = QSpinBox()
        self.dobby_bars.setRange(0, MAX_DOBBY_BARS)
        self.dobby_bars.setSpecialValueText(tr("Not set"))
        self.width_cm = QDoubleSpinBox()
        self.width_cm.setRange(0, 1000)
        self.width_cm.setDecimals(1)
        self.width_cm.setSuffix(" cm")
        self.width_cm.setSpecialValueText(tr("Not set"))

        form.addRow(tr("Name"), self.name)
        form.addRow(tr("Type"), self.loom_type)
        form.addRow(tr("Control"), self.control)
        form.addRow(tr("Shed"), self.shed)
        form.addRow(tr("Shafts"), self.shafts)
        form.addRow(tr("Treadles"), self.treadles)
        form.addRow(tr("Treadles per pick"), self.per_pick)
        form.addRow(tr("Dobby bars"), self.dobby_bars)
        form.addRow(tr("Weaving width"), self.width_cm)

        self.problem = QLabel()
        self.problem.setWordWrap(True)
        self.problem.setProperty("role", "error")
        col.addWidget(self.problem)

        self.buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        self.ok = self.buttons.button(QDialogButtonBox.StandardButton.Ok)
        self.ok.setText(tr("Use This Loom"))
        self.save_button = QPushButton(tr("Save to My Looms"))
        self.buttons.addButton(self.save_button, QDialogButtonBox.ButtonRole.ActionRole)
        self.save_button.clicked.connect(self.save_to_my_looms)
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        col.addWidget(self.buttons)

        self._load(profile)
        for w in (self.loom_type, self.control, self.shed):
            w.currentIndexChanged.connect(self._on_changed)
        for s in (self.shafts, self.treadles, self.per_pick, self.dobby_bars):
            s.valueChanged.connect(self._on_changed)
        self.width_cm.valueChanged.connect(self._on_changed)
        self.name.textChanged.connect(self._on_changed)
        self._on_changed()

    def _load(self, p: LoomProfile) -> None:
        self.loom_type.setCurrentIndex(self.loom_type.findData(p.loom_type))
        self.control.setCurrentIndex(self.control.findData(p.control_mode))
        self.shed.setCurrentIndex(self.shed.findData(p.shed_type))
        self.shafts.setValue(p.num_shafts)
        self.treadles.setValue(p.num_treadles or max(p.num_shafts + 2, 1))
        self.per_pick.setValue(p.max_treadles_per_pick)
        self.dobby_bars.setValue(p.max_dobby_bars or 0)
        self.width_cm.setValue(p.weaving_width_cm or 0)

    def _on_changed(self) -> None:
        t = self.loom_type.currentData()
        custom = t is LoomType.CUSTOM
        if not custom:
            mode, shed = DEFAULT_MODES[t]
            for box, value in ((self.control, mode), (self.shed, shed)):
                box.blockSignals(True)
                box.setCurrentIndex(box.findData(value))
                box.blockSignals(False)
        self.control.setEnabled(custom)
        self.shed.setEnabled(custom)
        treadle = self.control.currentData() is ControlMode.TREADLE
        self.treadles.setEnabled(treadle)
        self.per_pick.setEnabled(treadle)
        self.dobby_bars.setEnabled(t in (LoomType.DOBBY_MECHANICAL, LoomType.CUSTOM))
        try:
            self.profile()
        except ValueError as exc:
            self.problem.setText(str(exc))
            self.problem.show()
            self.ok.setEnabled(False)
            self.save_button.setEnabled(False)
            return
        self.problem.hide()
        self.ok.setEnabled(True)
        self.save_button.setEnabled(bool(self.name.text().strip()))

    def profile(self) -> LoomProfile:
        """The loom as edited (raises ValueError if it is not a valid loom)."""
        treadle = self.control.currentData() is ControlMode.TREADLE
        bars = self.dobby_bars.value() if self.dobby_bars.isEnabled() else 0
        width = self.width_cm.value()
        p = LoomProfile(
            name=self.name.text().strip(),
            loom_type=self.loom_type.currentData(),
            num_shafts=self.shafts.value(),
            num_treadles=self.treadles.value() if treadle else None,
            control_mode=self.control.currentData(),
            shed_type=self.shed.currentData(),
            max_treadles_per_pick=self.per_pick.value() if treadle else 1,
            max_dobby_bars=bars or None,
            weaving_width_cm=width or None,
            heddles_per_shaft=self.original.heddles_per_shaft
            if self.shafts.value() == self.original.num_shafts
            else None,
        )
        # Still the original preset only while nothing but the name changed.
        same = dataclasses.replace(p, name=self.original.name, preset_id=self.original.preset_id)
        preset_id = self.original.preset_id if same == self.original else None
        return dataclasses.replace(p, preset_id=self._saved_id or preset_id)

    def save_to_my_looms(self) -> Path | None:
        try:
            profile = self.profile()
            path = my_looms.path_for(profile.name, self.looms_dir)
        except ValueError as exc:
            self.problem.setText(str(exc))
            self.problem.show()
            return None
        if path.exists() and not self.ask_replace(profile.name):
            return None
        saved, path = my_looms.save(profile, self.looms_dir)
        self._saved_id = saved.preset_id
        self.saved.emit(path)
        self.save_button.setText(tr("Saved to My Looms"))
        return path

    def ask_replace(self, name: str) -> bool:
        """Replaceable in tests."""
        answer = QMessageBox.question(
            self,
            tr("Replace Loom?"),
            tr("My Looms already has a loom named “{0}”. Replace it?").format(name),
        )
        return answer == QMessageBox.StandardButton.Yes
