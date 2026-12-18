"""The main window: canvas, tool rail, sidebar, menus, status bar (SPEC section 10).

One window per draft. Saving, closing, and autosave follow SPEC 14.2: atomic
saves with a backup, a prompt before losing changes, and a recovery copy of
unsaved work every 60 seconds.
"""

from __future__ import annotations

import dataclasses
import logging
from collections.abc import Callable
from functools import partial
from pathlib import Path
from typing import TYPE_CHECKING

from PySide6.QtCore import QCoreApplication, QSize, Qt, QTimer, QUrl
from PySide6.QtGui import (
    QAction,
    QActionGroup,
    QCloseEvent,
    QCursor,
    QDesktopServices,
    QIcon,
    QKeySequence,
    QPageSize,
    QPixmap,
    QResizeEvent,
)
from PySide6.QtPrintSupport import QPrintDialog, QPrinter
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QDialog,
    QFileDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from thrums.app import recovery, yarn_sources
from thrums.app.commands import (
    AddYarn,
    ChangeLoom,
    Command,
    DeleteThreads,
    EditMeta,
    EditPalette,
    FillThreads,
    FlipShed,
    InsertThreads,
    InvertTieup,
    LinkPaletteYarn,
    PointThreads,
    Region,
    RemovePaletteColor,
    RemoveYarn,
    RepeatThreads,
    ResizeDraft,
    ReverseThreads,
    SetPpcm,
    SetQuantityPlan,
    SetSett,
    SetStructure,
    SetWarpColor,
    SetWeftColor,
    StartDrawing,
    StopDrawing,
    TreadleAsDrawnIn,
)
from thrums.app.document import Document
from thrums.app.highlights import Highlight, highlights
from thrums.app.settings import DEFAULT_CELL
from thrums.app.yarn_sources import YarnSource
from thrums.cards import loom_cards
from thrums.convention import AMERICAN, EUROPEAN, Convention, ConventionName
from thrums.core import transforms
from thrums.core.blocks import BlockError, BlockStructure, expand
from thrums.core.colors import repeat_to
from thrums.core.convert import ChangePlan, plan_loom_change, plan_resize
from thrums.core.drawcloth import grids_change_on_start, misfit
from thrums.core.fabric import cover_text, thread_cover
from thrums.core.loom import LoomProfile
from thrums.core.model import Color, ControlMode, PaletteEntry, QuantityPlan, ShedType
from thrums.core.sett import Structure
from thrums.core.transforms import (
    Axis,
    Span,
    plan_delete,
    plan_fill,
    plan_treadle_as_drawn_in,
)
from thrums.core.validate import Violation
from thrums.core.yarn import Yarn, YarnLibrary
from thrums.io import format_for_path
from thrums.io.base import DraftFormatError, SaveRefusedError
from thrums.io.native import EXTENSION, atomic_write_bytes
from thrums.io.wif import EXTENSION as WIF_EXTENSION
from thrums.io.wif import save_wif, wif_path
from thrums.textview import describe_loom
from thrums.ui.assets import icon_image
from thrums.ui.canvas import DraftCanvas, Tool
from thrums.ui.cards_pdf import POINTS, cards_pdf_bytes, paint_cards
from thrums.ui.dialogs import common as dialogs
from thrums.ui.dialogs.blocks import BlocksDialog
from thrums.ui.dialogs.colors import ColorDialog, ReplaceColorDialog, SequenceDialog
from thrums.ui.dialogs.export_image import ExportImageDialog
from thrums.ui.dialogs.loom_browser import ChooseLoomDialog
from thrums.ui.dialogs.loom_editor import LoomEditor
from thrums.ui.dialogs.resize import ResizeDialog
from thrums.ui.dialogs.saved import SavedDialog
from thrums.ui.dialogs.transform import Kind, TransformDialog
from thrums.ui.dialogs.yarn_browser import YarnBrowser
from thrums.ui.dialogs.yarn_editor import YarnEditor
from thrums.ui.dialogs.yarn_lookup import YarnLookup
from thrums.ui.export import (
    ExportError,
    ExportSettings,
    ImageFormat,
    Paper,
    export_image,
    with_extension,
)
from thrums.ui.mail import open_mail
from thrums.ui.overlay import ShortcutsOverlay, canvas_keys, key_text
from thrums.ui.panels.analysis import AnalysisPanel
from thrums.ui.panels.cloth import ClothPanel
from thrums.ui.panels.palette import PalettePanel, color_name
from thrums.ui.panels.quantities import QuantitiesPanel
from thrums.ui.panels.warnings import WarningsPanel
from thrums.ui.panels.yarns import YarnsPanel
from thrums.ui.render import DrawdownMode
from thrums.ui.style import button_row
from thrums.ui.theme import Theme
from thrums.ui.widgets import WrappedLabel

if TYPE_CHECKING:
    from thrums.ui.application import ThrumsApp

log = logging.getLogger(__name__)


WARNINGS_DELAY_MS = 150
SIDEBAR_WIDTH = 290  # at Normal text size; it grows with View > Text Size
USER_GUIDE_URL = "https://lubell.github.io/thrums/"  # docs/user/, published (DECISIONS 2026-12-15)


def command_label(label: str) -> str:
    """A command's label as shown in the Edit menu (translatable)."""
    return QCoreApplication.translate("Command", label)


