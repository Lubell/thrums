"""Shared pieces for dialogs: loom wording and the confirm-before-removal step."""

from __future__ import annotations

from collections.abc import Sequence

from PySide6.QtCore import QCoreApplication
from PySide6.QtWidgets import QMessageBox, QWidget

from thrums.core.loom import LoomProfile, LoomType
from thrums.core.model import ControlMode, ShedType
from thrums.core.validate import Violation


def tr(text: str) -> str:
    return QCoreApplication.translate("Loom", text)


def loom_type_name(t: LoomType) -> str:
    return {
        LoomType.FLOOR_JACK: tr("Jack loom"),
        LoomType.FLOOR_COUNTERBALANCE: tr("Counterbalance loom"),
        LoomType.FLOOR_COUNTERMARCH: tr("Countermarch loom"),
        LoomType.TABLE: tr("Table loom"),
        LoomType.DOBBY_MECHANICAL: tr("Mechanical dobby"),
        LoomType.DOBBY_COMPUTER: tr("Computer dobby"),
        LoomType.CUSTOM: tr("Custom"),
    }[t]


def loom_summary(loom: LoomProfile) -> str:
    """ "Jack loom, 4 shafts, 6 treadles, rising shed"."""
    parts = [loom_type_name(loom.loom_type), tr("{0} shafts").format(loom.num_shafts)]
    if loom.control_mode is ControlMode.TREADLE:
        parts.append(tr("{0} treadles").format(loom.num_treadles))
    else:
        parts.append(tr("liftplan"))
    parts.append(tr("rising shed") if loom.shed_type is ShedType.RISING else tr("sinking shed"))
    return ", ".join(parts)


def _bullets(items: Sequence[str]) -> str:
    return "\n".join(f"• {item}" for item in items)


def confirm_removal(parent: QWidget | None, title: str, items: Sequence[str]) -> bool:
    """Show exactly what will be removed and ask to go ahead (SPEC 14.2)."""
    box = QMessageBox(parent)
    box.setIcon(QMessageBox.Icon.Warning)
    box.setWindowTitle(title)
    box.setText(tr("This removes part of the draft:"))
    box.setInformativeText(_bullets(items) + "\n\n" + tr("You can undo this afterward."))
    remove = box.addButton(tr("Remove and Continue"), QMessageBox.ButtonRole.DestructiveRole)
    box.addButton(QMessageBox.StandardButton.Cancel)
    box.setDefaultButton(QMessageBox.StandardButton.Cancel)
    box.exec()
    return box.clickedButton() is remove


def confirm(parent: QWidget | None, title: str, text: str, ok_text: str) -> bool:
    """Ask before a change that keeps the cloth but rearranges the draft."""
    box = QMessageBox(parent)
    box.setIcon(QMessageBox.Icon.Question)
    box.setWindowTitle(title)
    box.setText(text)
    box.setInformativeText(tr("You can undo this afterward."))
    ok = box.addButton(ok_text, QMessageBox.ButtonRole.AcceptRole)
    box.addButton(QMessageBox.StandardButton.Cancel)
    box.setDefaultButton(ok)
    box.exec()
    return box.clickedButton() is ok


def show_blocked(parent: QWidget | None, title: str, problems: Sequence[Violation]) -> None:
    """Explain why a change cannot be made (nothing was changed)."""
    box = QMessageBox(parent)
    box.setIcon(QMessageBox.Icon.Information)
    box.setWindowTitle(title)
    box.setText(tr("The draft does not fit this loom, so nothing was changed."))
    box.setInformativeText(_bullets([p.message for p in problems]))
    box.exec()


def sentence(text: str) -> str:
    """Capitalize the first letter only ("cotton (Ne)" -> "Cotton (Ne)")."""
    return text[:1].upper() + text[1:]
