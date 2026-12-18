"""The running GUI: windows, settings, theme, recovery, and error handling.

``run(paths)`` is what ``thrums gui`` calls.
"""

from __future__ import annotations

import dataclasses
import logging
import sys
from pathlib import Path

from PySide6.QtCore import QLocale, QObject
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication, QDialog, QMessageBox, QWidget

from thrums.app import recovery
from thrums.app import settings as settings_mod
from thrums.app.document import Document
from thrums.app.logs import setup_logging
from thrums.app.settings import TEXT_SIZES, Settings
from thrums.convention import Convention
from thrums.core.loom import LoomProfile, LoomType, PresetLibrary, load_presets
from thrums.core.model import ControlMode, Draft, ShedType
from thrums.core.validate import ValidationConfig
from thrums.core.yarn import YarnLibrary, load_yarns
from thrums.io import format_for_path
from thrums.io.base import DraftFormatError
from thrums.io.native import EXTENSION as NATIVE_EXTENSION
from thrums.io.native import load_with_notes
from thrums.io.wif import EXTENSION as WIF_EXTENSION
from thrums.io.wif import load_wif
from thrums.paths import user_looms_dir, user_yarns_dir
from thrums.resources import BUILTIN_YARNS, DESKTOP_DIR, LOOM_PRESETS_DIR
from thrums.ui.assets import load_fonts
from thrums.ui.crash import CrashHandler
from thrums.ui.dialogs.new_draft import DEFAULT_LOOM_ID, NewDraftDialog
from thrums.ui.main_window import MainWindow
from thrums.ui.render import DrawdownMode, RenderOptions
from thrums.ui.style import apply_theme
from thrums.ui.theme import THEMES, Theme

log = logging.getLogger(__name__)

DEFAULT_ENDS = 24
DEFAULT_PICKS = 24
APP_ID = "thrums"


def default_draft(library: PresetLibrary | None = None, loom_id: str | None = None) -> Draft:
    """An empty 24 by 24 draft for the window Thrums opens with.

    Uses the loom ``loom_id`` (the last one chosen in New Draft) if the library
    has it, else the generic 4-shaft jack loom.
    """
    library = library or load_presets(LOOM_PRESETS_DIR, user_looms_dir())
    preset = (library.get(loom_id) if loom_id else None) or library.get(DEFAULT_LOOM_ID)
    if preset is not None:
        loom = preset.profile
    else:
        loom = LoomProfile(
            "Jack loom, 4 shafts, 6 treadles",
            LoomType.FLOOR_JACK,
            4,
            6,
            ControlMode.TREADLE,
            ShedType.RISING,
        )
    return Draft.new(loom, DEFAULT_ENDS, DEFAULT_PICKS)