class MainWindow(QMainWindow):
    def __init__(self, app: ThrumsApp, document: Document, recovery_id: str | None = None) -> None:
        super().__init__()
        self.app = app
        self.document = document
        self.recovery_id = recovery_id or recovery.new_id()
        self._changes_since_autosave = recovery_id is not None
        self._closing_without_prompt = False
        self.saved_dialog: SavedDialog | None = None
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.resize(1280, 820)

        self.canvas = DraftCanvas(document, app.theme, app.render_options(), self)
        self.canvas.set_zoom(app.settings.cell)
        self.canvas.hover_changed.connect(self._on_hover)
        self.canvas.message.connect(lambda text: self.statusBar().showMessage(text, 6000))
        self.canvas.zoom_changed.connect(self._on_zoom)
        self.canvas.color_picked.connect(self._on_color_picked)
        self.canvas.delete_selection_requested.connect(self.delete_selection)
        self.canvas.selection_changed.connect(self._on_selection_changed)

        self.actions_by_name: dict[str, QAction] = {}
        self._build_menus()
        self.rail = self._build_rail()
        self.sidebar = Sidebar(self)
        central = QWidget(self)
        row = QHBoxLayout(central)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(0)
        row.addWidget(self.rail)
        row.addWidget(self.canvas, 1)
        row.addWidget(self.sidebar)
        self.setCentralWidget(central)
        self.sidebar.setVisible(app.settings.sidebar)

        self.position_label = QLabel()
        self.loom_label = QLabel()
        self.size_label = QLabel()
        self.zoom_label = QLabel()
        self.statusBar().addWidget(self.position_label, 1)
        for label in (self.loom_label, self.size_label, self.zoom_label):
            self.statusBar().addPermanentWidget(label)
        self.statusBar().setSizeGripEnabled(False)

        self.overlay = ShortcutsOverlay(self, app.theme)
        self._on_zoom(int(self.canvas.cell))

        self._unsubscribe = document.on_changed(self._on_document_changed)
        self.autosave_timer = QTimer(self)
        self.autosave_timer.setInterval(recovery.AUTOSAVE_INTERVAL_S * 1000)
        self.autosave_timer.timeout.connect(self.autosave)
        self.autosave_timer.start()
        # Warnings are recomputed shortly after edits stop, keeping each edit fast.
        self.warnings_timer = QTimer(self)
        self.warnings_timer.setSingleShot(True)
        self.warnings_timer.setInterval(WARNINGS_DELAY_MS)
        self.warnings_timer.timeout.connect(self.refresh_warnings)

        self.apply_theme(app.theme)
        self._refresh_all()
        self.refresh_warnings()
        self.canvas.setFocus()

    # ------------------------------------------------------------ building

    def _action(
        self,
        name: str,
        text: str,
        slot: Callable[[], object],
        shortcut: QKeySequence | QKeySequence.StandardKey | str | None = None,
        *,
        menu: QMenu | None = None,
        checkable: bool = False,
        extra: list[QKeySequence | str] | None = None,
    ) -> QAction:
        action = QAction(text, self)
        if shortcut is not None:
            keys = [QKeySequence(shortcut)] + [QKeySequence(k) for k in extra or []]
            action.setShortcuts(keys)
        action.setCheckable(checkable)
        action.triggered.connect(lambda _checked=False: slot())
        if menu is not None:
            menu.addAction(action)
        self.addAction(action)  # shortcuts work even when the menu bar is hidden
        self.actions_by_name[name] = action
        return action

    def _build_menus(self) -> None:
        bar = self.menuBar()
        file = bar.addMenu(self.tr("&File"))
        self._action(
            "new",
            self.tr("&New Draft"),
            lambda: self.app.ask_new_draft(self),
            QKeySequence.StandardKey.New,
            menu=file,
        )
        self._action(
            "open", self.tr("&Open..."), self.open_dialog, QKeySequence.StandardKey.Open, menu=file
        )
        self.recent_menu = file.addMenu(self.tr("Open &Recent"))
        self.recent_menu.aboutToShow.connect(self._fill_recent)
        file.addSeparator()
        self._action("save", self.tr("&Save"), self.save, QKeySequence.StandardKey.Save, menu=file)
        self._action("save_as", self.tr("Save &As..."), self.save_as, "Ctrl+Shift+S", menu=file)
        self._action("export_wif", self.tr("&Export WIF..."), self.export_wif, None, menu=file)
        self._action(
            "export_image", self.tr("Export &Image..."), self.ask_export_image, None, menu=file
        )
        self._action(
            "export_cards", self.tr("Export Loom &Cards..."), self.export_cards, None, menu=file
        )
        self._action(
            "print_cards",
            self.tr("&Print Loom Cards..."),
            self.print_cards,
            QKeySequence.StandardKey.Print,
            menu=file,
        )
        file.addSeparator()
        self._action("close", self.tr("Close &Window"), self.close, "Ctrl+W", menu=file)
        self._action("quit", self.tr("&Quit"), self.app.quit, "Ctrl+Q", menu=file)

        edit = bar.addMenu(self.tr("&Edit"))
        self._action(
            "undo", self.tr("&Undo"), self.document.undo, QKeySequence.StandardKey.Undo, menu=edit
        )
        self._action(
            "redo",
            self.tr("&Redo"),
            self.document.redo,
            "Ctrl+Shift+Z",
            menu=edit,
            extra=["Ctrl+Y"],
        )

        draft_menu = bar.addMenu(self.tr("&Draft"))
        self._action(
            "change_loom",
            self.tr("Change &Loom..."),
            self.ask_change_loom,
            "Ctrl+L",
            menu=draft_menu,
        )
        self._action(
            "edit_loom",
            self.tr("&Edit Loom..."),
            self.ask_edit_loom,
            "Ctrl+Shift+L",
            menu=draft_menu,
        )
        self._action("flip_shed", self.tr("&Flip Shed"), self.flip_shed, None, menu=draft_menu)
        self._action(
            "resize", self.tr("&Resize Draft..."), self.ask_resize, "Ctrl+R", menu=draft_menu
        )
        draft_menu.addSeparator()
        self._action(
            "draw_cloth",
            self.tr("Dra&w Cloth"),
            self.start_drawing,
            "Ctrl+Shift+D",
            menu=draft_menu,
        )
        self._action(
            "edit_threads",
            self.tr("Edit &Threads"),
            self.stop_drawing,
            "Ctrl+Shift+T",
            menu=draft_menu,
        )
        self._action(
            "substitute_blocks",
            self.tr("Substitute &Blocks..."),
            self.ask_substitute_blocks,
            menu=draft_menu,
        )
        draft_menu.addSeparator()
        self._action(
            "color_sequence",
            self.tr("Color &Sequence..."),
            self.ask_color_sequence,
            "Ctrl+Shift+E",
            menu=draft_menu,
        )
        self._action(
            "weft_as_warp",
            self.tr("Weft Colors &as Warp"),
            self.weft_colors_as_warp,
            "Ctrl+Shift+Y",
            menu=draft_menu,
        )

        transform = bar.addMenu(self.tr("&Transform"))
        for name, text, kind, key in (
            ("insert_threads", self.tr("&Insert Ends or Picks..."), Kind.INSERT, "Ctrl+Shift+I"),
            ("delete_threads", self.tr("&Delete Ends or Picks..."), Kind.DELETE, None),
            ("repeat_threads", self.tr("&Repeat..."), Kind.REPEAT, None),
            ("fill_threads", self.tr("&Fill to Edge..."), Kind.FILL, None),
            ("point_threads", self.tr("&Point..."), Kind.POINT, None),
            ("reverse_threads", self.tr("Re&verse..."), Kind.REVERSE, None),
        ):
            self._action(name, text, partial(self.ask_transform, kind), key, menu=transform)
        transform.addSeparator()
        self._action("invert_tieup", self.tr("I&nvert Tie-up"), self.invert_tieup, menu=transform)
        self._action(
            "treadle_as_drawn_in",
            self.tr("&Treadle as Drawn In"),
            self.treadle_as_drawn_in,
            menu=transform,
        )

        tools = bar.addMenu(self.tr("T&ools"))
        group = QActionGroup(self)
        for name, text, key, tool in (
            ("tool_draw", self.tr("&Draw"), "D", Tool.DRAW),
            ("tool_erase", self.tr("&Erase"), "E", Tool.ERASE),
            ("tool_pick", self.tr("&Pick Color"), "I", Tool.PICK),
            ("tool_select", self.tr("&Select"), "S", Tool.SELECT),
        ):
            action = self._action(
                name, text, partial(self.set_tool, tool), key, menu=tools, checkable=True
            )
            group.addAction(action)
        self.actions_by_name["tool_draw"].setChecked(True)
        tools.addSeparator()
        self._action(
            "next_color", self.tr("&Next Color"), partial(self.step_color, 1), "]", menu=tools
        )
        self._action(
            "previous_color",
            self.tr("Pre&vious Color"),
            partial(self.step_color, -1),
            "[",
            menu=tools,
        )

        view = bar.addMenu(self.tr("&View"))
        self._action(
            "zoom_in",
            self.tr("Zoom &In"),
            self.canvas.zoom_in,
            QKeySequence.StandardKey.ZoomIn,
            menu=view,
            extra=["Ctrl+="],
        )
        self._action(
            "zoom_out",
            self.tr("Zoom &Out"),
            self.canvas.zoom_out,
            QKeySequence.StandardKey.ZoomOut,
            menu=view,
        )
        self._action(
            "zoom_reset",
            self.tr("&Actual Size"),
            lambda: self.canvas.set_zoom(DEFAULT_CELL, animate=True),
            "Ctrl+0",
            menu=view,
        )
        self._action(
            "zoom_fit",
            self.tr("&Fit Draft in Window"),
            self.canvas.zoom_to_fit,
            "Ctrl+9",
            menu=view,
        )
        view.addSeparator()

        layout_menu = view.addMenu(self.tr("Drafting &Layout"))
        presets = QActionGroup(self)
        for name, text, conv in (
            ("layout_american", self.tr("&American"), AMERICAN),
            ("layout_european", self.tr("&European"), EUROPEAN),
        ):
            action = self._action(
                name,
                text,
                partial(self.app.set_convention, conv),
                menu=layout_menu,
                checkable=True,
            )
            presets.addAction(action)
        custom = self._action(
            "layout_custom", self.tr("&Custom"), lambda: None, menu=layout_menu, checkable=True
        )
        custom.setEnabled(False)
        presets.addAction(custom)
        layout_menu.addSeparator()
        for name, text in (
            ("threading_below", self.tr("Threading &Below the Drawdown")),
            ("end1_left", self.tr("End 1 on the &Left")),
            ("picks_bottom_up", self.tr("Treadling Read Bottom &Up")),
            ("filled_sinks", self.tr("Filled Cell Means the Shaft &Sinks")),
        ):
            self._action(
                name, text, partial(self._toggle_layout, name), menu=layout_menu, checkable=True
            )

        drawdown_menu = view.addMenu(self.tr("&Drawdown"))
        modes = QActionGroup(self)
        for name, text, mode in (
            ("drawdown_ink", self.tr("&Black and White Drawdown"), DrawdownMode.INK),
            ("drawdown_color", self.tr("&Color Drawdown"), DrawdownMode.COLOR),
            ("drawdown_thread", self.tr("&Thread Drawdown"), DrawdownMode.THREAD),
            ("drawdown_fabric", self.tr("&Fabric Simulation"), DrawdownMode.FABRIC),
        ):
            action = self._action(
                name,
                text,
                partial(self.set_drawdown, mode),
                menu=drawdown_menu,
                checkable=True,
            )
            modes.addAction(action)
        self.actions_by_name["drawdown_color"].setShortcut(QKeySequence("Ctrl+K"))
        self.actions_by_name["drawdown_thread"].setShortcut(QKeySequence("Ctrl+Shift+K"))
        self.actions_by_name["drawdown_fabric"].setShortcut(QKeySequence("Ctrl+Alt+K"))

        units_menu = view.addMenu(self.tr("&Units"))
        units = QActionGroup(self)
        for name, text, key in (
            ("units_metric", self.tr("&Metric"), "metric"),
            ("units_imperial", self.tr("&Imperial"), "imperial"),
        ):
            action = self._action(
                name, text, partial(self.app.set_units, key), menu=units_menu, checkable=True
            )
            units.addAction(action)

        text_menu = view.addMenu(self.tr("Te&xt Size"))
        sizes = QActionGroup(self)
        for name, text, key in (
            ("text_normal", self.tr("&Normal"), "normal"),
            ("text_large", self.tr("&Large"), "large"),
            ("text_larger", self.tr("La&rger"), "larger"),
        ):
            action = self._action(
                name, text, partial(self.app.set_text_size, key), menu=text_menu, checkable=True
            )
            sizes.addAction(action)

        theme_menu = view.addMenu(self.tr("&Theme"))
        themes = QActionGroup(self)
        for name, text, key in (
            ("theme_light", self.tr("&Light"), "light"),
            ("theme_dark", self.tr("&Evening"), "dark"),
        ):
            action = self._action(
                name, text, partial(self.app.set_theme, key), menu=theme_menu, checkable=True
            )
            themes.addAction(action)
        self._action(
            "grain", self.tr("&Paper Texture"), self.app.toggle_grain, menu=view, checkable=True
        )
        self._action(
            "show_warnings",
            self.tr("Show &Warnings"),
            self.app.toggle_warnings,
            "Ctrl+Shift+W",
            menu=view,
            checkable=True,
        )
        self._action(
            "sidebar",
            self.tr("&Sidebar"),
            self.app.toggle_sidebar,
            "Ctrl+B",
            menu=view,
            checkable=True,
        )

        help_menu = bar.addMenu(self.tr("&Help"))
        self._action(
            "shortcuts",
            self.tr("&Keyboard Shortcuts"),
            self.show_shortcuts,
            "?",
            menu=help_menu,
            extra=["F1"],
        )
        self._action("user_guide", self.tr("&User Guide"), self.open_user_guide, menu=help_menu)
        self._action(
            "send_feedback", self.tr("Send &Feedback..."), self.send_feedback, menu=help_menu
        )
        self._action("about", self.tr("&About Thrums"), self.show_about, menu=help_menu)

    def _build_rail(self) -> QWidget:
        rail = QWidget(self)
        rail.setObjectName("ToolRail")
        rail.setFixedWidth(64)
        col = QVBoxLayout(rail)
        col.setContentsMargins(0, 12, 0, 12)
        col.setSpacing(2)
        self.tool_buttons: dict[Tool, QToolButton] = {}
        group = QButtonGroup(rail)
        group.setExclusive(True)
        for tool, icon, tip in (
            (Tool.DRAW, "pencil-simple", self.tr("Draw (D)")),
            (Tool.ERASE, "eraser", self.tr("Erase (E)")),
            (Tool.PICK, "eyedropper", self.tr("Pick color (I)")),
            (Tool.SELECT, "selection", self.tr("Select ends or picks (S)")),
        ):
            button = QToolButton(rail)
            button.setCheckable(True)
            button.setToolTip(tip)
            button.setAccessibleName(tip)
            button.setIconSize(QSize(26, 26))
            button.setProperty("icon_name", icon)
            button.clicked.connect(partial(_call, partial(self.set_tool, tool)))
            group.addButton(button)
            col.addWidget(button, 0, Qt.AlignmentFlag.AlignHCenter)
            self.tool_buttons[tool] = button
        self.tool_buttons[Tool.DRAW].setChecked(True)
        col.addStretch(1)
        for icon, tip, slot in (
            ("arrow-counter-clockwise", self.tr("Undo"), self.document.undo),
            ("arrow-clockwise", self.tr("Redo"), self.document.redo),
            ("question", self.tr("Keyboard shortcuts (?)"), self.show_shortcuts),
        ):
            button = QToolButton(rail)
            button.setToolTip(tip)
            button.setAccessibleName(tip)
            button.setIconSize(QSize(22, 22))
            button.setProperty("icon_name", icon)
            button.clicked.connect(partial(_call, slot))
            col.addWidget(button, 0, Qt.AlignmentFlag.AlignHCenter)
            if icon.startswith("arrow"):
                self.tool_buttons_undo = [*getattr(self, "tool_buttons_undo", []), button]
        return rail

    # ------------------------------------------------------------ appearance

    def apply_theme(self, theme: Theme) -> None:
        self.canvas.text_scale = self.app.settings.text_scale
        self.canvas.set_theme(theme)
        self.overlay.theme = theme
        self.overlay.scale = self.app.settings.text_scale
        self.sidebar.setFixedWidth(round(SIDEBAR_WIDTH * self.app.settings.text_scale))
        dpr = self.devicePixelRatioF()
        for button in self.rail.findChildren(QToolButton):
            name = button.property("icon_name")
            size = button.iconSize().width()
            icon = QIcon()
            icon.addPixmap(
                QPixmap.fromImage(icon_image(name, theme.colors.ink_soft, size, dpr)),
                QIcon.Mode.Normal,
                QIcon.State.Off,
            )
            icon.addPixmap(
                QPixmap.fromImage(icon_image(name, theme.colors.accent, size, dpr)),
                QIcon.Mode.Normal,
                QIcon.State.On,
            )
            icon.addPixmap(
                QPixmap.fromImage(icon_image(name, theme.colors.rule_strong, size, dpr)),
                QIcon.Mode.Disabled,
                QIcon.State.Off,
            )
            button.setIcon(icon)
        self.sidebar.refresh()
        self.sidebar.warnings.set_theme(theme)
        self.sidebar.palette_panel.set_theme(theme)
        self.sidebar.yarns_panel.set_theme(theme)
        self._sync_view_actions()

    def _sync_view_actions(self) -> None:
        s = self.app.settings
        a = self.actions_by_name
        conv = s.convention
        a["layout_american"].setChecked(conv.name is ConventionName.AMERICAN)
        a["layout_european"].setChecked(conv.name is ConventionName.EUROPEAN)
        a["layout_custom"].setChecked(conv.name is ConventionName.CUSTOM)
        a["threading_below"].setChecked(not conv.threading_above)
        a["end1_left"].setChecked(not conv.end1_right)
        a["picks_bottom_up"].setChecked(not conv.picks_top_down)
        a["filled_sinks"].setChecked(conv.filled_means is ShedType.SINKING)
        a["drawdown_ink"].setChecked(s.drawdown == DrawdownMode.INK.value)
        a["drawdown_color"].setChecked(s.drawdown == DrawdownMode.COLOR.value)
        a["drawdown_thread"].setChecked(s.drawdown == DrawdownMode.THREAD.value)
        a["drawdown_fabric"].setChecked(s.drawdown == DrawdownMode.FABRIC.value)
        a["units_metric"].setChecked(s.units == "metric")
        a["units_imperial"].setChecked(s.units == "imperial")
        a["theme_light"].setChecked(s.theme == "light")
        a["theme_dark"].setChecked(s.theme == "dark")
        a["text_normal"].setChecked(s.text_size == "normal")
        a["text_large"].setChecked(s.text_size == "large")
        a["text_larger"].setChecked(s.text_size == "larger")
        a["grain"].setChecked(s.grain)
        a["show_warnings"].setChecked(s.show_warnings)
        a["sidebar"].setChecked(s.sidebar)

    def _toggle_layout(self, name: str) -> None:
        c = self.app.settings.convention
        checked = self.actions_by_name[name].isChecked()
        changes: dict[str, Convention] = {
            "threading_below": Convention(
                not checked, c.end1_right, c.picks_top_down, c.filled_means
            ),
            "end1_left": Convention(
                c.threading_above, not checked, c.picks_top_down, c.filled_means
            ),
            "picks_bottom_up": Convention(
                c.threading_above, c.end1_right, not checked, c.filled_means
            ),
            "filled_sinks": Convention(
                c.threading_above,
                c.end1_right,
                c.picks_top_down,
                ShedType.SINKING if checked else ShedType.RISING,
            ),
        }
        self.app.set_convention(changes[name])

    def set_tool(self, tool: Tool) -> None:
        self.canvas.tool = tool
        if tool is not Tool.SELECT:
            self.canvas.set_selection(None)  # no stale band over the grid while drawing
        self.canvas.show_color_tip(self.canvas.hover_cell)  # the eyedropper names colors
        self.tool_buttons[tool].setChecked(True)
        self.actions_by_name[f"tool_{tool.value}"].setChecked(True)

    # ------------------------------------------------------------ document state

    def _on_document_changed(self, regions: frozenset[Region]) -> None:
        self._changes_since_autosave = True
        self._refresh_all()
        self.warnings_timer.start()

    def refresh_warnings(self) -> None:
        """Recompute soft warnings: the panel and the canvas highlights."""
        self.warnings_timer.stop()
        doc = self.document
        violations = doc.violations()
        self.sidebar.set_warnings(violations)
        shown = self.app.settings.show_warnings
        self.canvas.set_highlights(highlights(doc.draft, violations) if shown else [])

    def reveal_violation(self, v: Violation) -> None:
        loc = v.location
        if loc.quadrant is None:
            self.statusBar().showMessage(v.message, 6000)
            return
        if not self.canvas.reveal(Highlight(loc.quadrant, loc.rows, loc.cols, v.rule)):
            self.statusBar().showMessage(v.message, 6000)

    # ------------------------------------------------------------ colors

    def _on_color_picked(self, index: int) -> None:
        self.sidebar.palette_panel.set_current(index)

    def set_current_color(self, index: int) -> None:
        self.canvas.current_color = index
        self.sidebar.palette_panel.set_current(index)

    def step_color(self, step: int) -> None:
        """Tools > Next Color / Previous Color: choose the color to paint without the
        mouse. Wraps around the palette."""
        d = self.document.draft
        index = (self.canvas.current_color + step) % len(d.palette)
        self.set_current_color(index)
        self.statusBar().showMessage(
            self.tr("Painting with {0} (color {1} of {2})").format(
                color_name(d, index), index + 1, len(d.palette)
            ),
            6000,
        )

    def add_color(self, color: Color | None) -> bool:
        """Add a swatch (or, for None, a color chosen in the color dialog)."""
        if color is None:
            dialog = ColorDialog(
                Color(181, 101, 58),
                self.app.theme,
                self,
                title=self.tr("Add Color"),
                yarns=self.document.draft.yarns,
            )
            if not self.run_dialog(dialog):
                return False
            color, yarn_id = dialog.color(), dialog.yarn_id()
        else:
            yarn_id = None
        doc = self.document
        if doc.execute(EditPalette.add(doc.draft, PaletteEntry(color, yarn_id))):
            return False
        self.set_current_color(len(doc.draft.palette) - 1)
        return True

    def edit_color(self, index: int) -> bool:
        doc = self.document
        entry = doc.draft.palette[index]
        dialog = ColorDialog(
            entry.color,
            self.app.theme,
            self,
            title=self.tr("Edit Color"),
            yarns=doc.draft.yarns,
            yarn_id=entry.yarn_id,
        )
        if not self.run_dialog(dialog):
            return False
        new = PaletteEntry(dialog.color(), dialog.yarn_id())
        return doc.execute(EditPalette.replace(doc.draft, index, new)) == []

    def remove_color(self, index: int) -> bool:
        """Remove a palette color, asking which color replaces it if threads use it."""
        doc = self.document
        d = doc.draft
        used = bool((d.warp_colors == index).any() or (d.weft_colors == index).any())
        replacement = None
        if used:
            dialog = ReplaceColorDialog(d, index, self.app.theme, self)
            if not self.run_dialog(dialog):
                return False
            replacement = dialog.chosen()
        problems = doc.execute(RemovePaletteColor(index, replacement))
        if problems:
            self.report_problems(problems)
            return False
        self.set_current_color(min(self.canvas.current_color, len(doc.draft.palette) - 1))
        return True

    def ask_color_sequence(self) -> None:
        dialog = SequenceDialog(self.document.draft, self.app.theme, self)
        if self.run_dialog(dialog):
            warp, indices, colors = dialog.result_colors()
            self.apply_colors(warp, indices, colors)

    def apply_colors(self, warp: bool, indices: list[int], colors: list[int]) -> bool:
        cmd: SetWarpColor | SetWeftColor
        if warp:
            cmd = SetWarpColor(indices, colors, label="Warp color sequence")
        else:
            cmd = SetWeftColor(indices, colors, label="Weft color sequence")
        problems = self.document.execute(cmd)
        if problems:
            self.report_problems(problems)
        return not problems

    def weft_colors_as_warp(self) -> bool:
        """Give the picks the warp's color order (repeated if there are more picks)."""
        d = self.document.draft
        if not d.num_picks or not d.num_ends:
            return False
        colors = repeat_to([int(c) for c in d.warp_colors], d.num_picks)
        cmd = SetWeftColor(list(range(d.num_picks)), colors, label="Weft colors as warp")
        return self.document.execute(cmd) == []

    # ------------------------------------------------------------ yarns, cloth and units

    # ------------------------------------------------------------ transforms (stage 10)

    def ask_transform(self, kind: Kind) -> bool:
        """Run a range transform from its dialog, confirming first if it removes content."""
        dialog = TransformDialog(kind, self.document.draft, self.canvas.selection, self)
        if not self.run_dialog(dialog):
            return False
        axis, span = dialog.chosen_axis(), dialog.span()
        d = self.document.draft
        title = dialog.windowTitle()
        cmd: Command
        if kind is Kind.INSERT:
            at, k = dialog.at(), dialog.how_many.value()
            cmd = InsertThreads(axis=axis, at=at, how_many=k)
            after: tuple[Axis, Span] | None = (axis, Span(at, at + k))
        elif kind is Kind.DELETE:
            if not self._confirm_plan(title, plan_delete(d, axis, span)):
                return False
            cmd, after = DeleteThreads(axis=axis, span=span), None
        elif kind is Kind.REPEAT:
            cmd = RepeatThreads(axis=axis, span=span, times=dialog.times.value())
            after = (axis, span)
        elif kind is Kind.FILL:
            if not self._confirm_plan(title, plan_fill(d, axis, span)):
                return False
            cmd, after = FillThreads(axis=axis, span=span), (axis, span)
        elif kind is Kind.POINT:
            cmd = PointThreads(axis=axis, span=span)
            after = (axis, Span(span.start, span.stop + len(span) - 2))
        else:
            cmd, after = ReverseThreads(axis=axis, span=span), (axis, span)
        if not self._execute_or_report(cmd):
            return False
        # The selection follows the result, but only exists while the Select tool is on.
        self.canvas.set_selection(after if self.canvas.tool is Tool.SELECT else None)
        return True

    def _on_selection_changed(self) -> None:
        sel = self.canvas.selection
        if sel is not None:
            axis, span = sel
            text = self.tr("{0} selected").format(span.describe(axis))
            self.position_label.setText(text[:1].upper() + text[1:])

    def _confirm_plan(self, title: str, plan: ChangePlan) -> bool:
        return not plan.removals or self.confirm_removal(title, list(plan.removals))

    def delete_selection(self) -> bool:
        """Delete key with the Select tool: delete the selected ends or picks."""
        if self.canvas.selection is None:
            return False
        axis, span = self.canvas.selection
        d = self.document.draft
        if len(span) == transforms.count(d, axis):
            text = self.tr("Keep at least one {0}.").format(axis.word)
            self.statusBar().showMessage(text, 4000)
            self.show_error(self.tr("Nothing Was Changed"), text)
            return False
        if not self._confirm_plan(self.tr("Delete"), plan_delete(d, axis, span)):
            return False
        if not self._execute_or_report(DeleteThreads(axis=axis, span=span)):
            return False
        self.canvas.set_selection(None)
        return True

    def invert_tieup(self) -> bool:
        label = (
            "Invert tie-up"
            if self.document.draft.control_mode is ControlMode.TREADLE
            else "Invert liftplan"
        )
        return self._execute_or_report(InvertTieup(label=label))

    def flip_shed(self) -> bool:
        """Draft > Flip Shed: rising to sinking or back, keeping the tie-up and treadling,
        so the cloth turns over. For drafts read with the wrong shed."""
        if not self._execute_or_report(FlipShed()):
            return False
        rising = self.document.draft.loom.shed_type is ShedType.RISING
        self.statusBar().showMessage(
            self.tr("Shafts now rise. Undo to go back.")
            if rising
            else self.tr("Shafts now sink. Undo to go back."),
            6000,
        )
        return True

    def treadle_as_drawn_in(self) -> bool:
        d = self.document.draft
        title = self.tr("Treadle as Drawn In")
        if d.control_mode is not ControlMode.TREADLE:
            text = self.tr(
                "Treadle as Drawn In needs a tie-up and treadling; this draft uses a liftplan."
            )
            self.statusBar().showMessage(text, 6000)
            self.show_error(title, text)
            return False
        if not self._confirm_plan(title, plan_treadle_as_drawn_in(d)):
            return False
        return self._execute_or_report(TreadleAsDrawnIn())

    # ------------------------------------------------------------ draw cloth mode (stage 11)

    def confirm(self, title: str, text: str, ok_text: str) -> bool:
        """Replaceable in tests."""
        return dialogs.confirm(self, title, text, ok_text)

    def start_drawing(self) -> bool:
        """Draft > Draw Cloth: the drawdown becomes a drawing; the grids follow it."""
        d = self.document.draft
        if d.drawing is not None:
            return False
        changed = grids_change_on_start(d)
        if changed:
            names = " and ".join(
                [", ".join(changed[:-1]), changed[-1]] if len(changed) > 1 else changed
            )
            text = self.tr(
                "Drawing the cloth renumbers the {0} so shafts and treadles follow the order "
                "in which their patterns first appear. The cloth stays the same."
            ).format(names)
            if not self.confirm(self.tr("Draw Cloth"), text, self.tr("Draw Cloth")):
                return False
        if not self._execute_or_report(StartDrawing()):
            return False
        self.statusBar().showMessage(
            self.tr("Draw on the drawdown; the threading, tie-up and treadling follow."), 6000
        )
        return True

    def stop_drawing(self) -> bool:
        """Draft > Edit Threads: back to editing the grids; the drawdown follows them."""
        d = self.document.draft
        if d.drawing is None:
            return False
        if misfit(d) is not None:
            text = self.tr(
                "The drawing needs more shafts or treadles than the loom has. The threading, "
                "tie-up and treadling are from the last drawing that fit, so the drawdown "
                "will change to what they weave."
            )
            if not self.confirm(self.tr("Edit Threads"), text, self.tr("Edit Threads")):
                return False
        return self._execute_or_report(StopDrawing())

    def _sync_transform_actions(self) -> None:
        treadle = self.document.draft.control_mode is ControlMode.TREADLE
        a = self.actions_by_name
        a["invert_tieup"].setText(
            self.tr("I&nvert Tie-up") if treadle else self.tr("I&nvert Liftplan")
        )
        a["treadle_as_drawn_in"].setEnabled(treadle)
        drawing = self.document.draft.drawing is not None
        a["draw_cloth"].setEnabled(not drawing)
        a["edit_threads"].setEnabled(drawing)

    def refresh_analysis(self) -> None:
        """Analysis runs only while its section is open."""
        if not hasattr(self, "sidebar") or not self.sidebar.analysis_section.header.isChecked():
            return
        s = self.app.settings
        self.sidebar.analysis_panel.set_draft(
            self.document.draft, self.app.imperial, s.float_limit, s.float_wrap
        )

    def refresh_units(self) -> None:
        self._sync_view_actions()
        self.sidebar.refresh()

    def _execute_or_report(self, cmd: Command) -> bool:
        problems = self.document.execute(cmd)
        if problems:
            self.report_problems(problems)
        return not problems

    def report_problems(self, problems: list[Violation]) -> None:
        """A change was refused: say why in a dialog, not only in the status bar."""
        self.statusBar().showMessage(problems[0].message, 6000)
        self.show_error(
            self.tr("Nothing Was Changed"),
            "\n".join(p.message for p in problems) + "\n\n" + self.tr("The draft is as it was."),
        )

    def set_sett(self, epcm: float | None) -> bool:
        if epcm == self.document.draft.sett_epcm:
            return True
        return self._execute_or_report(SetSett(epcm))

    def set_plan(self, plan: QuantityPlan) -> bool:
        """The Quantities section's plan, as one undoable step."""
        if plan == self.document.draft.plan:
            return True
        return self._execute_or_report(SetQuantityPlan(plan))

    def set_ppcm(self, ppcm: float | None) -> bool:
        if ppcm == self.document.draft.ppcm:
            return True
        return self._execute_or_report(SetPpcm(ppcm))

    def set_structure(self, structure: Structure | None) -> bool:
        if structure == self.document.draft.structure:
            return True
        return self._execute_or_report(SetStructure(structure))

    def link_color_to_yarn(self, index: int, yarn_id: str | None) -> bool:
        """Palette color ``index`` is spun from ``yarn_id`` (None: from no yarn in particular)."""
        if self.document.draft.palette[index].yarn_id == yarn_id:
            return True
        label = "Link color to yarn" if yarn_id else "Unlink color from yarn"
        return self._execute_or_report(LinkPaletteYarn(index, yarn_id, label=label))

    def ask_yarn_library(self) -> None:
        dialog = YarnBrowser(
            self.app.yarns,
            self,
            imperial=self.app.imperial,
            sources=yarn_sources.SOURCES,
            find_online=self.find_yarn_online,
        )
        if self.run_dialog(dialog):
            yarn = dialog.chosen()
            if yarn is not None:
                self.add_yarn(yarn)

    def find_yarn_online(self, source: YarnSource, text: str) -> tuple[YarnLibrary, Yarn] | None:
        """Search ``source`` and save the yarn picked to My Yarns. Returns the reloaded
        library and that yarn, or None if nothing was added."""
        dialog = YarnLookup(source, self, yarns_dir=self.app.yarns_dir, text=text)
        if text:
            dialog.run_search()
        if not self.run_dialog(dialog) or dialog.added is None:
            return None
        self.app.reload_yarns()
        self.statusBar().showMessage(
            self.tr("Added {0} to My Yarns, from {1}.").format(dialog.added.name, source.name),
            6000,
        )
        return self.app.yarns, dialog.added

    def add_yarn(self, yarn: Yarn) -> bool:
        """Copy a library yarn into the draft (SPEC 4: drafts keep their own copy)."""
        d = self.document.draft
        if d.yarns.get(yarn.id) == yarn:
            self.statusBar().showMessage(
                self.tr("{0} is already in this draft.").format(yarn.name), 4000
            )
            self.sidebar.yarns_panel.select(yarn.id)
            return False
        label = "Update yarn" if yarn.id in d.yarns else "Add yarn"
        if not self._execute_or_report(AddYarn(yarn, label=label)):
            return False
        self.sidebar.yarns_panel.select(yarn.id)
        self.statusBar().showMessage(
            self.tr(
                "Added {0}. Use Colors in the Yarns section to choose which palette "
                "colors are this yarn."
            ).format(yarn.name),
            6000,
        )
        return True

    def _yarn_editor(self, yarn: Yarn | None) -> YarnEditor:
        editor = YarnEditor(
            yarn, self.app.theme, self, imperial=self.app.imperial, yarns_dir=self.app.yarns_dir
        )
        editor.saved.connect(lambda _path: self.app.reload_yarns())
        return editor

    def ask_new_yarn(self) -> bool:
        editor = self._yarn_editor(None)
        if not self.run_dialog(editor):
            return False
        yarn = editor.yarn()
        taken = set(self.document.draft.yarns)
        if yarn.id in taken:  # two new yarns with the same name: keep both
            n = 2
            while f"{yarn.id}-{n}" in taken:
                n += 1
            yarn = dataclasses.replace(yarn, id=f"{yarn.id}-{n}")
        if not self._execute_or_report(AddYarn(yarn, label="New yarn")):
            return False
        self.sidebar.yarns_panel.select(yarn.id)
        return True

    def ask_edit_yarn(self, yarn_id: str) -> bool:
        yarn = self.document.draft.yarns.get(yarn_id)
        if yarn is None:
            return False
        editor = self._yarn_editor(yarn)
        if not self.run_dialog(editor):
            return False
        new = editor.yarn()
        if new == yarn:
            return False
        return self._execute_or_report(AddYarn(new, label="Edit yarn"))

    def remove_yarn(self, yarn_id: str) -> bool:
        """Remove a yarn; linked palette colors keep their color but lose the link (undoable)."""
        return self._execute_or_report(RemoveYarn(yarn_id))

    # ------------------------------------------------------------ loom and size

    def run_dialog(self, dialog: QDialog) -> bool:
        """Show a dialog modally. Replaceable in tests."""
        return dialog.exec() == QDialog.DialogCode.Accepted

    def confirm_removal(self, title: str, items: list[str]) -> bool:
        """Replaceable in tests."""
        return dialogs.confirm_removal(self, title, items)

    def show_blocked(self, title: str, problems: list[Violation]) -> None:
        """Replaceable in tests."""
        dialogs.show_blocked(self, title, problems)

    def ask_change_loom(self) -> None:
        dialog = ChooseLoomDialog(self.app.library, self.document.draft.loom.preset_id, self)
        if self.run_dialog(dialog):
            preset = dialog.preset()
            if preset is not None:
                self.use_loom(preset.to_profile())

    def ask_edit_loom(self) -> None:
        editor = LoomEditor(self.document.draft.loom, self, looms_dir=self.app.looms_dir)
        editor.saved.connect(lambda _path: self.app.reload_library())
        if self.run_dialog(editor):
            self.use_loom(editor.profile())

    def use_loom(self, loom: LoomProfile) -> bool:
        """Move the draft to ``loom``: confirm removals, explain blockers (SPEC 14.2)."""
        title = self.tr("Change Loom")
        doc = self.document
        if loom == doc.draft.loom:
            return True
        plan = plan_loom_change(doc.draft, loom)
        if not plan.possible:
            self.show_blocked(title, list(plan.blockers))
            return False
        if plan.removals and not self.confirm_removal(title, list(plan.removals)):
            return False
        problems = doc.execute(ChangeLoom(loom=loom, remove_misfits=bool(plan.removals)))
        if problems:
            self.show_blocked(title, problems)
            return False
        self.refresh_warnings()
        return True

    def ask_resize(self) -> None:
        dialog = ResizeDialog(self.document.draft, self)
        if self.run_dialog(dialog):
            self.resize_draft(*dialog.values(), continue_pattern=dialog.continue_pattern())

    def ask_substitute_blocks(self) -> bool:
        """Draft > Substitute Blocks: expand this draft, read as a profile, in a new window."""
        dialog = BlocksDialog(self.document.draft, self)
        if not self.run_dialog(dialog):
            return False
        return self.substitute_blocks(dialog.chosen()) is not None

    def substitute_blocks(self, structure: BlockStructure) -> MainWindow | None:
        try:
            expansion = expand(self.document.draft, structure)
        except BlockError as exc:
            self.show_error(self.tr("Could Not Substitute Blocks"), str(exc))
            return None
        window = self.app.new_window(Document(expansion.draft))
        window.statusBar().showMessage(" ".join(expansion.notes), 12000)
        return window

    def resize_draft(self, ends: int, picks: int, *, continue_pattern: bool = False) -> bool:
        """New ends and picks are empty, or with ``continue_pattern`` continue the
        pattern; one undo step either way."""
        doc = self.document
        d = doc.draft
        if (ends, picks) == (d.num_ends, d.num_picks):
            return True
        plan = plan_resize(d, num_ends=ends, num_picks=picks)
        if plan.removals and not self.confirm_removal(self.tr("Resize Draft"), list(plan.removals)):
            return False
        problems = doc.execute(
            ResizeDraft(num_ends=ends, num_picks=picks, continue_pattern=continue_pattern)
        )
        if problems:
            self.report_problems(problems)
            return False
        self.refresh_warnings()
        return True

    def _refresh_all(self) -> None:
        doc = self.document
        name = doc.path.name if doc.path else (doc.draft.meta.title or self.tr("Untitled draft"))
        self.setWindowTitle(self.tr("{0}[*] · Thrums").format(name))
        self.setWindowModified(doc.dirty)
        a = self.actions_by_name
        self._sync_transform_actions()
        a["undo"].setEnabled(doc.can_undo)
        a["redo"].setEnabled(doc.can_redo)
        a["undo"].setText(
            self.tr("&Undo {0}").format(command_label(doc.undo_label))
            if doc.undo_label
            else self.tr("&Undo")
        )
        a["redo"].setText(
            self.tr("&Redo {0}").format(command_label(doc.redo_label))
            if doc.redo_label
            else self.tr("&Redo")
        )
        for button in getattr(self, "tool_buttons_undo", []):
            is_undo = button.property("icon_name") == "arrow-counter-clockwise"
            button.setEnabled(doc.can_undo if is_undo else doc.can_redo)
        d = doc.draft
        self.loom_label.setText(d.loom.name or describe_loom(d))
        self.size_label.setText(self.tr("{0} ends, {1} picks").format(d.num_ends, d.num_picks))
        if hasattr(self, "sidebar"):
            self.sidebar.refresh()
        if not doc.dirty:
            recovery.remove(self.recovery_id)
            self._changes_since_autosave = False

    def _on_hover(self, text: str) -> None:
        self.position_label.setText(text)

    def _on_zoom(self, cell: int) -> None:
        self.zoom_label.setText(self.tr("Zoom {0}%").format(round(cell * 100 / DEFAULT_CELL)))
        if self.app.settings.cell != cell:
            self.app.settings.cell = cell
            self.app.save_settings()

    @property
    def is_pristine(self) -> bool:
        """A new, untouched draft that opening a file may replace."""
        doc = self.document
        return doc.path is None and not doc.dirty and not doc.can_undo and not doc.can_redo

    # ------------------------------------------------------------ files

    def ask_open_path(self) -> Path | None:
        start = str(Path(self.document.path).parent) if self.document.path else ""
        path, _ = QFileDialog.getOpenFileName(
            self,
            self.tr("Open Draft"),
            start,
            ";;".join(
                [
                    self.tr("Drafts (*.thrums *.wif)"),
                    self.tr("Thrums drafts (*.thrums)"),
                    self.tr("WIF files (*.wif)"),
                ]
            ),
        )
        self._after_chooser()
        return Path(path) if path else None

    def ask_export_path(self) -> Path | None:
        """Where to write a WIF copy (replaceable in tests)."""
        doc = self.document
        if doc.path is not None:
            suggestion = str(Path(doc.path).with_suffix(WIF_EXTENSION))
        else:
            stem = (doc.draft.meta.title or self.tr("Untitled draft")).strip() or "draft"
            suggestion = stem + WIF_EXTENSION
        path, _ = QFileDialog.getSaveFileName(
            self, self.tr("Export WIF"), suggestion, self.tr("WIF files (*.wif)")
        )
        self._after_chooser()
        return wif_path(Path(path)) if path else None

    def export_wif(self) -> bool:
        """File > Export WIF: a copy for other weaving programs; this window keeps its file."""
        path = self.ask_export_path()
        if path is None:
            return False
        try:
            save_wif(self.document.draft, path)
        except OSError as exc:
            log.warning("could not export %s: %s", path, exc)
            self.show_error(
                self.tr("Could Not Export"),
                self.tr("Thrums could not write {0}: {1}").format(path, _reason(exc)),
            )
            return False
        self._report_saved(self.tr("WIF File Saved"), self.tr("WIF copy saved to {0}"), path)
        return True

    def ask_export_image(self) -> bool:
        """File > Export Image: choose how the picture looks, then where it goes."""
        dialog = ExportImageDialog(
            self.document.draft,
            self.canvas.options,
            metric=self.app.settings.units == "metric",
            parent=self,
        )
        if not self.run_dialog(dialog):
            return False
        return self.export_image(dialog.settings())

    def ask_image_path(self, fmt: ImageFormat) -> Path | None:
        """Where to write an exported picture (replaceable in tests)."""
        doc = self.document
        if doc.path is not None:
            suggestion = str(Path(doc.path).with_suffix(fmt.extension))
        else:
            stem = (doc.draft.meta.title or self.tr("Untitled draft")).strip() or "draft"
            suggestion = stem + fmt.extension
        filters = {
            ImageFormat.PNG: self.tr("PNG images (*.png)"),
            ImageFormat.SVG: self.tr("SVG drawings (*.svg)"),
            ImageFormat.PDF: self.tr("PDF documents (*.pdf)"),
        }
        path, _ = QFileDialog.getSaveFileName(
            self, self.tr("Export Image"), suggestion, filters[fmt]
        )
        self._after_chooser()
        return with_extension(Path(path), fmt) if path else None

    def set_drawdown(self, mode: DrawdownMode) -> None:
        """Switch every window's drawdown; the fabric simulation says what it is based on."""
        self.app.set_drawdown(mode)
        if mode is DrawdownMode.FABRIC:
            self.statusBar().showMessage(cover_text(thread_cover(self.document.draft)))

    def export_image(self, settings: ExportSettings) -> bool:
        """Write the picture; the window keeps its own file."""
        path = self.ask_image_path(settings.format)
        if path is None:
            return False
        QApplication.setOverrideCursor(QCursor(Qt.CursorShape.WaitCursor))
        try:
            export_image(self.document.draft, path, settings)
        except (OSError, ExportError) as exc:
            log.warning("could not export %s: %s", path, exc)
            self.show_error(
                self.tr("Could Not Export"),
                self.tr("Thrums could not write {0}: {1}").format(
                    path, _reason(exc) if isinstance(exc, OSError) else str(exc)
                ),
            )
            return False
        finally:
            QApplication.restoreOverrideCursor()
        self._report_saved(self.tr("Image Saved"), self.tr("Image saved to {0}"), path)
        return True

    def ask_cards_path(self) -> Path | None:
        """Where to write loom cards (replaceable in tests)."""
        doc = self.document
        if doc.path is not None:
            stem = Path(doc.path).stem
        else:
            stem = (doc.draft.meta.title or self.tr("Untitled draft")).strip() or "draft"
        suggestion = stem + self.tr(" loom cards") + ImageFormat.PDF.extension
        if doc.path is not None:
            suggestion = str(Path(doc.path).with_name(suggestion))
        path, _ = QFileDialog.getSaveFileName(
            self, self.tr("Export Loom Cards"), suggestion, self.tr("PDF documents (*.pdf)")
        )
        self._after_chooser()
        return with_extension(Path(path), ImageFormat.PDF) if path else None

    def export_cards(self) -> bool:
        """File > Export Loom Cards: threading, tie-up and treadling to read at the loom."""
        path = self.ask_cards_path()
        if path is None:
            return False
        paper = Paper.A4 if self.app.settings.units == "metric" else Paper.LETTER
        QApplication.setOverrideCursor(QCursor(Qt.CursorShape.WaitCursor))
        try:
            data = cards_pdf_bytes(loom_cards(self.document.draft), paper)
            atomic_write_bytes(path, data)
        except OSError as exc:
            log.warning("could not export %s: %s", path, exc)
            self.show_error(
                self.tr("Could Not Export"),
                self.tr("Thrums could not write {0}: {1}").format(path, _reason(exc)),
            )
            return False
        finally:
            QApplication.restoreOverrideCursor()
        self._report_saved(self.tr("Loom Cards Saved"), self.tr("Loom cards saved to {0}"), path)
        return True

    def _misfit_note(self) -> str:
        if misfit(self.document.draft) is None:
            return ""
        return self.tr(
            "The drawing needs more shafts or treadles than the loom has, so this has the "
            "threading, tie-up and treadling of the last drawing that fit the loom."
        )

    def _report_saved(self, title: str, text: str, path: Path) -> None:
        """An export is done: the status bar, and a note with Open and Show in Folder."""
        note = self._misfit_note()
        message = self.tr("Exported {0}").format(path.name)
        if note:
            message = self.tr(
                "Exported {0}, with the threading, tie-up and treadling of the last drawing "
                "that fit the loom"
            ).format(path.name)
        self.statusBar().showMessage(message, 8000)
        self.show_saved(title, text.format(path), path, note)

    def show_saved(self, title: str, text: str, path: Path, note: str = "") -> SavedDialog:
        """Show where an export went. The note does not block (replaceable in tests)."""
        if self.saved_dialog is not None:
            self.saved_dialog.close()
            self.saved_dialog.deleteLater()
        dialog = SavedDialog(title, text, path, self.open_location, self, note=note)
        self.saved_dialog = dialog
        dialog.show()
        return dialog

    def open_location(self, url: QUrl) -> bool:
        """Open a file, folder, web page or email with the system's program for it
        (replaceable in tests)."""
        if url.scheme() == "mailto":
            return open_mail(bytes(url.toEncoded().data()).decode("ascii"))
        return QDesktopServices.openUrl(url)

    def ask_printer(self) -> QPrinter | None:
        """The system print dialog; None if canceled (replaceable in tests)."""
        printer = QPrinter(QPrinter.PrinterMode.HighResolution)
        printer.setDocName(self._cards_title())
        dialog = QPrintDialog(printer, self)
        dialog.setWindowTitle(self.tr("Print Loom Cards"))
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return None
        return printer

    def _cards_title(self) -> str:
        doc = self.document
        stem = Path(doc.path).stem if doc.path else doc.draft.meta.title.strip()
        return (stem or self.tr("Untitled draft")) + self.tr(" loom cards")

    def print_cards(self) -> bool:
        """File > Print Loom Cards: the same pages as Export Loom Cards, on a printer."""
        printer = self.ask_printer()
        if printer is None:
            return False
        printer.setResolution(POINTS)
        size = printer.pageLayout().pageSize().id()
        paper = Paper.A4 if size == QPageSize.PageSizeId.A4 else Paper.LETTER
        QApplication.setOverrideCursor(QCursor(Qt.CursorShape.WaitCursor))
        try:
            pages = paint_cards(printer, loom_cards(self.document.draft), paper)
        except OSError as exc:
            log.warning("could not print: %s", exc)
            self.show_error(
                self.tr("Could Not Print"),
                self.tr("Thrums could not print the loom cards: {0}").format(_reason(exc)),
            )
            return False
        finally:
            QApplication.restoreOverrideCursor()
        where = printer.outputFileName() or printer.printerName() or self.tr("the printer")
        text = (
            self.tr("Sent 1 page of loom cards to {0}.")
            if pages == 1
            else self.tr("Sent {1} pages of loom cards to {0}.")
        ).format(where, pages)
        note = self._misfit_note()
        self.statusBar().showMessage(text, 8000)
        self.show_notes(self.tr("Loom Cards Printed"), text + ("\n\n" + note if note else ""))
        return True

    def show_notes(self, title: str, text: str) -> None:
        """Information for the weaver, with an OK button (replaceable in tests)."""
        QMessageBox.information(self, title, text)

    def ask_save_path(self) -> Path | None:
        doc = self.document
        if doc.path is not None:
            suggestion = str(doc.path)
        else:
            stem = (doc.draft.meta.title or self.tr("Untitled draft")).strip() or "draft"
            suggestion = stem + EXTENSION
        path, _ = QFileDialog.getSaveFileName(
            self, self.tr("Save Draft"), suggestion, self.tr("Thrums drafts (*.thrums)")
        )
        self._after_chooser()
        if not path:
            return None
        result = Path(path)
        if result.suffix.lower() != EXTENSION:
            result = result.with_name(result.name + EXTENSION)
        return result

    def _after_chooser(self) -> None:
        """A file chooser just closed: give the keyboard back to this window, so a
        shortcut pressed straight away (Ctrl+S) reaches it (persona walkthrough)."""
        self.activateWindow()
        self.raise_()
        focus = QApplication.focusWidget()
        if focus is None or not self.isAncestorOf(focus):
            self.canvas.setFocus()

    def open_dialog(self) -> None:
        path = self.ask_open_path()
        if path is not None:
            self.app.open_path(path, self)

    def save(self) -> bool:
        if self.document.path is None:
            return self.save_as()
        return self._save_to(self.document.path)

    def save_as(self) -> bool:
        path = self.ask_save_path()
        if path is None:
            return False
        return self._save_to(path)

    def _save_to(self, path: Path) -> bool:
        try:
            fmt = format_for_path(path)
            fmt.save(self.document.draft, path)
        except SaveRefusedError as exc:
            answer = QMessageBox.warning(
                self,
                self.tr("Save to a New File"),
                str(exc),
                QMessageBox.StandardButton.Save | QMessageBox.StandardButton.Cancel,
            )
            if answer == QMessageBox.StandardButton.Save:
                return self.save_as()
            return False
        except (DraftFormatError, OSError) as exc:
            log.warning("could not save %s: %s", path, exc)
            self.show_error(
                self.tr("Could Not Save"),
                self.tr("Thrums could not save {0}: {1}").format(path, _reason(exc)),
            )
            return False
        self.document.mark_saved(path)
        self._refresh_all()
        self.app.add_recent(path)
        self.statusBar().showMessage(self.tr("Saved {0}").format(path.name), 4000)
        return True

    def _fill_recent(self) -> None:
        menu = self.recent_menu
        menu.clear()
        recent = self.app.settings.recent
        if not recent:
            empty = menu.addAction(self.tr("No Recent Drafts"))
            empty.setEnabled(False)
            return
        for text in recent:
            path = Path(text)
            action = menu.addAction(path.name)
            action.setToolTip(text)
            action.triggered.connect(partial(_call, partial(self.app.open_path, path, self)))
        menu.addSeparator()
        menu.addAction(self.tr("Clear Recent Drafts")).triggered.connect(self.app.clear_recent)

    def show_error(self, title: str, text: str) -> None:
        QMessageBox.warning(self, title, text)

    # ------------------------------------------------------------ autosave and closing

    def autosave(self) -> Path | None:
        """Write a recovery copy if there are changes since the last one."""
        if not self.document.dirty:
            recovery.remove(self.recovery_id)
            return None
        if not self._changes_since_autosave:
            return None
        try:
            path = recovery.write(self.recovery_id, self.document.draft, self.document.path)
        except OSError as exc:
            log.warning("autosave failed: %s", exc)
            return None
        self._changes_since_autosave = False
        return path

    def ask_unsaved(self) -> QMessageBox.StandardButton:
        name = self.document.path.name if self.document.path else self.tr("this draft")
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Question)
        box.setWindowTitle(self.tr("Unsaved Changes"))
        box.setText(self.tr("Save the changes to {0} before closing?").format(name))
        box.setInformativeText(self.tr("If you don't save, your changes will be lost."))
        box.setStandardButtons(
            QMessageBox.StandardButton.Save
            | QMessageBox.StandardButton.Discard
            | QMessageBox.StandardButton.Cancel
        )
        box.setDefaultButton(QMessageBox.StandardButton.Save)
        return QMessageBox.StandardButton(box.exec())

    def close_without_prompt(self) -> None:
        """Close after a crash: no questions, and the recovery copy stays."""
        self._closing_without_prompt = True
        self.close()

    def closeEvent(self, event: QCloseEvent) -> None:  # noqa: N802 (Qt API)
        if not self._closing_without_prompt and self.document.dirty:
            answer = self.ask_unsaved()
            if answer == QMessageBox.StandardButton.Cancel or (
                answer == QMessageBox.StandardButton.Save and not self.save()
            ):
                event.ignore()
                return
        if not self._closing_without_prompt:
            recovery.remove(self.recovery_id)
        self.autosave_timer.stop()
        self._unsubscribe()
        self.canvas.detach()
        self.app.window_closed(self)
        event.accept()

    # ------------------------------------------------------------ help

    def shortcut_entries(self) -> list[tuple[str, list[tuple[str, str]]]]:
        """Every action with a shortcut, grouped by menu, then the canvas keys."""
        sections: list[tuple[str, list[tuple[str, str]]]] = []
        for menu_action in self.menuBar().actions():
            menu = menu_action.menu()
            if not isinstance(menu, QMenu):
                continue
            rows = []
            for action in _menu_actions(menu):
                shortcuts = [k for k in action.shortcuts() if not k.isEmpty()]
                if shortcuts:
                    keys = " or ".join(key_text(k) for k in shortcuts)
                    rows.append((keys, action.text().replace("&", "").rstrip(".")))
            if rows:
                sections.append((menu.title().replace("&", ""), rows))
        sections.append((self.tr("Canvas"), canvas_keys()))
        return sections

    def show_shortcuts(self) -> None:
        self.overlay.open(self.shortcut_entries())

    def open_user_guide(self) -> bool:
        """Help > User Guide: the guide's website, in the web browser."""
        if self.open_location(QUrl(USER_GUIDE_URL)):
            return True
        self.show_error(
            self.tr("User Guide"),
            self.tr("Thrums could not open your web browser. The guide is at {0}").format(
                USER_GUIDE_URL
            ),
        )
        return False

    def send_feedback(self) -> bool:
        """Help > Send Feedback: a new email (or web form), started with the three
        questions, the Thrums version and the Linux distribution. Thrums sends nothing."""
        from thrums import __version__
        from thrums.app.feedback import FEEDBACK_TO, feedback_link, system_name

        email = FEEDBACK_TO.startswith("mailto:")
        if self.open_location(QUrl(feedback_link(__version__, system_name()))):
            self.statusBar().showMessage(
                self.tr("Your feedback is ready to send in your email program. Thank you.")
                if email
                else self.tr("Your feedback is ready to send in your web browser. Thank you."),
                8000,
            )
            return True
        self.show_error(
            self.tr("Send Feedback"),
            self.tr(
                "Thrums could not open your email program. You can email your feedback to {0}"
            ).format(FEEDBACK_TO.removeprefix("mailto:"))
            if email
            else self.tr(
                "Thrums could not open your web browser. You can send feedback at {0}"
            ).format(FEEDBACK_TO),
        )
        return False

    def show_about(self) -> None:
        from thrums import __version__

        self.show_notes(
            self.tr("About Thrums"),
            self.tr(
                "Thrums {0}\n\nA desktop editor for handweaving drafts.\n"
                "Licensed under the GNU GPL, version 3 or later.\n"
                "Fonts: IBM Plex and Fraunces (SIL Open Font License). Icons: Phosphor (MIT)."
            ).format(__version__),
        )


def _call(slot: Callable[[], object], *_args: object) -> None:
    slot()


def _menu_actions(menu: QMenu) -> list[QAction]:
    out: list[QAction] = []
    for action in menu.actions():
        sub = action.menu()
        if isinstance(sub, QMenu):
            out.extend(_menu_actions(sub))
        elif not action.isSeparator():
            out.append(action)
    return out


def _reason(exc: BaseException) -> str:
    if isinstance(exc, OSError) and exc.strerror:
        return exc.strerror.lower() if exc.strerror[:1].isupper() else exc.strerror
    return str(exc)


class Section(QFrame):
    """A collapsible sidebar section with a serif heading."""

    def __init__(self, title: str, parent: QWidget | None = None, *, expanded: bool = True) -> None:
        super().__init__(parent)
        self.setObjectName("Section")
        col = QVBoxLayout(self)
        col.setContentsMargins(0, 0, 0, 10)
        col.setSpacing(0)
        self.header = QPushButton(title, self)
        self.header.setObjectName("SectionHeader")
        self.header.setCheckable(True)
        self.header.setChecked(True)
        self.header.setFlat(True)
        self.header.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.body = QWidget(self)
        self.body.setObjectName("SectionBody")
        self.form = QFormLayout(self.body)
        self.form.setContentsMargins(14, 2, 14, 2)
        self.form.setHorizontalSpacing(12)
        self.form.setVerticalSpacing(8)
        col.addWidget(self.header)
        col.addWidget(self.body)
        self._layout = col
        self.title = title
        self.summary = ""
        self.header.toggled.connect(self.body.setVisible)
        self.header.toggled.connect(self._show_title)
        if not expanded:
            self.header.setChecked(False)

    def set_title(self, title: str) -> None:
        self.title = title
        self._show_title()

    def set_summary(self, summary: str) -> None:
        """Shown after the title while the section is collapsed ("Draft - Bob")."""
        self.summary = summary
        self._show_title()

    def _show_title(self) -> None:
        collapsed = not self.header.isChecked()
        # A closed section keeps no room below its heading, so every heading fits in a
        # 1024 x 700 window (DECISIONS 2026-12-14, persona fixes).
        self._layout.setContentsMargins(0, 0, 0, 0 if collapsed else 10)
        text = f"{self.title} - {self.summary}" if collapsed and self.summary else self.title
        room = max(self.header.width() - 24, 120)
        shown = self.header.fontMetrics().elidedText(text, Qt.TextElideMode.ElideRight, room)
        self.header.setText(shown)
        self.header.setToolTip(text if shown != text else "")

    def resizeEvent(self, event: QResizeEvent) -> None:  # noqa: N802 (Qt API)
        super().resizeEvent(event)
        self._show_title()