class ThrumsApp(QObject):
    def __init__(self, qapp: QApplication, settings: Settings | None = None) -> None:
        super().__init__()
        self.qapp = qapp
        # Numbers in spin boxes follow the UI language (American English: "9.5"), so
        # they match the numbers in messages whatever the system locale.
        QLocale.setDefault(QLocale(QLocale.Language.English, QLocale.Country.UnitedStates))
        self.settings = settings if settings is not None else settings_mod.load()
        self.windows: list[MainWindow] = []
        self.looms_dir: Path = user_looms_dir()
        self._library: PresetLibrary | None = None
        self.yarns_dir: Path = user_yarns_dir()
        self._yarns: YarnLibrary | None = None
        self.crash = CrashHandler(self.write_all_recovery, self.quit_after_crash, self._active)
        load_fonts()
        apply_theme(qapp, self.theme, self.settings.text_scale)
        icon_path = DESKTOP_DIR / "thrums.svg"
        if icon_path.is_file():
            qapp.setWindowIcon(QIcon(str(icon_path)))

    # ------------------------------------------------------------ settings

    @property
    def theme(self) -> Theme:
        return THEMES.get(self.settings.theme, THEMES["light"])

    def render_options(self) -> RenderOptions:
        s = self.settings
        return RenderOptions(
            convention=s.convention,
            cell=float(s.cell),
            strong_every=s.strong_every,
            drawdown=DrawdownMode(s.drawdown),
            grain=s.grain,
        )

    def save_settings(self) -> None:
        try:
            settings_mod.save(self.settings)
        except OSError as exc:
            log.warning("could not save settings: %s", exc)

    def _update_views(self) -> None:
        options = self.render_options()
        for w in self.windows:
            w.canvas.set_options(options)
            w._sync_view_actions()
        self.save_settings()

    def set_theme(self, name: str) -> None:
        self.settings.theme = name if name in THEMES else "light"
        apply_theme(self.qapp, self.theme, self.settings.text_scale)
        for w in self.windows:
            w.apply_theme(self.theme)
        self.save_settings()

    def set_text_size(self, name: str) -> None:
        """View > Text Size: every window's menus, sidebar, dialogs, status bar and
        shortcuts sheet. The draft's zoom is separate."""
        self.settings.text_size = name if name in TEXT_SIZES else "normal"
        apply_theme(self.qapp, self.theme, self.settings.text_scale)
        for w in self.windows:
            w.apply_theme(self.theme)
        self.save_settings()

    def set_convention(self, convention: Convention) -> None:
        self.settings.convention = convention
        self._update_views()

    def set_drawdown(self, mode: DrawdownMode) -> None:
        self.settings.drawdown = mode.value
        self._update_views()

    def toggle_grain(self) -> None:
        self.settings.grain = not self.settings.grain
        self._update_views()

    def toggle_sidebar(self) -> None:
        self.settings.sidebar = not self.settings.sidebar
        for w in self.windows:
            w.sidebar.setVisible(self.settings.sidebar)
        self._update_views()

    def add_recent(self, path: Path) -> None:
        self.settings.add_recent(path.resolve())
        self.save_settings()

    def clear_recent(self) -> None:
        self.settings = dataclasses.replace(self.settings, recent=[])
        self.save_settings()

    # ------------------------------------------------------------ windows

    def _active(self) -> QWidget | None:
        active = self.qapp.activeWindow()
        return active if active is not None else (self.windows[-1] if self.windows else None)

    def new_window(self, document: Document, recovery_id: str | None = None) -> MainWindow:
        document.set_config(self.validation_config())
        window = MainWindow(self, document, recovery_id)
        self.windows.append(window)
        window.show()
        return window

    def new_draft(self, draft: Draft | None = None) -> MainWindow:
        if draft is None:
            draft = default_draft(self.library, self.settings.last_loom)
        return self.new_window(Document(draft))

    def make_new_draft_dialog(self, parent: QWidget | None = None) -> NewDraftDialog:
        dialog = NewDraftDialog(
            self.library, self.settings.last_loom, parent, looms_dir=self.looms_dir
        )
        dialog.looms_saved.connect(lambda _path: self.reload_library())
        return dialog

    def ask_new_draft(self, parent: MainWindow | None = None) -> MainWindow | None:
        """The New Draft dialog; opens the draft in a new window."""
        dialog = self.make_new_draft_dialog(parent)
        accepted = (
            parent.run_dialog(dialog)
            if parent is not None
            else dialog.exec() == QDialog.DialogCode.Accepted
        )
        if not accepted:
            return None
        return self.create_from_dialog(dialog)

    def create_from_dialog(self, dialog: NewDraftDialog) -> MainWindow:
        preset_id = dialog.preset_id()
        if preset_id is not None and preset_id != self.settings.last_loom:
            self.settings.last_loom = preset_id
            self.save_settings()
        return self.new_draft(dialog.draft())

    # ------------------------------------------------------------ looms

    @property
    def library(self) -> PresetLibrary:
        """Loom presets: built-in, then the user's (loaded once, see ``reload_library``)."""
        if self._library is None:
            self._library = load_presets(LOOM_PRESETS_DIR, self.looms_dir)
            for warning in self._library.warnings:
                log.warning("%s", warning)
        return self._library

    def reload_library(self) -> None:
        """Re-read presets (after a loom is saved to My Looms)."""
        self._library = None

    # ------------------------------------------------------------ yarns and units

    @property
    def yarns(self) -> YarnLibrary:
        """The yarn library: built-in, then the user's (see ``reload_yarns``)."""
        if self._yarns is None:
            self._yarns = load_yarns(BUILTIN_YARNS, self.yarns_dir)
            for warning in self._yarns.warnings:
                log.warning("%s", warning)
        return self._yarns

    def reload_yarns(self) -> None:
        """Re-read the yarn library (after a yarn is saved to My Yarns)."""
        self._yarns = None

    @property
    def imperial(self) -> bool:
        return self.settings.units == "imperial"

    def set_units(self, units: str) -> None:
        self.settings.units = units
        for w in self.windows:
            w.refresh_units()
        self.save_settings()

    def set_float_check(self, limit: int | None, wrap: bool) -> None:
        """The longest-float limit (None: off) and wraparound, for every window."""
        self.settings.float_limit = limit
        self.settings.float_wrap = wrap
        for w in self.windows:
            w.document.set_config(self.validation_config())
            w.refresh_analysis()
            w.refresh_warnings()
        self.save_settings()

    def validation_config(self) -> ValidationConfig:
        return ValidationConfig(
            sett_margin=self.settings.sett_margin,
            float_limit=self.settings.float_limit,
            float_wrap=self.settings.float_wrap,
        )

    def toggle_warnings(self) -> None:
        self.settings.show_warnings = not self.settings.show_warnings
        for w in self.windows:
            w.refresh_warnings()
            w._sync_view_actions()
        self.save_settings()

    def window_closed(self, window: MainWindow) -> None:
        if window in self.windows:
            self.windows.remove(window)

    def open_path(self, path: Path, from_window: MainWindow | None = None) -> MainWindow | None:
        """Open a draft file; a clear message (never a traceback) if it cannot be read."""
        path = Path(path)
        for w in self.windows:
            if w.document.path is not None and _same_file(w.document.path, path):
                w.raise_()
                w.activateWindow()
                return w
        notes: list[str] = []
        imported = path.suffix.lower() == WIF_EXTENSION
        try:
            if imported:
                draft, notes = load_wif(path)
            elif path.suffix.lower() == NATIVE_EXTENSION:
                draft, notes = load_with_notes(path)
            else:
                draft = format_for_path(path).load(path)
        except (DraftFormatError, OSError) as exc:
            log.warning("could not open %s: %s", path, exc)
            self.show_warning(
                self.tr("Could Not Open"),
                str(exc)
                if isinstance(exc, DraftFormatError)
                else self.tr("Thrums could not open {0}: {1}").format(path, exc.strerror or exc),
                from_window or self._active(),
            )
            return None
        # A WIF file opens as a new, unsaved draft: Save asks for a .thrums name, so the
        # WIF file is never overwritten with less than Thrums knows (DECISIONS 2026-12-10).
        document = Document(draft, None if imported else path)
        if imported:
            if not draft.meta.title:
                draft.meta.title = path.stem
            document.mark_unsaved()
        if from_window is not None and from_window.is_pristine:
            window = from_window
            window.close_without_prompt()
            window = self.new_window(document)
        else:
            window = self.new_window(document)
        self.add_recent(path)
        if imported:
            text = self.tr("Opened {0} as a new draft. Save it to keep it as a Thrums draft.")
            text = text.format(path.name)
            if notes:
                text += "\n\n" + "\n\n".join(notes)
            window.statusBar().showMessage(text.split("\n")[0], 8000)
            if notes:
                window.show_notes(self.tr("Opened WIF File"), text)
        elif notes:
            window.show_notes(self.tr("Opened Draft"), "\n\n".join(notes))
        return window

    def quit(self) -> None:
        for w in list(self.windows):
            if not w.close():
                return  # the user chose Cancel
        self.qapp.quit()

    # ------------------------------------------------------------ recovery and errors

    def write_all_recovery(self) -> list[str]:
        saved = []
        for w in self.windows:
            if w.document.dirty:
                w._changes_since_autosave = True
                path = w.autosave()
                if path is not None:
                    saved.append(str(path))
        return saved

    def quit_after_crash(self) -> None:
        for w in list(self.windows):
            w.close_without_prompt()
        self.qapp.exit(1)

    def offer_recovery(self) -> list[MainWindow]:
        """At startup: offer drafts left by a session that ended without saving."""
        entries = recovery.pending()
        if not entries:
            return []
        choice = self.ask_recovery(entries)
        if choice == "discard":
            for e in entries:
                recovery.remove(e.id)
            return []
        if choice != "restore":
            return []
        opened = []
        for e in entries:
            try:
                draft = recovery.load(e)
            except (DraftFormatError, OSError) as exc:
                log.warning("could not restore %s: %s", e.draft_path, exc)
                self.show_warning(
                    self.tr("Could Not Restore"),
                    self.tr(
                        "The saved copy of {0} is damaged and could not be opened. It has "
                        "been kept, in case it can be rescued, at:\n{1}"
                    ).format(e.display_name, e.draft_path),
                )
                continue
            recovery.claim(e)
            document = Document(draft, e.original)
            document.mark_unsaved()
            opened.append(self.new_window(document, recovery_id=e.id))
        return opened

    def show_warning(self, title: str, text: str, parent: QWidget | None = None) -> None:
        """A warning, over ``parent`` if given. Replaced in tests."""
        QMessageBox.warning(parent, title, text)

    def ask_recovery(self, entries: list[recovery.RecoveryEntry]) -> str:
        """'restore', 'discard', or 'keep'. Replaced in tests."""
        box = QMessageBox()
        box.setIcon(QMessageBox.Icon.Question)
        box.setWindowTitle(self.tr("Recover Unsaved Work"))
        names = "\n".join(f"  {e.display_name}" for e in entries)
        box.setText(self.tr("Thrums closed without saving these drafts:\n{0}").format(names))
        box.setInformativeText(self.tr("Restore them now, discard them, or keep them for later?"))
        restore = box.addButton(self.tr("Restore"), QMessageBox.ButtonRole.AcceptRole)
        discard = box.addButton(self.tr("Discard"), QMessageBox.ButtonRole.DestructiveRole)
        box.addButton(self.tr("Keep for Later"), QMessageBox.ButtonRole.RejectRole)
        box.setDefaultButton(restore)
        box.exec()
        clicked = box.clickedButton()
        if clicked is restore:
            return "restore"
        if clicked is discard:
            return "discard"
        return "keep"


def _same_file(a: Path, b: Path) -> bool:
    try:
        return a.resolve() == b.resolve()
    except OSError:
        return False


def run(paths: list[Path]) -> int:
    """Start the GUI with ``paths`` open. Returns the exit status."""
    log_file = setup_logging()
    log.info("starting Thrums; log at %s", log_file)
    qapp = QApplication.instance()
    if not isinstance(qapp, QApplication):
        qapp = QApplication(sys.argv[:1])
    qapp.setApplicationName("Thrums")
    qapp.setOrganizationName("Thrums")
    qapp.setDesktopFileName(APP_ID)
    app = ThrumsApp(qapp)
    app.crash.install()
    try:
        app.offer_recovery()
        for path in paths:
            app.open_path(path)
        if not app.windows:
            app.new_draft()
        return qapp.exec()
    finally:
        app.crash.uninstall()