class Sidebar(QScrollArea):
    """Right-hand panels. Only Draft and Loom start expanded; the others start collapsed,
    with their headings (and counts or summaries) still showing (DECISIONS 2026-12-11)."""

    def __init__(self, window: MainWindow) -> None:
        super().__init__(window)
        self.window_ = window
        self.setObjectName("Sidebar")
        self.setWidgetResizable(True)
        self.setFixedWidth(SIDEBAR_WIDTH)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        inner = QWidget()
        col = QVBoxLayout(inner)
        col.setContentsMargins(10, 10, 14, 10)
        col.setSpacing(6)

        self.draft_section = Section(self.tr("Draft"), inner)
        self.title_edit = QLineEdit()
        self.title_edit.setPlaceholderText(self.tr("Untitled draft"))
        self.title_edit.editingFinished.connect(self._title_edited)
        # The size opens Resize Draft: new users clicked it expecting to change it.
        self.size_value = QPushButton()
        self.size_value.setObjectName("size_value")
        self.size_value.setToolTip(self.tr("Change the size of the draft (Resize Draft)"))
        self.size_value.clicked.connect(window.ask_resize)
        self.size_value.setCursor(Qt.CursorShape.PointingHandCursor)
        self.mode_value = QLabel()
        self.editing_value = QLabel()
        self.file_value = WrappedLabel()
        f = self.draft_section.form
        f.addRow(_caption(self.tr("Title")), self.title_edit)
        f.addRow(_caption(self.tr("Size")), self.size_value)
        f.addRow(_caption(self.tr("Control")), self.mode_value)
        f.addRow(_caption(self.tr("Editing")), self.editing_value)
        f.addRow(_caption(self.tr("File")), self.file_value)

        self.loom_section = Section(self.tr("Loom"), inner)
        self.loom_name = WrappedLabel()
        self.loom_shafts = QLabel()
        self.loom_treadles = QLabel()
        self.loom_shed = QLabel()
        g = self.loom_section.form
        g.addRow(_caption(self.tr("Loom")), self.loom_name)
        g.addRow(_caption(self.tr("Shafts")), self.loom_shafts)
        g.addRow(_caption(self.tr("Treadles")), self.loom_treadles)
        g.addRow(_caption(self.tr("Shed")), self.loom_shed)
        buttons = button_row()
        self.change_loom_button = QPushButton(self.tr("Change..."))
        self.edit_loom_button = QPushButton(self.tr("Edit..."))
        self.change_loom_button.clicked.connect(window.ask_change_loom)
        self.edit_loom_button.clicked.connect(window.ask_edit_loom)
        buttons.addWidget(self.change_loom_button)
        buttons.addWidget(self.edit_loom_button)
        g.addRow(buttons)

        self.cloth_section = Section(self.tr("Cloth"), inner, expanded=False)
        self.cloth_panel = ClothPanel()
        self.cloth_panel.sett_changed.connect(window.set_sett)
        self.cloth_panel.ppcm_changed.connect(window.set_ppcm)
        self.cloth_panel.structure_changed.connect(window.set_structure)
        self.cloth_section.form.addRow(self.cloth_panel)

        self.yarns_section = Section(self.tr("Yarns"), inner, expanded=False)
        self.yarns_panel = YarnsPanel(window.app.theme)
        self.yarns_panel.library_requested.connect(window.ask_yarn_library)
        self.yarns_panel.new_requested.connect(window.ask_new_yarn)
        self.yarns_panel.edit_requested.connect(window.ask_edit_yarn)
        self.yarns_panel.remove_requested.connect(window.remove_yarn)
        self.yarns_panel.link_requested.connect(window.link_color_to_yarn)
        self.yarns_section.form.addRow(self.yarns_panel)

        self.quantities_section = Section(self.tr("Quantities"), inner, expanded=False)
        self.quantities_panel = QuantitiesPanel()
        self.quantities_panel.plan_changed.connect(window.set_plan)
        self.quantities_section.form.addRow(self.quantities_panel)

        self.palette_section = Section(self.tr("Palette"), inner, expanded=False)
        self.palette_panel = PalettePanel(window.app.theme)
        self.palette_panel.current_changed.connect(window.set_current_color)
        self.palette_panel.add_requested.connect(window.add_color)
        self.palette_panel.edit_requested.connect(window.edit_color)
        self.palette_panel.remove_requested.connect(window.remove_color)
        self.palette_section.form.addRow(self.palette_panel)

        self.analysis_section = Section(self.tr("Analysis"), inner, expanded=False)
        self.analysis_panel = AnalysisPanel()
        self.analysis_panel.float_check_changed.connect(window.app.set_float_check)
        self.analysis_section.form.addRow(self.analysis_panel)
        self.analysis_section.header.toggled.connect(lambda _on: window.refresh_analysis())

        self.warnings_section = Section(self.tr("Warnings"), inner, expanded=False)
        self.warnings = WarningsPanel(window.app.theme)
        self.warnings.chosen.connect(window.reveal_violation)
        self.warnings_section.form.addRow(self.warnings)

        col.addWidget(self.draft_section)
        col.addWidget(self.loom_section)
        col.addWidget(self.cloth_section)
        col.addWidget(self.yarns_section)
        col.addWidget(self.quantities_section)
        col.addWidget(self.palette_section)
        col.addWidget(self.analysis_section)
        col.addWidget(self.warnings_section)
        col.addStretch(1)
        self.setWidget(inner)

    def refresh(self) -> None:
        d = self.window_.document.draft
        if not self.title_edit.hasFocus():
            self.title_edit.setText(d.meta.title)
        self.draft_section.set_summary(d.meta.title.strip() or self.tr("Untitled draft"))
        size = self.tr("{0} ends, {1} picks").format(d.num_ends, d.num_picks)
        self.size_value.setText(size)
        self.size_value.setAccessibleName(self.tr("Size: {0}. Change...").format(size))
        self.mode_value.setText(
            self.tr("Treadling") if d.control_mode is ControlMode.TREADLE else self.tr("Liftplan")
        )
        self.editing_value.setText(
            self.tr("Drawing the cloth") if d.drawing is not None else self.tr("Threads")
        )
        self.file_value.setText(self.file_text())
        self.palette_panel.set_draft(d)
        self.cloth_panel.set_draft(d, self.window_.app.imperial)
        self.quantities_panel.set_draft(d, self.window_.app.imperial)
        self.yarns_panel.set_draft(d)
        self.window_.refresh_analysis()
        self.yarns_section.set_title(
            self.tr("Yarns ({0})").format(len(d.yarns)) if d.yarns else self.tr("Yarns")
        )
        loom = d.loom
        self.loom_name.setText(loom.name or describe_loom(d))
        self.loom_shafts.setText(str(loom.num_shafts))
        self.loom_treadles.setText(
            str(loom.num_treadles) if loom.num_treadles else self.tr("0 (liftplan)")
        )
        self.loom_shed.setText(
            self.tr("Rising") if loom.shed_type is ShedType.RISING else self.tr("Sinking")
        )

    def file_text(self) -> str:
        """Whether the draft is saved, where the weaver can see it: saving is never
        reported only in the status bar (DECISIONS 2026-12-14)."""
        doc = self.window_.document
        if doc.path is None:
            return self.tr("Not saved yet")
        name = Path(doc.path).name
        if doc.dirty:
            return self.tr("{0}, with unsaved changes").format(name)
        return self.tr("Saved as {0}").format(name)

    def set_warnings(self, violations: list[Violation]) -> None:
        self.warnings.set_violations(violations)
        warnings, notes = self.warnings.counts()
        title = self.tr("Warnings")
        if warnings:
            title = self.tr("Warnings ({0})").format(warnings)
        elif notes:
            title = self.tr("Notes ({0})").format(notes)
        self.warnings_section.set_title(title)

    def _title_edited(self) -> None:
        doc = self.window_.document
        text = self.title_edit.text().strip()
        if text != doc.draft.meta.title:
            doc.execute(EditMeta(title=text, label="Rename draft"))


def _caption(text: str) -> QLabel:
    label = QLabel(text)
    label.setProperty("role", "caption")
    return label
