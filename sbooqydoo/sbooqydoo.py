#!/usr/bin/env python3
"""Sbooqydoo — bookmark cleanup, analysis and report workspace."""
from __future__ import annotations

from datetime import datetime
from pathlib import Path
from threading import Event
import faulthandler
import html
import os
import shutil
import sys
import tempfile
import traceback

from PyQt6.QtCore import QSettings, QSize, Qt, QThread, QTimer, QUrl, pyqtSignal
from PyQt6.QtGui import QAction, QActionGroup, QDesktopServices, QDragEnterEvent, QDropEvent, QIcon, QIntValidator, QKeySequence, QPixmap
from PyQt6.QtWidgets import (
    QApplication,
    QAbstractItemView,
    QBoxLayout,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSpinBox,
    QSplitter,
    QStatusBar,
    QStyle,
    QTabWidget,
    QToolButton,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from .bookmark_engine import (
    ALIVE_REPORT_NAME,
    COMBINED_REPORT_NAME,
    DEAD_REPORT_NAME,
    REPORT_MODE_COMBINED,
    REPORT_MODE_SPLIT,
    BookmarkChecker,
    classify_input_file,
    domain_from_url,
    errno_explanation,
    find_duplicate_groups,
    is_analysis_report,
    load_analysis_reports,
    validate_bookmark_file,
    write_results_csv,
)

APP_NAME = "Sbooqydoo"
APP_ID = "sbooqydoo"
APP_VERSION = "0.1.5"
ORGANISATION = "brunonlinespace"
DESKTOP_ID = "io.github.brunonlinespace.sbooqydoo"
RIBBON_BUTTON_SIZE = 52
RIBBON_ICON_SIZE = 32
DEFAULT_REPORT_FOLDER = Path.home() / "Downloads" / "Sbooqydoo"
CONFIG_DIRECTORY = Path.home() / ".config" / ORGANISATION / "sbooqydoo"
CONFIG_FILE = CONFIG_DIRECTORY / "sbooqydoo.conf"
SPOOKYLINDO_CONFIG_FILE = Path.home() / ".config" / ORGANISATION / "spookylindo" / "spookylindo.conf"
SBOOKYPAD_CONFIG_FILE = Path.home() / ".config" / ORGANISATION / "sbookypad" / "sbookypad.conf"
BOOKMARKCHECKER_LEGACY_CONFIG_FILE = Path.home() / ".config" / ORGANISATION / "bookmarkchecker-experimental" / "bookmarkchecker.conf"
LEGACY_CONFIG_CANDIDATES = (SPOOKYLINDO_CONFIG_FILE, SBOOKYPAD_CONFIG_FILE, BOOKMARKCHECKER_LEGACY_CONFIG_FILE)

PROGRAM_DIR = Path(__file__).resolve().parent
ASSET_DIR = PROGRAM_DIR / "assets"
APP_ICON = ASSET_DIR / "sbooqydoo.png"
CRASH_LOG = CONFIG_DIRECTORY / "sbooqydoo-crash.log"
RESULT_DATA_ROLE = int(Qt.ItemDataRole.UserRole) + 20


def _migrate_legacy_preferences_if_needed() -> bool:
    """Copy the first compatible predecessor preference file once, leaving it untouched."""
    if CONFIG_FILE.exists():
        return False
    source = next((path for path in LEGACY_CONFIG_CANDIDATES if path.is_file()), None)
    if source is None:
        return False
    try:
        CONFIG_DIRECTORY.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, CONFIG_FILE)
    except OSError:
        return False
    return True


class BookmarkThread(QThread):
    """Own one long-running bookmark check; GUI dialogs remain on the main thread."""

    log_line = pyqtSignal(str)
    progress = pyqtSignal(dict)
    result_ready = pyqtSignal(dict)

    def __init__(self, source_file: str | list[str] | tuple[str, ...], folder: str, workers: int, report_mode: str, parent=None) -> None:
        super().__init__(parent)
        self.source_file = source_file
        self.folder = folder
        self.workers = workers
        self.report_mode = report_mode
        self.stop_event = Event()
        self.summary: dict | None = None
        self.error_message = ""

    def stop(self) -> None:
        self.stop_event.set()

    def run(self) -> None:
        try:
            checker = BookmarkChecker(
                self.source_file,
                self.folder,
                max_workers=self.workers,
                report_mode=self.report_mode,
            )
            summary = checker.check(
                stop_event=self.stop_event,
                on_log=self.log_line.emit,
                on_progress=lambda value: self.progress.emit(value.to_dict()),
                on_result=lambda value: self.result_ready.emit(value.to_dict()),
            )
            self.summary = summary.to_dict()
        except Exception as exc:  # displayed by the GUI after thread cleanup
            self.error_message = str(exc)


class SbooqydooWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self._legacy_preferences_imported = _migrate_legacy_preferences_if_needed()
        self._config_existed_at_start = CONFIG_FILE.is_file()
        CONFIG_DIRECTORY.mkdir(parents=True, exist_ok=True)
        self.config_directory = CONFIG_DIRECTORY
        self.config_file = CONFIG_FILE
        self.settings = QSettings(str(self.config_file), QSettings.Format.IniFormat)
        self.worker: BookmarkThread | None = None
        self._close_when_worker_finishes = False
        self.layout_mode = 1
        self.default_tab_index = 0
        self.report_folder = str(DEFAULT_REPORT_FOLDER)
        self.report_mode = REPORT_MODE_COMBINED
        self.shortcuts_dialog: QDialog | None = None
        self.code_guide_dialog: QDialog | None = None
        self.about_dialog: QDialog | None = None
        self._preserved_count = 0
        self._lost_count = 0
        self._lost_groups: dict[str, QTreeWidgetItem] = {}
        self._error_groups: dict[str, QTreeWidgetItem] = {}
        self._imported_report_paths: tuple[Path, ...] = ()
        self._imported_results: list[dict] = []
        self._current_results: list[dict] = []
        self._result_filter_timer = QTimer(self)
        self._result_filter_timer.setSingleShot(True)
        self._result_filter_timer.setInterval(180)
        self._result_filter_timer.timeout.connect(self._filter_result_tree)
        session_log = tempfile.NamedTemporaryFile(prefix="sbooqydoo-", suffix="-events.log", delete=False)
        session_log.close()
        self._session_log_path = Path(session_log.name)

        self.setWindowTitle(APP_NAME)
        self.setAcceptDrops(True)
        if APP_ICON.is_file():
            self.setWindowIcon(QIcon(str(APP_ICON)))
        self.resize(1080, 720)
        self.setMinimumSize(760, 520)
        self._build_ui()
        self._restore_settings()
        self._set_running(False)
        self._set_progress_idle()

    # ---------- UI ----------
    def _build_ui(self) -> None:
        central = QWidget(self)
        central.setObjectName("centralWidget")
        self.setCentralWidget(central)
        self.main_layout = QVBoxLayout(central)
        self.main_layout.setContentsMargins(6, 6, 6, 6)
        self.main_layout.setSpacing(6)

        self.app_menu_bar = self.menuBar()
        self.app_menu_bar.clear()
        self._make_file_menu()
        self._make_view_menu()
        self._make_bookmarks_menu()
        self._make_help_menu()

        self.workspace_host = QWidget(central)
        self.workspace_host.setObjectName("workflowWorkspace")
        self.workspace_layout = QBoxLayout(QBoxLayout.Direction.TopToBottom, self.workspace_host)
        self.workspace_layout.setContentsMargins(0, 0, 0, 0)
        self.workspace_layout.setSpacing(6)
        self.main_layout.addWidget(self.workspace_host, 1)

        self._build_retro_toolbar()
        self._build_split_target_host()
        self._build_log_panel()
        self.sidebar_splitter = QSplitter(Qt.Orientation.Horizontal, self.workspace_host)
        self.sidebar_splitter.setObjectName("workflowSidebarSplitter")
        self.sidebar_splitter.setChildrenCollapsible(False)
        self.sidebar_splitter.setHandleWidth(6)
        self.sidebar_splitter.hide()
        self.sidebar_width = 340
        self.sidebar_splitter.splitterMoved.connect(self._sidebar_splitter_moved)
        self._build_progress_strip()
        self._build_status_bar()

    def _build_retro_toolbar(self) -> None:
        """Build the text-first SOURCE → ACTION → REVIEW workflow panel.

        The inherited Sbookypad 0.1.x line used an icon-led toolbar. Sbooqydoo 0.1.5 deliberately
        makes the source type and next action explicit with text-first controls.
        """
        self.retro_toolbar = QFrame(self.centralWidget())
        self.retro_toolbar.setObjectName("sbooqydooWorkflowPanel")
        self.retro_toolbar.setFrameShape(QFrame.Shape.StyledPanel)
        self.retro_layout = QVBoxLayout(self.retro_toolbar)
        self.retro_layout.setContentsMargins(12, 10, 12, 10)
        self.retro_layout.setSpacing(8)
        self.workspace_layout.addWidget(self.retro_toolbar)

        source_heading = QLabel("1  SOURCE", self.retro_toolbar)
        source_heading.setObjectName("workflowSourceHeading")
        source_heading.setStyleSheet("font-weight: 600;")
        self.retro_layout.addWidget(source_heading)

        source_help = QLabel(
            "Choose a bookmark export to check online, or import a saved Sbooqydoo report to review offline. "
            "You can also drag and drop either kind anywhere in this window.",
            self.retro_toolbar,
        )
        source_help.setWordWrap(True)
        self.retro_layout.addWidget(source_help)

        source_buttons = QHBoxLayout()
        self.source_buttons_layout = source_buttons
        source_buttons.setSpacing(8)
        self.choose_bookmarks_button = QPushButton("Open Bookmark File…", self.retro_toolbar)
        self.choose_bookmarks_button.setObjectName("openBookmarkSourceButton")
        self.choose_bookmarks_button.clicked.connect(self.choose_target_file)
        self.import_saved_report_button = QPushButton("Import Saved Report(s)…", self.retro_toolbar)
        self.import_saved_report_button.setObjectName("importSavedReportButton")
        self.import_saved_report_button.clicked.connect(self.import_report)
        source_buttons.addWidget(self.choose_bookmarks_button)
        source_buttons.addWidget(self.import_saved_report_button)
        self.retro_layout.addLayout(source_buttons)

        source_row = QHBoxLayout()
        self.source_row_layout = source_row
        source_row.setSpacing(8)
        self.source_type_label = QLabel("NO SOURCE", self.retro_toolbar)
        self.source_type_label.setObjectName("sourceTypeLabel")
        self.source_type_label.setMinimumWidth(150)
        self.source_type_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.file_edit = QLineEdit(self.retro_toolbar)
        self.file_edit.setObjectName("targetFileEntry")
        self.file_edit.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.file_edit.setPlaceholderText("No source selected")
        self.file_edit.setClearButtonEnabled(True)
        self.file_edit.setAcceptDrops(False)
        self.file_edit.textEdited.connect(self._target_text_edited)
        self.file_edit.returnPressed.connect(self.start_check)
        source_row.addWidget(self.source_type_label)
        source_row.addWidget(self.file_edit)
        self.retro_layout.addLayout(source_row)

        self.source_direction_label = QLabel(
            "Bookmark file → run analysis → review results → save report.    Saved report → review now → optionally re-analyse later.",
            self.retro_toolbar,
        )
        self.source_direction_label.setObjectName("sourceDirectionLabel")
        self.source_direction_label.setWordWrap(True)
        self.retro_layout.addWidget(self.source_direction_label)

        action_heading = QLabel("2  ACTION", self.retro_toolbar)
        action_heading.setObjectName("workflowActionHeading")
        action_heading.setStyleSheet("font-weight: 600;")
        self.retro_layout.addWidget(action_heading)

        action_row = QHBoxLayout()
        self.action_row_layout = action_row
        action_row.setSpacing(8)
        self.check_toggle_button = QPushButton("Select a source first", self.retro_toolbar)
        self.check_toggle_button.setObjectName("bookmarkStartStopButton")
        self.check_toggle_button.setMinimumWidth(190)
        self.check_toggle_button.clicked.connect(self._toggle_check)
        self.duplicates_button = QPushButton("Find Duplicates by URL", self.retro_toolbar)
        self.duplicates_button.clicked.connect(self.find_duplicates)
        self.extract_button = QPushButton("Extract / Export Results…", self.retro_toolbar)
        self.extract_button.clicked.connect(self.extract_results)
        self.extract_button.setEnabled(False)
        action_row.addWidget(self.check_toggle_button)
        action_row.addWidget(self.duplicates_button)
        action_row.addWidget(self.extract_button)
        self.retro_layout.addLayout(action_row)

        options_row = QHBoxLayout()
        self.options_row_layout = options_row
        options_row.setSpacing(8)
        options_row.addWidget(QLabel("Workers:", self.retro_toolbar))
        self.speed_combo = QComboBox(self.retro_toolbar)
        self.speed_combo.setObjectName("workersCombo")
        self.speed_combo.setEditable(True)
        self.speed_combo.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        self.speed_combo.addItems(["1", "2", "4", "6", "8", "10", "12", "16", "20", "24", "28", "32"])
        self.speed_combo.setFixedWidth(72)
        speed_edit = self.speed_combo.lineEdit()
        if speed_edit is not None:
            speed_edit.setValidator(QIntValidator(1, 32, self.speed_combo))
            speed_edit.setAlignment(Qt.AlignmentFlag.AlignCenter)
            speed_edit.setMaxLength(2)
        options_row.addWidget(self.speed_combo)

        options_row.addSpacing(14)
        options_row.addWidget(QLabel("New report delivery:", self.retro_toolbar))
        self.delivery_combo = QComboBox(self.retro_toolbar)
        self.delivery_combo.addItem(f"Combined — {COMBINED_REPORT_NAME}", REPORT_MODE_COMBINED)
        self.delivery_combo.addItem(f"Separate — {DEAD_REPORT_NAME} + {ALIVE_REPORT_NAME}", REPORT_MODE_SPLIT)
        self.delivery_combo.currentIndexChanged.connect(self._delivery_combo_changed)
        self.delivery_combo.setMinimumWidth(270)
        options_row.addWidget(self.delivery_combo)

        options_row.addSpacing(14)
        self.reports_folder_label = QLabel("Reports folder:", self.retro_toolbar)
        self.reports_folder_label.setWordWrap(True)
        options_row.addWidget(self.reports_folder_label)
        self.change_reports_folder_button = QPushButton("Change…", self.retro_toolbar)
        self.change_reports_folder_button.clicked.connect(self.choose_report_folder)
        self.open_reports_folder_button = QPushButton("Open Folder", self.retro_toolbar)
        self.open_reports_folder_button.clicked.connect(self.open_report_folder)
        options_row.addWidget(self.change_reports_folder_button)
        options_row.addWidget(self.open_reports_folder_button)
        self.retro_layout.addLayout(options_row)

        # Compatibility hosts retained for old layout settings, but intentionally
        # unused in the Sbooqydoo 0.1.5 text-first workspace.
        self.inline_target_host = QWidget(self.retro_toolbar)
        self.inline_target_layout = QHBoxLayout(self.inline_target_host)
        self.inline_target_host.hide()
        self.target_controls = QWidget(self.inline_target_host)

    def _build_target_controls(self, parent: QWidget, host_layout: QHBoxLayout) -> None:
        # Kept only as a compatibility shim for code/settings from the stable line.
        return

    def _sync_check_toggle_button(self, running: bool) -> None:
        if running:
            self.check_toggle_button.setText("Stop Checking")
            self.check_toggle_button.setEnabled(True)
            return
        if self._imported_report_paths:
            self.check_toggle_button.setText("Re-analyse Saved Report(s)")
            self.check_toggle_button.setEnabled(True)
        elif self.file_edit.text().strip():
            self.check_toggle_button.setText("Run Bookmark File")
            self.check_toggle_button.setEnabled(True)
        else:
            self.check_toggle_button.setText("Select a source first")
            self.check_toggle_button.setEnabled(False)

    def _toggle_check(self) -> None:
        if self.worker and self.worker.isRunning():
            self.stop_check()
        else:
            self.start_check()

    def _delivery_combo_changed(self, index: int) -> None:
        mode = self.delivery_combo.itemData(index)
        if mode in {REPORT_MODE_COMBINED, REPORT_MODE_SPLIT}:
            self.set_report_mode(str(mode))

    def _update_source_ui(self) -> None:
        if self._imported_report_paths:
            count = len(self._imported_report_paths)
            self.source_type_label.setText("SAVED REPORT" if count == 1 else f"SAVED REPORTS ×{count}")
            self.source_direction_label.setText(
                "Saved report loaded offline → review Results now. Use ‘Re-analyse Saved Report(s)’ only when you want fresh network checks."
            )
        elif self.file_edit.text().strip():
            label = "BOOKMARK SOURCE"
            try:
                path = Path(self.file_edit.text().strip()).expanduser()
                kind = classify_input_file(path) if path.is_file() else ""
                if kind == "html":
                    label = "BOOKMARKS · HTML"
                elif kind == "bookmark_csv":
                    label = "BOOKMARKS · CSV"
            except (ValueError, OSError):
                pass
            self.source_type_label.setText(label)
            self.source_direction_label.setText(
                "Bookmark source selected → Run Bookmark File → review Results → Sbooqydoo writes the selected report delivery format."
            )
        else:
            self.source_type_label.setText("NO SOURCE")
            self.source_direction_label.setText(
                "Bookmark file → run analysis → review results → save report.    Saved report → review now → optionally re-analyse later."
            )
        running = bool(self.worker and self.worker.isRunning())
        has_source = bool(self._imported_report_paths or self.file_edit.text().strip())
        if hasattr(self, "duplicates_button"):
            self.duplicates_button.setEnabled((not running) and has_source)
        if hasattr(self, "extract_button"):
            self.extract_button.setEnabled((not running) and bool(self._current_results))
        if hasattr(self, "start_action"):
            self.start_action.setEnabled((not running) and bool(self.file_edit.text().strip()) and not bool(self._imported_report_paths))
        if hasattr(self, "reanalyse_report_action"):
            self.reanalyse_report_action.setEnabled((not running) and bool(self._imported_report_paths))
        if hasattr(self, "find_duplicates_action"):
            self.find_duplicates_action.setEnabled((not running) and has_source)
        self._sync_check_toggle_button(running)

    def _build_split_target_host(self) -> None:
        self.split_target_host = QFrame(self.centralWidget())
        self.split_target_host.setObjectName("legacySplitTargetHost")
        self.split_target_layout = QHBoxLayout(self.split_target_host)
        self.split_target_host.hide()

    def _place_target_controls(self, *, split: bool) -> None:
        # The Sbooqydoo 0.1.5 workflow uses one fixed source/action panel.
        self.split_target_host.hide()
        self.inline_target_host.hide()

    def _build_log_panel(self) -> None:
        self.log_frame = QFrame(self)
        self.log_frame.setObjectName("eventLogPanel")
        self.log_frame.setFrameShape(QFrame.Shape.StyledPanel)
        layout = QVBoxLayout(self.log_frame)
        layout.setContentsMargins(6, 6, 6, 6)
        layout.setSpacing(4)

        review_heading = QLabel("3  REVIEW", self.log_frame)
        review_heading.setObjectName("workflowReviewHeading")
        review_heading.setStyleSheet("font-weight: 600;")
        layout.addWidget(review_heading)
        self.log_tabs = QTabWidget(self.log_frame)
        self.log_tabs.setObjectName("eventLogTabs")

        self.log = QPlainTextEdit(self.log_tabs)
        self.log.setReadOnly(True)
        self.log.setAcceptDrops(False)
        self.log.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.log.setPlaceholderText("Bookmark-check events will appear here.")
        self.log.document().setMaximumBlockCount(5000)
        self.log_tabs.addTab(self.log, "Event Log")

        self.error_page = QWidget(self.log_tabs)
        error_layout = QVBoxLayout(self.error_page)
        error_layout.setContentsMargins(4, 4, 4, 4)
        error_layout.setSpacing(4)
        error_hint = QLabel(
            "Technical failures are grouped and sorted by errno. Negative errnos such as -2 usually come from DNS/name resolution.",
            self.error_page,
        )
        error_hint.setWordWrap(True)
        error_layout.addWidget(error_hint)
        self.error_tree = QTreeWidget(self.error_page)
        self.error_tree.setColumnCount(4)
        self.error_tree.setAcceptDrops(False)
        self.error_tree.setHeaderLabels(["Errno / Type", "Meaning", "URL", "Detail"])
        self.error_tree.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.error_tree.setUniformRowHeights(True)
        self.error_tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.error_tree.customContextMenuRequested.connect(lambda point: self._show_tree_context_menu(self.error_tree, point))
        self.error_tree.setColumnWidth(0, 150)
        self.error_tree.setColumnWidth(1, 340)
        self.error_tree.setColumnWidth(2, 420)
        error_layout.addWidget(self.error_tree, 1)
        self.log_tabs.addTab(self.error_page, "Errors")

        self.summary_page = QWidget(self.log_tabs)
        summary_layout = QVBoxLayout(self.summary_page)
        summary_layout.setContentsMargins(4, 4, 4, 4)
        summary_layout.setSpacing(4)
        summary_hint = QLabel(
            "Review preserved, lost and duplicate bookmarks here. Lost links are grouped by HTTP code; use Help → HTTP / Errno Code Guide for explanations.",
            self.summary_page,
        )
        summary_hint.setWordWrap(True)
        summary_layout.addWidget(summary_hint)

        self.result_search = QLineEdit(self.summary_page)
        self.result_search.setObjectName("bookmarkSummarySearch")
        self.result_search.setAcceptDrops(False)
        self.result_search.setPlaceholderText("Search preserved, lost, or duplicate links…")
        self.result_search.setClearButtonEnabled(True)
        self.result_search.setAccessibleName("Search bookmark summary")
        self.result_search.textChanged.connect(self._schedule_result_filter)
        summary_layout.addWidget(self.result_search)

        self.result_tree = QTreeWidget(self.summary_page)
        self.result_tree.setObjectName("bookmarkSummaryTree")
        self.result_tree.setAcceptDrops(False)
        self.result_tree.setColumnCount(7)
        self.result_tree.setHeaderLabels(["Name", "Organisation", "Domain", "URL", "Result", "Code", "Meaning"])
        self.result_tree.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.result_tree.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.result_tree.setUniformRowHeights(True)
        self.result_tree.setSortingEnabled(False)
        self.result_tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.result_tree.customContextMenuRequested.connect(lambda point: self._show_tree_context_menu(self.result_tree, point))
        self.result_tree.setColumnWidth(0, 230)
        self.result_tree.setColumnWidth(1, 190)
        self.result_tree.setColumnWidth(2, 190)
        self.result_tree.setColumnWidth(3, 380)
        self.result_tree.setColumnWidth(4, 90)
        self.result_tree.setColumnWidth(5, 100)
        self.result_tree.setColumnWidth(6, 330)
        summary_layout.addWidget(self.result_tree, 1)
        self.log_tabs.addTab(self.summary_page, "Bookmark Summary")

        # Present the workflow in task order: Results first, technical detail second, activity last.
        for index in reversed(range(self.log_tabs.count())):
            self.log_tabs.removeTab(index)
        self.log_tabs.addTab(self.summary_page, "Results")
        self.log_tabs.addTab(self.error_page, "Errors")
        self.log_tabs.addTab(self.log, "Activity")
        self._reset_result_tree()
        self._reset_error_tree()

        layout.addWidget(self.log_tabs, 1)
        self.workspace_layout.addWidget(self.log_frame, 1)

    def _build_progress_strip(self) -> None:
        self.progress_frame = QFrame(self.centralWidget())
        self.progress_frame.setObjectName("bookmarkProgressStrip")
        progress_layout = QHBoxLayout(self.progress_frame)
        progress_layout.setContentsMargins(4, 0, 4, 0)
        progress_layout.setSpacing(8)
        self.progress_label = QLabel("Progress", self.progress_frame)
        self.busy_bar = QProgressBar(self.progress_frame)
        self.busy_bar.setObjectName("bookmarkProgressBar")
        self.busy_bar.setTextVisible(False)
        self.busy_bar.setRange(0, 1)
        self.busy_bar.setValue(0)
        self.busy_bar.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.busy_bar.setMaximumHeight(16)
        progress_layout.addWidget(self.progress_label)
        progress_layout.addWidget(self.busy_bar, 1)
        self.main_layout.addWidget(self.progress_frame)

    def _build_status_bar(self) -> None:
        status = QStatusBar(self)
        self.setStatusBar(status)
        self.status_message = QLabel("Ready", status)
        self.preserved_count = QLabel("Preserved: 0", status)
        self.lost_count = QLabel("Lost: 0", status)
        self.error_count = QLabel("Errors: 0", status)
        self.duplicate_count = QLabel("Duplicates: 0", status)
        status.addWidget(self.status_message, 1)
        status.addPermanentWidget(self.preserved_count)
        status.addPermanentWidget(self.lost_count)
        status.addPermanentWidget(self.error_count)
        status.addPermanentWidget(self.duplicate_count)


    # ---------- Menus/actions ----------
    def _action(self, text: str, slot, shortcut: str | None = None, *, checkable=False) -> QAction:
        action = QAction(text, self)
        action.setCheckable(checkable)
        if shortcut:
            action.setShortcut(QKeySequence(shortcut))
        action.triggered.connect(slot)
        return action

    def _make_file_menu(self) -> None:
        menu = self.app_menu_bar.addMenu("&File")
        self.choose_target_action = self._action("Open Bookmark File…", self.choose_target_file, "Ctrl+N")
        self.import_report_action = self._action("Import Saved Report(s)…", self.import_report, "Ctrl+I")
        self.open_folder_action = self._action("Open Reports Folder", self.open_report_folder, "Ctrl+O")
        self.choose_folder_action = self._action("Choose Reports Folder…", self.choose_report_folder, "Ctrl+Shift+O")
        self.exit_action = self._action("Exit", self.close, "Ctrl+Q")

        menu.addAction(self.choose_target_action)
        menu.addSeparator()
        reports_menu = menu.addMenu("Analysis Reports")
        reports_menu.addAction(self.import_report_action)
        reports_menu.addSeparator()
        reports_menu.addAction(self.open_folder_action)
        reports_menu.addAction(self.choose_folder_action)
        menu.addSeparator()
        menu.addAction(self.exit_action)

    def _make_bookmarks_menu(self) -> None:
        menu = self.app_menu_bar.addMenu("&Analyse")
        self.workers_action = self._action("Workers…", self.show_workers_dialog)
        self.start_action = self._action("Run Bookmark File", self.start_check, "F5")
        self.stop_action = self._action("Stop Check", self.stop_check, "Shift+F5")
        self.find_duplicates_action = self._action("Find Duplicates by URL", self.find_duplicates, "Ctrl+D")
        self.reanalyse_report_action = self._action("Re-analyse Saved Report(s)", self.reanalyse_imported_report, "Ctrl+R")
        self.reanalyse_report_action.setEnabled(False)
        self.extract_results_action = self._action("Extract / Export Results…", self.extract_results, "Ctrl+Shift+E")
        self.extract_results_action.setEnabled(False)
        self.clear_log_action = self._action("Clear Activity Log", self.clear_log, "Ctrl+Del")
        self.export_log_action = self._action("Export Activity Log…", self.export_event_log, "Ctrl+E")

        menu.addAction(self.start_action)
        menu.addAction(self.reanalyse_report_action)
        menu.addAction(self.stop_action)
        menu.addSeparator()
        menu.addAction(self.find_duplicates_action)
        menu.addAction(self.extract_results_action)
        menu.addSeparator()
        menu.addAction(self.workers_action)
        delivery_menu = menu.addMenu("CSV Delivery")
        self.report_mode_group = QActionGroup(self)
        self.report_mode_group.setExclusive(True)
        self.combined_report_action = QAction(f"Combined — {COMBINED_REPORT_NAME} (default)", self, checkable=True)
        self.split_report_action = QAction(f"Separate — {DEAD_REPORT_NAME} + {ALIVE_REPORT_NAME}", self, checkable=True)
        self.combined_report_action.triggered.connect(lambda _checked=False: self.set_report_mode(REPORT_MODE_COMBINED))
        self.split_report_action.triggered.connect(lambda _checked=False: self.set_report_mode(REPORT_MODE_SPLIT))
        self.report_mode_group.addAction(self.combined_report_action)
        self.report_mode_group.addAction(self.split_report_action)
        delivery_menu.addAction(self.combined_report_action)
        delivery_menu.addAction(self.split_report_action)
        self.combined_report_action.setChecked(True)
        menu.addSeparator()
        menu.addAction(self.clear_log_action)
        menu.addAction(self.export_log_action)

    def _make_view_menu(self) -> None:
        menu = self.app_menu_bar.addMenu("&View")
        self.show_status_action = self._action("Status Bar", self.toggle_status_bar, checkable=True)
        self.show_status_action.setChecked(True)
        menu.addAction(self.show_status_action)
        menu.addSeparator()

        default_tab_menu = menu.addMenu("Default")
        self.default_tab_action_group = QActionGroup(self)
        self.default_tab_action_group.setExclusive(True)
        self.default_tab_actions: dict[int, QAction] = {}
        for index, label in enumerate(("Results", "Errors", "Activity")):
            action = QAction(label, self, checkable=True)
            action.setData(index)
            action.triggered.connect(lambda _checked=False, selected=index: self.set_default_tab(selected))
            self.default_tab_action_group.addAction(action)
            default_tab_menu.addAction(action)
            self.default_tab_actions[index] = action
        self.default_tab_actions[0].setChecked(True)

        layout_menu = menu.addMenu("Layout")
        self.layout_action_group = QActionGroup(self)
        self.layout_action_group.setExclusive(True)
        self.layout_actions: dict[int, QAction] = {}
        layout_labels = {
            1: "Workflow Panel — Top",
            2: "Workflow Panel — Bottom",
            3: "Workflow Panel — Left",
            4: "Workflow Panel — Right",
        }
        for mode, label in layout_labels.items():
            if mode == 3:
                layout_menu.addSeparator()
            action = QAction(label, self, checkable=True)
            action.setData(mode)
            action.triggered.connect(lambda _checked=False, selected=mode: self.set_layout_mode(selected))
            self.layout_action_group.addAction(action)
            layout_menu.addAction(action)
            self.layout_actions[mode] = action
        self.layout_actions[1].setChecked(True)

    def _make_help_menu(self) -> None:
        menu = self.app_menu_bar.addMenu("&Help")
        self.documentation_action = self._action("Documentation", self.show_documentation, "F1")
        self.code_guide_action = self._action("HTTP / Errno Code Guide", self.show_code_guide)
        self.shortcuts_action = self._action("Keyboard Shortcuts", self.show_keyboard_shortcuts, "Ctrl+Shift+/")
        self.about_action = self._action(f"About {APP_NAME}", self.show_about)
        self.about_action.setMenuRole(QAction.MenuRole.AboutRole)
        menu.addAction(self.documentation_action)
        menu.addSeparator()
        menu.addAction(self.code_guide_action)
        menu.addAction(self.shortcuts_action)
        menu.addSeparator()
        menu.addAction(self.about_action)

    def set_layout_mode(self, mode: int) -> None:
        if mode not in (1, 2, 3, 4):
            mode = 1
        self.layout_mode = mode
        action = self.layout_actions.get(mode)
        if action is not None and not action.isChecked():
            action.setChecked(True)
        self.apply_layout_mode()
        self._save_settings()

    def _sidebar_splitter_moved(self, _position: int, _index: int) -> None:
        """Remember the user-selected workflow-sidebar width."""
        if self.layout_mode not in (3, 4) or not self.sidebar_splitter.isVisible():
            return
        width = self.retro_toolbar.width()
        if width >= 220:
            self.sidebar_width = width

    def _apply_sidebar_width(self) -> None:
        """Apply the remembered sidebar width after the splitter has geometry."""
        if self.layout_mode not in (3, 4) or not self.sidebar_splitter.isVisible():
            return
        available = max(1, self.sidebar_splitter.width() - self.sidebar_splitter.handleWidth())
        maximum_sidebar = max(240, available - 320)
        sidebar = max(240, min(int(self.sidebar_width), maximum_sidebar))
        review = max(320, available - sidebar)
        if self.layout_mode == 3:
            self.sidebar_splitter.setSizes([sidebar, review])
        else:
            self.sidebar_splitter.setSizes([review, sidebar])

    def apply_layout_mode(self) -> None:
        """Arrange the workflow panel around the review workspace.

        Top/bottom keep the compact horizontal controls. Left/right use one
        continuous top-aligned workflow stack inside a user-resizable splitter.
        """
        self.workspace_layout.removeWidget(self.sidebar_splitter)
        self.sidebar_splitter.hide()
        for widget in (self.retro_toolbar, self.log_frame):
            self.workspace_layout.removeWidget(widget)
            if widget.parent() is self.sidebar_splitter:
                widget.setParent(self.workspace_host)
        self.split_target_host.hide()
        self.inline_target_host.hide()

        sidebar = self.layout_mode in (3, 4)
        self.source_buttons_layout.setDirection(
            QBoxLayout.Direction.TopToBottom if sidebar else QBoxLayout.Direction.LeftToRight
        )
        self.source_buttons_layout.setSpacing(6 if sidebar else 8)
        self.source_row_layout.setDirection(
            QBoxLayout.Direction.TopToBottom if sidebar else QBoxLayout.Direction.LeftToRight
        )
        self.source_row_layout.setSpacing(3 if sidebar else 8)
        if sidebar:
            self.source_type_label.setMinimumWidth(0)
            self.source_type_label.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        else:
            self.source_type_label.setMinimumWidth(150)
            self.source_type_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.action_row_layout.setDirection(
            QBoxLayout.Direction.TopToBottom if sidebar else QBoxLayout.Direction.LeftToRight
        )
        self.options_row_layout.setDirection(
            QBoxLayout.Direction.TopToBottom if sidebar else QBoxLayout.Direction.LeftToRight
        )
        # Nested row stretches become large vertical gaps when a row is rotated.
        # Keep all workflow sections as one uninterrupted top-aligned stack.
        self.retro_layout.setAlignment(Qt.AlignmentFlag.AlignTop)

        if sidebar:
            self.workspace_layout.setDirection(QBoxLayout.Direction.TopToBottom)
            self.retro_toolbar.setMinimumWidth(240)
            self.retro_toolbar.setMaximumWidth(16777215)
            self.retro_toolbar.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Expanding)
            self.delivery_combo.setMinimumWidth(0)
            self.delivery_combo.setMaximumWidth(16777215)
            self.log_frame.setMinimumWidth(320)

            if self.layout_mode == 3:
                self.sidebar_splitter.addWidget(self.retro_toolbar)
                self.sidebar_splitter.addWidget(self.log_frame)
                self.sidebar_splitter.setStretchFactor(0, 0)
                self.sidebar_splitter.setStretchFactor(1, 1)
            else:
                self.sidebar_splitter.addWidget(self.log_frame)
                self.sidebar_splitter.addWidget(self.retro_toolbar)
                self.sidebar_splitter.setStretchFactor(0, 1)
                self.sidebar_splitter.setStretchFactor(1, 0)
            self.workspace_layout.addWidget(self.sidebar_splitter, 1)
            self.sidebar_splitter.show()
            QTimer.singleShot(0, self._apply_sidebar_width)
        else:
            self.workspace_layout.setDirection(QBoxLayout.Direction.TopToBottom)
            self.retro_toolbar.setMinimumWidth(0)
            self.retro_toolbar.setMaximumWidth(16777215)
            self.retro_toolbar.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
            self.delivery_combo.setMinimumWidth(270)
            self.delivery_combo.setMaximumWidth(16777215)
            self.log_frame.setMinimumWidth(0)
            if self.layout_mode == 2:
                self.workspace_layout.addWidget(self.log_frame, 1)
                self.workspace_layout.addWidget(self.retro_toolbar)
            else:
                self.workspace_layout.addWidget(self.retro_toolbar)
                self.workspace_layout.addWidget(self.log_frame, 1)

    def show_workers_dialog(self) -> None:
        dialog = QDialog(self)
        dialog.setWindowTitle(self._dialog_title("Workers"))
        dialog.setWindowIcon(self.windowIcon())
        dialog.setModal(True)
        dialog.setMinimumWidth(320)
        layout = QVBoxLayout(dialog)
        layout.setContentsMargins(20, 18, 20, 16)
        layout.setSpacing(10)
        layout.addWidget(QLabel("Concurrent bookmark checks (1–32):", dialog))
        spin = QSpinBox(dialog)
        spin.setRange(1, 32)
        spin.setValue(self._speed_value())
        spin.setAccelerated(True)
        spin.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(spin)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel, parent=dialog)
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        layout.addWidget(buttons)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self._set_speed_value(spin.value())
            self._save_settings()
            self.status_message.setText(f"Workers: {spin.value()}")

    # ---------- Bookmark checking ----------
    def start_check(self) -> None:
        if self.worker and self.worker.isRunning():
            return
        if self._imported_report_paths:
            self._start_check_sources(self._imported_report_paths, reanalysis=True)
            return
        try:
            source_file = validate_bookmark_file(self.file_edit.text())
        except ValueError as exc:
            QMessageBox.warning(self, self._dialog_title("Source File"), str(exc))
            self._focus_target_file()
            return
        self._start_check_sources((source_file,), reanalysis=False)

    def reanalyse_imported_report(self) -> None:
        if not self._imported_report_paths:
            QMessageBox.information(
                self,
                self._dialog_title("Re-analyse Report"),
                "Import a saved CSV analysis report first. Importing only restores/sorts the saved results; re-analysis is the explicit network-check step.",
            )
            return
        self._start_check_sources(self._imported_report_paths, reanalysis=True)

    def _start_check_sources(self, source_files: tuple[Path, ...] | list[Path], *, reanalysis: bool) -> None:
        if self.worker and self.worker.isRunning():
            return
        try:
            sources = tuple(validate_bookmark_file(item) for item in source_files)
        except ValueError as exc:
            QMessageBox.warning(self, self._dialog_title("Source File"), str(exc))
            return
        if not sources:
            return

        folder_text = self.report_folder.strip() or str(DEFAULT_REPORT_FOLDER)
        report_root = Path(folder_text).expanduser()
        try:
            report_root.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            QMessageBox.critical(self, self._dialog_title("Reports Folder"), f"Cannot create the selected reports folder:\n{exc}")
            return

        job_started_at = datetime.now()
        stem = job_started_at.strftime("%Y%m%d-%H%M%S")
        job_folder = report_root / stem
        try:
            for suffix in range(0, 100):
                candidate = report_root / (stem if suffix == 0 else f"{stem}-{suffix:02d}")
                try:
                    candidate.mkdir(parents=False, exist_ok=False)
                    job_folder = candidate
                    break
                except FileExistsError:
                    continue
            else:
                raise OSError("Could not allocate a unique report folder name.")
        except OSError as exc:
            QMessageBox.critical(self, self._dialog_title("Report Folder"), f"Cannot create the report folder:\n{exc}")
            return

        self.report_folder = str(report_root)
        if len(sources) == 1:
            self.file_edit.setText(str(sources[0]))
        self._save_settings()
        self.clear_log()
        self._reset_result_tree()
        self._reset_counts()
        self._current_results = []
        self.extract_results_action.setEnabled(False)
        self.extract_button.setEnabled(False)
        self._populate_duplicates(sources)
        self._append_log(f"{APP_NAME} {APP_VERSION}")
        if reanalysis:
            self._append_log(f"Re-analysing {len(sources)} imported report file(s).")
        self._append_log(f"Job folder: {job_folder}")
        delivery = COMBINED_REPORT_NAME if self.report_mode == REPORT_MODE_COMBINED else f"{DEAD_REPORT_NAME} + {ALIVE_REPORT_NAME}"
        self._append_log(f"CSV delivery: {delivery}")

        worker_sources: str | list[str]
        worker_sources = str(sources[0]) if len(sources) == 1 else [str(item) for item in sources]
        worker = BookmarkThread(worker_sources, str(job_folder), self._speed_value(), self.report_mode, self)
        self.worker = worker
        worker.log_line.connect(self._append_log)
        worker.progress.connect(self._update_progress)
        worker.result_ready.connect(self._add_result)
        worker.finished.connect(self._worker_finished)
        self._set_running(True)
        self._set_progress_running()
        worker.start()

    def stop_check(self) -> None:
        if self.worker and self.worker.isRunning():
            self.status_message.setText("Stopping…")
            self.stop_action.setEnabled(False)
            self.worker.stop()

    def _update_progress(self, summary: dict) -> None:
        checked = int(summary.get("checked", 0) or 0)
        total = int(summary.get("total", 0) or 0)
        preserved = int(summary.get("preserved", 0) or 0)
        lost = int(summary.get("lost", 0) or 0)
        errors = int(summary.get("errors", 0) or 0)
        duplicate_entries = int(summary.get("duplicate_entries", 0) or 0)
        self.preserved_count.setText(f"Preserved: {preserved}")
        self.lost_count.setText(f"Lost: {lost}")
        self.error_count.setText(f"Errors: {errors}")
        self.duplicate_count.setText(f"Duplicates: {duplicate_entries}")
        self.log_tabs.setTabText(1, f"Errors ({errors})" if errors else "Errors")
        self.log_tabs.setTabText(0, f"Results ({checked})" if checked else "Results")
        self.status_message.setText(f"Checked: {checked} / {total}   Preserved: {preserved}   Lost: {lost}")
        if total > 0:
            self.busy_bar.setRange(0, total)
            self.busy_bar.setValue(min(checked, total))

    def _worker_finished(self) -> None:
        worker = self.worker
        if worker is None:
            return
        summary = worker.summary
        error_message = worker.error_message
        self.worker = None
        self._set_running(False)
        worker.deleteLater()
        if self._close_when_worker_finishes:
            self._close_when_worker_finishes = False
            QTimer.singleShot(0, self.close)
            return
        if error_message:
            self._check_failed(error_message)
            return
        if summary is None:
            self._check_failed("The bookmark worker finished without returning a result.")
            return
        self._check_completed(summary)

    def _check_completed(self, summary: dict) -> None:
        self._update_progress(summary)
        self._filter_result_tree()
        self.extract_results_action.setEnabled(bool(self._current_results))
        self.extract_button.setEnabled(bool(self._current_results))
        stopped = bool(summary.get("stopped"))
        folder = summary.get("output_dir", self.report_folder)
        errors = int(summary.get("errors", 0) or 0)
        report_files = [Path(str(item)).name for item in summary.get("report_files", ())]
        if stopped:
            self.status_message.setText("Stopped")
            self._set_progress_idle()
            QMessageBox.information(
                self,
                self._dialog_title("Check Stopped"),
                "The bookmark check was stopped. Completed results were still written using the selected CSV delivery mode.",
            )
            return

        self.status_message.setText("Finished")
        self._set_progress_finished(summary)
        details = (
            "Bookmark check finished.\n\n"
            f"Total web bookmarks: {summary.get('total', 0)}\n"
            f"Preserved links: {summary.get('preserved', 0)}\n"
            f"Lost links: {summary.get('lost', 0)}\n"
            f"Duplicate URL groups: {summary.get('duplicate_groups', 0)}\n"
            f"Extra duplicate entries: {summary.get('duplicate_entries', 0)}\n"
            f"Skipped non-web entries: {summary.get('skipped', 0)}\n"
            f"Technical errors: {errors}\n"
        )
        if report_files:
            details += "\nCSV delivery: " + ", ".join(report_files) + "\n"
        if errors:
            details += "\nSee Errors for errno-sorted technical failures and explanations.\n"
        details += f"\nReport saved in:\n{folder}"
        QMessageBox.information(self, self._dialog_title("Finished"), details)

    def _check_failed(self, message: str) -> None:
        self.status_message.setText("Failed")
        self._set_progress_idle()
        self._append_log(f"Fatal error: {message}")
        QMessageBox.critical(self, self._dialog_title("Bookmark Check Failed"), message)

    def _set_running(self, running: bool) -> None:
        self.start_action.setEnabled((not running) and bool(self.file_edit.text().strip()) and not bool(self._imported_report_paths))
        self.stop_action.setEnabled(running)
        self.choose_folder_action.setEnabled(not running)
        self.choose_target_action.setEnabled(not running)
        self.import_report_action.setEnabled(not running)
        self.workers_action.setEnabled(not running)
        self.find_duplicates_action.setEnabled((not running) and bool(self._imported_report_paths or self.file_edit.text().strip()))
        self.reanalyse_report_action.setEnabled((not running) and bool(self._imported_report_paths))
        self.extract_results_action.setEnabled((not running) and bool(self._current_results))
        self.combined_report_action.setEnabled(not running)
        self.split_report_action.setEnabled(not running)
        self.file_edit.setEnabled(not running)
        self.speed_combo.setEnabled(not running)
        self.choose_bookmarks_button.setEnabled(not running)
        self.import_saved_report_button.setEnabled(not running)
        self.duplicates_button.setEnabled((not running) and bool(self._imported_report_paths or self.file_edit.text().strip()))
        self.extract_button.setEnabled((not running) and bool(self._current_results))
        self.change_reports_folder_button.setEnabled(not running)
        self.open_reports_folder_button.setEnabled(not running)
        self.delivery_combo.setEnabled(not running)
        self._sync_check_toggle_button(running)
        if running:
            self.status_message.setText("Checking bookmarks…")

    def _set_progress_running(self) -> None:
        self.busy_bar.setRange(0, 0)

    def _set_progress_finished(self, summary: dict | None = None) -> None:
        total = int((summary or {}).get("total", 1) or 1)
        checked = int((summary or {}).get("checked", total) or 0)
        self.busy_bar.setRange(0, total)
        self.busy_bar.setValue(min(checked, total))

    def _set_progress_idle(self) -> None:
        self.busy_bar.setRange(0, 1)
        self.busy_bar.setValue(0)

    # ---------- UI helpers ----------
    def _focus_target_file(self) -> None:
        self.file_edit.setFocus()
        self.file_edit.selectAll()

    def _speed_value(self) -> int:
        text = self.speed_combo.currentText().strip()
        try:
            value = int(text)
        except ValueError:
            value = min(10, max(4, (os.cpu_count() or 4) * 2))
        value = max(1, min(value, 32))
        if self.speed_combo.currentText() != str(value):
            self.speed_combo.setCurrentText(str(value))
        return value

    def _set_speed_value(self, value: object) -> None:
        try:
            workers = max(1, min(int(value), 32))
        except (TypeError, ValueError):
            workers = 10
        self.speed_combo.setCurrentText(str(workers))

    def _target_text_edited(self, _text: str) -> None:
        if self._imported_report_paths:
            self._imported_report_paths = ()
            self._imported_results = []
            self._current_results = []
            self.reanalyse_report_action.setEnabled(False)
            self.extract_results_action.setEnabled(False)
            self.file_edit.setToolTip("")
        self._update_source_ui()

    def _set_target_file(self, path: Path) -> None:
        try:
            resolved = validate_bookmark_file(path)
            kind = classify_input_file(resolved)
        except ValueError as exc:
            QMessageBox.warning(self, self._dialog_title("Source File"), str(exc))
            return
        if kind == "report_csv":
            self._load_report_paths((resolved,))
            return
        self._imported_report_paths = ()
        self._imported_results = []
        self._current_results = []
        self.reanalyse_report_action.setEnabled(False)
        self.extract_results_action.setEnabled(False)
        self.file_edit.setText(str(resolved))
        self.file_edit.setToolTip(str(resolved))
        label = "HTML bookmarks" if kind == "html" else "CSV bookmarks"
        self.status_message.setText(f"Bookmark source: {resolved} ({label})")
        self._update_source_ui()
        self._save_settings()

    def import_report(self) -> None:
        initial = Path(self.file_edit.text().strip()).expanduser() if self.file_edit.text().strip() else Path(self.report_folder).expanduser()
        if initial.is_file():
            initial = initial.parent
        selected, _ = QFileDialog.getOpenFileNames(
            self,
            self._dialog_title("Import Saved Report"),
            str(initial),
            "Bookmark Analysis Reports (*.csv);;CSV Files (*.csv);;All Files (*)",
        )
        if selected:
            self._load_report_paths(tuple(Path(item) for item in selected))

    def _load_report_paths(self, values: tuple[Path, ...] | list[Path]) -> None:
        try:
            results, paths = load_analysis_reports(values)
        except ValueError as exc:
            QMessageBox.warning(self, self._dialog_title("Import Saved Report"), str(exc))
            return
        if not results:
            QMessageBox.information(self, self._dialog_title("Import Saved Report"), "The selected report contains no HTTP(S) bookmark rows.")
            return

        self._imported_report_paths = paths
        self._imported_results = [item.to_dict() for item in results]
        self._current_results = list(self._imported_results)
        self.file_edit.setText(str(paths[0]))
        tooltip = "\n".join(str(path) for path in paths)
        self.file_edit.setToolTip(tooltip)
        self.reanalyse_report_action.setEnabled(True)
        self.clear_log()
        self._reset_result_tree()
        self._reset_counts()
        self.result_tree.setUpdatesEnabled(False)
        self.error_tree.setUpdatesEnabled(False)
        try:
            groups, _skipped = self._populate_duplicates(paths)
            for result in self._imported_results:
                self._add_result(result, record=False)
            self._filter_result_tree()
        finally:
            self.result_tree.setUpdatesEnabled(True)
            self.error_tree.setUpdatesEnabled(True)
            self.result_tree.viewport().update()
            self.error_tree.viewport().update()
        self.extract_results_action.setEnabled(True)
        self.extract_button.setEnabled(True)

        preserved = sum(1 for item in self._imported_results if item.get("status") == "Preserved")
        lost = len(self._imported_results) - preserved
        errors = sum(1 for item in self._imported_results if item.get("error"))
        extras = sum(len(group.bookmarks) - 1 for group in groups)
        summary = {
            "total": len(self._imported_results),
            "checked": len(self._imported_results),
            "preserved": preserved,
            "lost": lost,
            "errors": errors,
            "duplicate_entries": extras,
        }
        self._update_progress(summary)
        self._set_progress_finished(summary)
        self.status_message.setText(f"Imported report: {len(self._imported_results)} saved result(s) — no network check performed")
        self.log_tabs.setCurrentIndex(0)
        self._append_log(f"{APP_NAME} {APP_VERSION}")
        for path in paths:
            self._append_log(f"Imported report: {path}")
        self._append_log(f"Restored {len(self._imported_results)} saved result(s): {preserved} preserved, {lost} lost, {errors} technical error(s).")
        self._append_log("No network requests were made while importing the report.")
        self._append_log("Use Analyse → Re-analyse Saved Report(s) when you want to perform fresh checks.")
        self._update_source_ui()
        self._save_settings()

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:  # noqa: N802 - Qt API name
        urls = event.mimeData().urls() if event.mimeData().hasUrls() else []
        paths = [Path(url.toLocalFile()) for url in urls if url.isLocalFile()]
        if paths and all(path.suffix.lower() in {".html", ".htm", ".csv"} for path in paths):
            event.acceptProposedAction()
            return
        event.ignore()

    def dropEvent(self, event: QDropEvent) -> None:  # noqa: N802 - Qt API name
        urls = event.mimeData().urls() if event.mimeData().hasUrls() else []
        paths = [Path(url.toLocalFile()) for url in urls if url.isLocalFile()]
        if not paths:
            event.ignore()
            return
        try:
            kinds = [classify_input_file(path) for path in paths]
        except ValueError as exc:
            QMessageBox.warning(self, self._dialog_title("Dropped File"), str(exc))
            event.acceptProposedAction()
            return
        report_paths = [path for path, kind in zip(paths, kinds) if kind == "report_csv"]
        target_paths = [path for path, kind in zip(paths, kinds) if kind != "report_csv"]
        if report_paths and target_paths:
            QMessageBox.information(
                self,
                self._dialog_title("Dropped Files"),
                "Drop bookmark source files and saved analysis reports separately. Reports are restored offline; source files become the next check target.",
            )
        elif report_paths:
            self._load_report_paths(tuple(report_paths))
        elif len(target_paths) == 1:
            self._set_target_file(target_paths[0])
        else:
            QMessageBox.information(self, self._dialog_title("Dropped Files"), "Choose one raw bookmark HTML/CSV target at a time. Multiple saved report CSV files may be imported together.")
        event.acceptProposedAction()

    def choose_target_file(self) -> None:
        current = Path(self.file_edit.text().strip()).expanduser() if self.file_edit.text().strip() else Path.home()
        initial = current.parent if current.is_file() else current
        selected, _ = QFileDialog.getOpenFileName(
            self,
            self._dialog_title("Open Bookmark File"),
            str(initial),
            "Bookmark Sources (*.html *.htm *.csv);;HTML Bookmark Exports (*.html *.htm);;CSV Bookmark Exports (*.csv);;All Files (*)",
        )
        if selected:
            self._set_target_file(Path(selected))

    def choose_report_folder(self) -> None:
        initial = self.report_folder.strip() or str(Path.home() / "Downloads")
        selected = QFileDialog.getExistingDirectory(self, self._dialog_title("Choose Reports Folder"), initial)
        if selected:
            self.report_folder = selected
            self.reports_folder_label.setText(f"Reports folder: {selected}")
            self.reports_folder_label.setToolTip(selected)
            self.status_message.setText(f"Reports folder: {selected}")
            self._save_settings()

    def open_report_folder(self) -> None:
        folder = Path(self.report_folder.strip()).expanduser()
        if not folder.is_dir():
            QMessageBox.information(self, self._dialog_title("Reports Folder"), "Choose a valid reports folder first.")
            return
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder.resolve())))

    def clear_log(self) -> None:
        self.log.clear()
        self._reset_error_tree()
        self.log_tabs.setTabText(1, "Errors")
        try:
            self._session_log_path.write_text("", encoding="utf-8")
        except OSError:
            pass

    def export_event_log(self) -> None:
        default_dir = Path(self.report_folder).expanduser()
        if not default_dir.is_dir():
            default_dir = Path.home() / "Downloads"
        suggested = default_dir / "bookmark-checker-event-log.txt"
        selected, _ = QFileDialog.getSaveFileName(
            self,
            self._dialog_title("Export Activity Log"),
            str(suggested),
            "Text Files (*.txt);;Log Files (*.log);;All Files (*)",
        )
        if not selected:
            return
        try:
            shutil.copyfile(self._session_log_path, Path(selected).expanduser())
        except OSError as exc:
            QMessageBox.critical(self, self._dialog_title("Export Activity Log"), f"Could not export the Activity Log:\n{exc}")
            return
        self.status_message.setText(f"Activity Log exported: {selected}")

    def set_report_mode(self, mode: str) -> None:
        self.report_mode = mode if mode in {REPORT_MODE_COMBINED, REPORT_MODE_SPLIT} else REPORT_MODE_COMBINED
        self.combined_report_action.setChecked(self.report_mode == REPORT_MODE_COMBINED)
        self.split_report_action.setChecked(self.report_mode == REPORT_MODE_SPLIT)
        if hasattr(self, "delivery_combo"):
            target_index = 0 if self.report_mode == REPORT_MODE_COMBINED else 1
            if self.delivery_combo.currentIndex() != target_index:
                self.delivery_combo.blockSignals(True)
                self.delivery_combo.setCurrentIndex(target_index)
                self.delivery_combo.blockSignals(False)
        self._save_settings()
        delivery = COMBINED_REPORT_NAME if self.report_mode == REPORT_MODE_COMBINED else f"{DEAD_REPORT_NAME} + {ALIVE_REPORT_NAME}"
        self.status_message.setText(f"CSV delivery: {delivery}")

    def find_duplicates(self) -> None:
        if self._imported_report_paths:
            source_files: Path | tuple[Path, ...] = self._imported_report_paths
        else:
            try:
                source_files = validate_bookmark_file(self.file_edit.text())
            except ValueError as exc:
                QMessageBox.warning(self, self._dialog_title("Source File"), str(exc))
                return
        groups, _skipped = self._populate_duplicates(source_files)
        self.log_tabs.setCurrentIndex(0)
        if groups:
            extras = sum(len(group.bookmarks) - 1 for group in groups)
            self.status_message.setText(f"Duplicates: {len(groups)} URL group(s), {extras} extra entries")
        else:
            self.status_message.setText("No duplicate URLs found")

    def _reset_error_tree(self) -> None:
        if not hasattr(self, "error_tree"):
            return
        self.error_tree.clear()
        self._error_groups = {}

    @staticmethod
    def _insert_group_sorted(parent, group: QTreeWidgetItem, sort_key: tuple[int, int]) -> None:
        group.setData(0, Qt.ItemDataRole.UserRole, sort_key[0])
        group.setData(1, Qt.ItemDataRole.UserRole, sort_key[1])
        insert_at = parent.childCount() if isinstance(parent, QTreeWidgetItem) else parent.topLevelItemCount()
        count = parent.childCount() if isinstance(parent, QTreeWidgetItem) else parent.topLevelItemCount()
        for index in range(count):
            current = parent.child(index) if isinstance(parent, QTreeWidgetItem) else parent.topLevelItem(index)
            current_key = (
                int(current.data(0, Qt.ItemDataRole.UserRole) or 0),
                int(current.data(1, Qt.ItemDataRole.UserRole) or 0),
            )
            if sort_key < current_key:
                insert_at = index
                break
        if isinstance(parent, QTreeWidgetItem):
            parent.insertChild(insert_at, group)
        else:
            parent.insertTopLevelItem(insert_at, group)

    def _reset_result_tree(self) -> None:
        self.result_tree.clear()
        self._preserved_count = 0
        self._lost_count = 0
        self._lost_groups = {}
        self.preserved_group = QTreeWidgetItem(["Preserved Links (0)", "", "", "", "Preserved", "", "HTTP responses below 400."])
        self.lost_group = QTreeWidgetItem(["Lost Links (0)", "", "", "", "Lost", "", "HTTP 400+ first, then Timeout and Generic Error."])
        self.duplicates_group = QTreeWidgetItem(["Duplicates by URL (0 groups)", "", "", "", "Duplicate", "", "Exact exported URL appears more than once."])
        self.result_tree.addTopLevelItem(self.preserved_group)
        self.result_tree.addTopLevelItem(self.lost_group)
        self.result_tree.addTopLevelItem(self.duplicates_group)
        self.preserved_group.setExpanded(True)
        self.lost_group.setExpanded(True)
        self.duplicates_group.setExpanded(True)

    def _populate_duplicates(self, source_file: Path | tuple[Path, ...] | list[Path]):
        groups, skipped = find_duplicate_groups(source_file)
        self.duplicates_group.takeChildren()
        extras = 0
        for group in groups:
            extras += len(group.bookmarks) - 1
            domain = domain_from_url(group.url)
            url_item = QTreeWidgetItem([f"{len(group.bookmarks)} copies", "", domain, group.url, "Duplicate", "", "Exact same exported URL."])
            url_item.setData(0, Qt.ItemDataRole.UserRole, f"{group.url} {domain} duplicate")
            url_item.setData(0, RESULT_DATA_ROLE, {"name": f"{len(group.bookmarks)} copies", "url": group.url, "domain": domain, "status": "Duplicate"})
            for bookmark in group.bookmarks:
                child = QTreeWidgetItem([bookmark.name, "", domain, bookmark.url, "Duplicate", "", "Same URL as another bookmark entry."])
                child.setData(0, Qt.ItemDataRole.UserRole, f"{bookmark.name}\n{bookmark.url}\n{domain}\nduplicate")
                child.setData(0, RESULT_DATA_ROLE, {"name": bookmark.name, "url": bookmark.url, "domain": domain, "status": "Duplicate"})
                url_item.addChild(child)
            self.duplicates_group.addChild(url_item)
        self.duplicates_group.setText(0, f"Duplicates by URL ({len(groups)} groups / {extras} extra)")
        self._schedule_result_filter()
        return groups, skipped

    def _add_error_result(self, result: dict) -> None:
        error = str(result.get("error") or "")
        if not error:
            return
        errno_value = result.get("errno")
        kind = str(result.get("error_kind") or "generic")
        explanation = str(result.get("explanation") or "")
        if errno_value is not None:
            code = f"Errno {int(errno_value)}"
            key = f"errno:{int(errno_value)}"
            sort_key = (0, int(errno_value))
            explanation = explanation or errno_explanation(int(errno_value))
        elif kind == "timeout":
            code = "Timeout"
            key = "timeout"
            sort_key = (1, 0)
            explanation = explanation or "The request exceeded the configured timeout."
        else:
            code = "Generic Error"
            key = "generic"
            sort_key = (2, 0)
            explanation = explanation or "No numeric errno was available for this technical failure."
        group = self._error_groups.get(key)
        if group is None:
            group = QTreeWidgetItem([f"{code} (0)", explanation, "", ""])
            group.setData(3, Qt.ItemDataRole.UserRole, 0)
            self._insert_group_sorted(self.error_tree, group, sort_key)
            self._error_groups[key] = group
            group.setExpanded(True)
        count = int(group.data(3, Qt.ItemDataRole.UserRole) or 0) + 1
        group.setData(3, Qt.ItemDataRole.UserRole, count)
        group.setText(0, f"{code} ({count})")
        child = QTreeWidgetItem(["", "", str(result.get("url") or ""), error])
        child.setToolTip(3, error)
        child.setData(0, RESULT_DATA_ROLE, dict(result))
        group.addChild(child)

    def _add_result(self, result: dict, *, record: bool = True) -> None:
        if record:
            self._current_results.append(dict(result))
        status = str(result.get("status", "Lost"))
        name = str(result.get("name", ""))
        url = str(result.get("url", ""))
        organisation = str(result.get("organisation") or result.get("organization") or "")
        domain = str(result.get("domain") or domain_from_url(url))
        website_title = str(result.get("website_title") or "")
        raw_code = result.get("http_code", "")
        code = str(raw_code)
        explanation = str(result.get("explanation") or "")
        duplicate_count = int(result.get("duplicate_count", 1) or 1)
        duplicate_note = f" Duplicate URL ×{duplicate_count}." if duplicate_count > 1 else ""
        meaning = explanation + duplicate_note
        item = QTreeWidgetItem([name, organisation, domain, url, status, code, meaning])
        item.setData(0, Qt.ItemDataRole.UserRole, f"{name}\n{organisation}\n{domain}\n{url}\n{status}\n{code}\n{explanation}\n{website_title}\n{duplicate_note}")
        item.setData(0, RESULT_DATA_ROLE, dict(result))
        item.setToolTip(0, website_title or name)
        item.setToolTip(1, organisation or "Organisation metadata not advertised by the site.")
        item.setToolTip(3, str(result.get("final_url") or url))
        item.setToolTip(6, meaning)
        if status == "Preserved":
            self._preserved_count += 1
            self.preserved_group.setText(0, f"Preserved Links ({self._preserved_count})")
            self.preserved_group.addChild(item)
        else:
            self._lost_count += 1
            self.lost_group.setText(0, f"Lost Links ({self._lost_count})")
            if isinstance(raw_code, int):
                group_key = f"http:{raw_code}"
                sort_key = (0, int(raw_code))
                phrase = explanation.split(" — ", 1)[0] if explanation else "HTTP error"
                label = f"HTTP {raw_code} — {phrase}"
            elif code == "Timeout":
                group_key = "timeout"
                sort_key = (1, 0)
                label = "Timeout"
            else:
                group_key = "generic"
                sort_key = (2, 0)
                label = "Generic / network error"
            group = self._lost_groups.get(group_key)
            if group is None:
                group_meaning = explanation if isinstance(raw_code, int) else (
                    "The request exceeded the configured timeout." if code == "Timeout"
                    else "Technical network/OS failure; see Errors for the errno-specific explanation."
                )
                group = QTreeWidgetItem([f"{label} (0)", "", "", "", "Lost", code, group_meaning])
                group.setData(6, Qt.ItemDataRole.UserRole, 0)
                self._insert_group_sorted(self.lost_group, group, sort_key)
                self._lost_groups[group_key] = group
                group.setExpanded(True)
            count = int(group.data(6, Qt.ItemDataRole.UserRole) or 0) + 1
            group.setData(6, Qt.ItemDataRole.UserRole, count)
            group.setText(0, f"{label} ({count})")
            group.addChild(item)
        self._add_error_result(result)
        if self.result_search.text().strip():
            self._schedule_result_filter()

    def _schedule_result_filter(self, _text: str | None = None) -> None:
        if self._result_filter_timer.isActive():
            self._result_filter_timer.stop()
        self._result_filter_timer.start()

    @staticmethod
    def _safe_http_url(value: object) -> str:
        text = str(value or "").strip()
        return text if text.lower().startswith(("http://", "https://")) else ""

    def _show_tree_context_menu(self, tree: QTreeWidget, point) -> None:
        item = tree.itemAt(point)
        if item is None:
            return
        data = item.data(0, RESULT_DATA_ROLE)
        data = dict(data) if isinstance(data, dict) else {}
        url = self._safe_http_url(data.get("url") or (item.text(3) if tree is self.result_tree else item.text(2)))
        final_url = self._safe_http_url(data.get("final_url"))
        name = str(data.get("name") or item.text(0) or "")
        organisation = str(data.get("organisation") or data.get("organization") or "")
        domain = str(data.get("domain") or domain_from_url(url))
        menu = QMenu(tree)
        copy_url = menu.addAction("Copy URL")
        copy_url.setEnabled(bool(url))
        copy_name = menu.addAction("Copy Name")
        copy_name.setEnabled(bool(name))
        copy_row = menu.addAction("Copy Row")
        menu.addSeparator()
        open_url = menu.addAction("Go to Link")
        open_url.setEnabled(bool(url))
        open_final = menu.addAction("Go to Final / Redirected Link")
        open_final.setEnabled(bool(final_url and final_url != url))
        if organisation or domain:
            menu.addSeparator()
        copy_org = menu.addAction("Copy Organisation") if organisation else None
        copy_domain = menu.addAction("Copy Domain") if domain else None
        chosen = menu.exec(tree.viewport().mapToGlobal(point))
        clipboard = QApplication.clipboard()
        if chosen is copy_url and url:
            clipboard.setText(url)
        elif chosen is copy_name and name:
            clipboard.setText(name)
        elif chosen is copy_row:
            clipboard.setText("\t".join(item.text(column) for column in range(tree.columnCount())))
        elif chosen is open_url and url:
            QDesktopServices.openUrl(QUrl(url))
        elif chosen is open_final and final_url:
            QDesktopServices.openUrl(QUrl(final_url))
        elif copy_org is not None and chosen is copy_org:
            clipboard.setText(organisation)
        elif copy_domain is not None and chosen is copy_domain:
            clipboard.setText(domain)

    def _extract_value(self, result: dict, dimension: str) -> str:
        if dimension == "Status":
            return str(result.get("status") or "Unknown")
        if dimension == "HTTP code / result":
            code = result.get("http_code", "")
            return f"HTTP {code}" if isinstance(code, int) else str(code or "Error")
        if dimension == "Errno / technical error":
            if not result.get("error"):
                return "No technical error"
            if result.get("errno") is not None:
                return f"Errno {result.get('errno')}"
            if str(result.get("error_kind") or "") == "timeout":
                return "Timeout"
            return "Generic Error"
        if dimension == "Organisation":
            return str(result.get("organisation") or result.get("organization") or "(Unknown)")
        if dimension == "Domain":
            return str(result.get("domain") or domain_from_url(result.get("url", "")) or "(Unknown)")
        if dimension == "Duplicate status":
            return "Duplicate URL" if int(result.get("duplicate_count", 1) or 1) > 1 else "Unique URL"
        return "Unknown"

    def extract_results(self) -> None:
        if not self._current_results:
            QMessageBox.information(self, self._dialog_title("Extract Results"), "Run a check or import a saved report first.")
            return
        snapshot = [dict(item) for item in self._current_results]
        dialog = QDialog(self)
        dialog.setWindowTitle(self._dialog_title("Extract / Export Results"))
        dialog.setWindowIcon(self.windowIcon())
        dialog.setModal(True)
        dialog.resize(560, 520)
        layout = QVBoxLayout(dialog)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.addWidget(QLabel("Choose one category, then tick the values to extract. Ticked values are combined as OR matches.", dialog))
        dimension = QComboBox(dialog)
        dimension.addItems(["Status", "HTTP code / result", "Errno / technical error", "Organisation", "Domain", "Duplicate status"])
        layout.addWidget(dimension)
        values = QListWidget(dialog)
        layout.addWidget(values, 1)
        controls = QHBoxLayout()
        all_button = QToolButton(dialog)
        all_button.setText("Check All")
        none_button = QToolButton(dialog)
        none_button.setText("Clear All")
        controls.addWidget(all_button)
        controls.addWidget(none_button)
        controls.addStretch(1)
        layout.addLayout(controls)
        count_label = QLabel(dialog)
        layout.addWidget(count_label)

        def rebuild() -> None:
            values.clear()
            selected_dimension = dimension.currentText()
            counts: dict[str, int] = {}
            for result in snapshot:
                key = self._extract_value(result, selected_dimension)
                counts[key] = counts.get(key, 0) + 1
            for key in sorted(counts, key=lambda value: value.casefold()):
                item = QListWidgetItem(f"{key} ({counts[key]})", values)
                item.setData(Qt.ItemDataRole.UserRole, key)
                item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
                item.setCheckState(Qt.CheckState.Unchecked)
            count_label.setText(f"{len(snapshot)} result row(s) available.")

        def check_all(state: Qt.CheckState) -> None:
            for index in range(values.count()):
                values.item(index).setCheckState(state)

        dimension.currentTextChanged.connect(lambda _text: rebuild())
        all_button.clicked.connect(lambda: check_all(Qt.CheckState.Checked))
        none_button.clicked.connect(lambda: check_all(Qt.CheckState.Unchecked))
        rebuild()
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel, parent=dialog)
        buttons.button(QDialogButtonBox.StandardButton.Save).setText("Export Ticked Rows…")
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        layout.addWidget(buttons)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        ticked = {
            str(values.item(index).data(Qt.ItemDataRole.UserRole))
            for index in range(values.count())
            if values.item(index).checkState() == Qt.CheckState.Checked
        }
        if not ticked:
            QMessageBox.information(self, self._dialog_title("Extract Results"), "Tick at least one value to export.")
            return
        selected_dimension = dimension.currentText()
        selected_rows = [item for item in snapshot if self._extract_value(item, selected_dimension) in ticked]
        safe_dimension = "".join(ch.lower() if ch.isalnum() else "-" for ch in selected_dimension).strip("-")
        default_dir = Path(self.report_folder).expanduser()
        if not default_dir.is_dir():
            default_dir = Path.home() / "Downloads"
        suggested = default_dir / f"extract-{safe_dimension}-{datetime.now().strftime('%Y%m%d-%H%M%S')}.csv"
        selected, _ = QFileDialog.getSaveFileName(self, self._dialog_title("Export Extract"), str(suggested), "CSV Files (*.csv);;All Files (*)")
        if not selected:
            return
        destination = Path(selected).expanduser()
        if destination.suffix.lower() != ".csv":
            destination = destination.with_suffix(".csv")
        try:
            write_results_csv(destination, selected_rows)
        except (OSError, RuntimeError, ValueError) as exc:
            QMessageBox.critical(self, self._dialog_title("Export Extract"), f"Could not export the selected rows:\n{exc}")
            return
        self.status_message.setText(f"Exported {len(selected_rows)} row(s): {destination}")
        self._append_log(f"Extracted {len(selected_rows)} row(s) by {selected_dimension}: {destination}")

    def _filter_result_tree(self, _text: str | None = None) -> None:
        query = self.result_search.text().strip().casefold() if hasattr(self, "result_search") else ""

        def visit(item: QTreeWidgetItem) -> bool:
            own = "\n".join(item.text(column) for column in range(self.result_tree.columnCount())).casefold()
            stored = str(item.data(0, Qt.ItemDataRole.UserRole) or "").casefold()
            child_visible = False
            for index in range(item.childCount()):
                child_visible = visit(item.child(index)) or child_visible
            visible = not query or query in own or query in stored or child_visible
            item.setHidden(not visible)
            if query and child_visible:
                item.setExpanded(True)
            return visible

        for index in range(self.result_tree.topLevelItemCount()):
            visit(self.result_tree.topLevelItem(index))

    def _append_log(self, text: str) -> None:
        try:
            with self._session_log_path.open("a", encoding="utf-8", newline="\n") as stream:
                stream.write(text + "\n")
        except OSError:
            pass
        self.log.appendPlainText(text)
        bar = self.log.verticalScrollBar()
        bar.setValue(bar.maximum())

    def _reset_counts(self) -> None:
        self.preserved_count.setText("Preserved: 0")
        self.lost_count.setText("Lost: 0")
        self.error_count.setText("Errors: 0")
        self.duplicate_count.setText("Duplicates: 0")
        self.log_tabs.setTabText(1, "Errors")
        self.log_tabs.setTabText(0, "Results")


    def _restore_settings(self) -> None:
        last_file = self.settings.value("last_file", None)
        report_folder = self.settings.value("report_folder", None)
        workers = self.settings.value("workers", None)
        geometry = self.settings.value("geometry")
        layout_mode = self.settings.value("layout_mode", 1)
        sidebar_width = self.settings.value("sidebar_width", 340)
        default_tab = self.settings.value("default_tab", 0)
        show_status = self.settings.value("show_status", True)
        report_mode = str(self.settings.value("report_mode", REPORT_MODE_COMBINED) or REPORT_MODE_COMBINED)

        self.file_edit.setText(str(last_file or ""))
        self.report_folder = str(report_folder or self.report_folder)
        self.reports_folder_label.setText(f"Reports folder: {self.report_folder}")
        self.reports_folder_label.setToolTip(self.report_folder)
        self._set_speed_value(workers)
        try:
            self.layout_mode = max(1, min(int(layout_mode), 4))
        except (TypeError, ValueError):
            self.layout_mode = 1
        self.layout_actions[self.layout_mode].setChecked(True)
        try:
            self.sidebar_width = max(240, min(int(sidebar_width), 720))
        except (TypeError, ValueError):
            self.sidebar_width = 340
        try:
            self.default_tab_index = max(0, min(int(default_tab), self.log_tabs.count() - 1))
        except (TypeError, ValueError):
            self.default_tab_index = 0
        self.default_tab_actions[self.default_tab_index].setChecked(True)
        self.log_tabs.setCurrentIndex(self.default_tab_index)
        self.report_mode = report_mode if report_mode in {REPORT_MODE_COMBINED, REPORT_MODE_SPLIT} else REPORT_MODE_COMBINED
        self.combined_report_action.setChecked(self.report_mode == REPORT_MODE_COMBINED)
        self.split_report_action.setChecked(self.report_mode == REPORT_MODE_SPLIT)
        if hasattr(self, "delivery_combo"):
            target_index = 0 if self.report_mode == REPORT_MODE_COMBINED else 1
            if self.delivery_combo.currentIndex() != target_index:
                self.delivery_combo.blockSignals(True)
                self.delivery_combo.setCurrentIndex(target_index)
                self.delivery_combo.blockSignals(False)

        def as_bool(value: object, default: bool = True) -> bool:
            if isinstance(value, bool):
                return value
            if value is None:
                return default
            return str(value).strip().lower() not in {"0", "false", "no", "off"}

        self.show_status_action.setChecked(as_bool(show_status))
        self.log_frame.setVisible(True)
        self.statusBar().setVisible(self.show_status_action.isChecked())
        self.apply_layout_mode()
        self._update_source_ui()
        if geometry is not None:
            self.restoreGeometry(geometry)

    def _save_settings(self) -> None:
        if not self._imported_report_paths:
            self.settings.setValue("last_file", self.file_edit.text().strip())
        self.settings.setValue("report_folder", self.report_folder.strip())
        self.settings.setValue("workers", self._speed_value())
        self.settings.setValue("report_mode", self.report_mode)
        self.settings.setValue("layout_mode", self.layout_mode)
        self.settings.setValue("sidebar_width", int(self.sidebar_width))
        self.settings.setValue("default_tab", self.default_tab_index)
        self.settings.setValue("show_status", self.show_status_action.isChecked())
        self.settings.setValue("geometry", self.saveGeometry())
        self.settings.sync()

    def _dialog_title(self, label: str) -> str:
        return f"{label} — {APP_NAME}"

    def set_default_tab(self, index: int) -> None:
        try:
            selected = max(0, min(int(index), self.log_tabs.count() - 1))
        except (TypeError, ValueError):
            selected = 0
        self.default_tab_index = selected
        action = self.default_tab_actions.get(selected)
        if action is not None:
            action.setChecked(True)
        self.log_tabs.setCurrentIndex(selected)
        self._save_settings()

    def toggle_status_bar(self, checked: bool) -> None:
        self.statusBar().setVisible(checked)
        self._save_settings()

    def show_documentation(self) -> None:
        candidates = [PROGRAM_DIR.parent / "README.md"]
        if getattr(sys, "frozen", False):
            executable = Path(sys.executable).resolve()
            candidates.append(executable.parent / "README.md")
            if len(executable.parents) >= 3:
                candidates.append(executable.parents[2] / "share" / "doc" / APP_ID / "README.md")
        readme = next((path for path in candidates if path.is_file()), None)
        if readme is not None:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(readme)))
        else:
            QMessageBox.information(self, self._dialog_title("Documentation"), "README.md was not found.")

    def show_code_guide(self) -> None:
        if self.code_guide_dialog is not None:
            self.code_guide_dialog.show()
            self.code_guide_dialog.raise_()
            self.code_guide_dialog.activateWindow()
            return
        dialog = QDialog(self)
        dialog.setWindowTitle(self._dialog_title("HTTP / Errno Code Guide"))
        dialog.setWindowIcon(self.windowIcon())
        dialog.setModal(False)
        dialog.setMinimumWidth(580)
        layout = QVBoxLayout(dialog)
        layout.setContentsMargins(20, 18, 20, 16)
        guide = QLabel(
            "<h3>HTTP and Errno guide</h3>"
            "<b>HTTP 4xx</b> — the request/resource has a client-side problem. Common examples: 400 Bad Request, 401 Unauthorized, 403 Forbidden, 404 Not Found, 408 Request Timeout, 429 Too Many Requests.<br><br>"
            "<b>HTTP 5xx</b> — the server, gateway, proxy, or CDN could not complete the request. Common examples: 500, 502, 503, 504 and provider-specific 520–530 statuses.<br><br>"
            "<b>Errno -2</b> — DNS/name resolution failed; the host name could not be resolved.<br>"
            "<b>Errno -3</b> — temporary DNS/name-resolution failure.<br>"
            "<b>Errno 101</b> — network unreachable. &nbsp; <b>110</b> — operation timed out. &nbsp; <b>111</b> — connection refused. &nbsp; <b>113</b> — host unreachable.<br><br>"
            "The <b>Errors</b> tab groups numbered errnos in numeric order. The <b>Lost Links</b> section groups HTTP failures in code order, followed by Timeout and Generic Error. Each group also shows its specific meaning."
        , dialog)
        guide.setWordWrap(True)
        guide.setTextFormat(Qt.TextFormat.RichText)
        layout.addWidget(guide)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok, parent=dialog)
        buttons.accepted.connect(dialog.close)
        layout.addWidget(buttons)
        dialog.finished.connect(lambda _result: setattr(self, "code_guide_dialog", None))
        self.code_guide_dialog = dialog
        dialog.show()

    def show_keyboard_shortcuts(self) -> None:
        if self.shortcuts_dialog is not None:
            self.shortcuts_dialog.show()
            self.shortcuts_dialog.raise_()
            self.shortcuts_dialog.activateWindow()
            return
        dialog = QDialog(self)
        dialog.setWindowTitle(self._dialog_title("Keyboard Shortcuts"))
        dialog.setWindowIcon(self.windowIcon())
        dialog.setModal(False)
        dialog.setMinimumWidth(460)
        layout = QVBoxLayout(dialog)
        layout.setContentsMargins(20, 18, 20, 16)
        layout.setSpacing(10)
        title = QLabel("<h3>Keyboard Shortcuts</h3>", dialog)
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(title)

        def key_text(action: QAction, fallback: str = "—") -> str:
            value = action.shortcut().toString(QKeySequence.SequenceFormat.NativeText)
            return value or fallback

        rows = (
            ("<b>File</b>", ""),
            ("Open Bookmark File", key_text(self.choose_target_action)),
            ("Analysis Reports → Import Saved Report(s)", key_text(self.import_report_action)),
            ("Analysis Reports → Open Reports Folder", key_text(self.open_folder_action)),
            ("Analysis Reports → Choose Reports Folder", key_text(self.choose_folder_action)),
            ("Exit", key_text(self.exit_action)),
            ("<br><b>Bookmarks</b>", ""),
            ("Run Bookmark File", key_text(self.start_action)),
            ("Stop Check", key_text(self.stop_action)),
            ("Clear Log", key_text(self.clear_log_action)),
            ("Find Duplicates by URL", key_text(self.find_duplicates_action)),
            ("Re-analyse Saved Report(s)", key_text(self.reanalyse_report_action)),
            ("Extract / Export Results", key_text(self.extract_results_action)),
            ("Export Activity Log", key_text(self.export_log_action)),
            ("CSV Delivery", "Analyse menu"),
            ("Current bookmark source — check", "Enter / Return"),
            ("<br><b>Help</b>", ""),
            ("Documentation", key_text(self.documentation_action)),
            ("HTTP / Errno Code Guide", "Help menu"),
            ("Keyboard Shortcuts", key_text(self.shortcuts_action)),
        )
        body = "<table cellspacing='4' cellpadding='2' width='100%'>"
        for label, shortcut in rows:
            body += f"<tr><td>{label}</td><td align='right'>{shortcut}</td></tr>"
        body += "</table>"
        shortcuts = QLabel(body, dialog)
        shortcuts.setTextFormat(Qt.TextFormat.RichText)
        shortcuts.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        layout.addWidget(shortcuts)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok, parent=dialog)
        buttons.accepted.connect(dialog.close)
        layout.addWidget(buttons)
        dialog.finished.connect(lambda _result: setattr(self, "shortcuts_dialog", None))
        self.shortcuts_dialog = dialog
        dialog.show()

    def show_about(self) -> None:
        """Show the standard Pad-family retained About dialog."""
        if self.about_dialog is not None:
            self.about_dialog.show()
            self.about_dialog.raise_()
            self.about_dialog.activateWindow()
            return

        dialog = QDialog(self)
        dialog.setWindowTitle(self._dialog_title("About"))
        dialog.setWindowIcon(self.windowIcon())
        dialog.setModal(False)
        dialog.setMinimumWidth(390)
        dialog.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, True)

        layout = QVBoxLayout(dialog)
        layout.setContentsMargins(24, 22, 24, 18)
        layout.setSpacing(10)

        if APP_ICON.is_file():
            logo = QLabel(dialog)
            logo.setObjectName("aboutLogo")
            logo.setAlignment(Qt.AlignmentFlag.AlignCenter)
            pixmap = QPixmap(str(APP_ICON))
            if not pixmap.isNull():
                logo.setPixmap(
                    pixmap.scaled(
                        112,
                        112,
                        Qt.AspectRatioMode.KeepAspectRatio,
                        Qt.TransformationMode.SmoothTransformation,
                    )
                )
                layout.addWidget(logo)

        application_name = QLabel(f"<h2>{APP_NAME}</h2>", dialog)
        application_name.setObjectName("aboutApplicationName")
        application_name.setTextFormat(Qt.TextFormat.RichText)
        application_name.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(application_name)

        version = QLabel(f"Version {APP_VERSION}", dialog)
        version.setObjectName("aboutVersion")
        version.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(version)

        tagline = QLabel("<b>Friendly. Fast. Focused.</b>", dialog)
        tagline.setObjectName("aboutTagline")
        tagline.setTextFormat(Qt.TextFormat.RichText)
        tagline.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(tagline)

        description = QLabel(
            "A focused bookmark cleanup and analysis tool for checking old links, "
            "revisiting saved reports, finding duplicates, and sorting preserved and lost bookmarks.",
            dialog,
        )
        description.setObjectName("aboutDescription")
        description.setWordWrap(True)
        description.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(description)

        preferences_path = html.escape(str(self.config_file))
        profile_url = "https://github.com/brunonlinespace/"
        details = QLabel(
            "Built with Python, PyQt6, Requests and Beautiful Soup.<br>"
            f"<b>Configuration:</b> {preferences_path}<br><br>"
            f"Copyright © 2026 Bruno Machado (<a href='{profile_url}'>brunonlinespace</a>)<br>"
            "Licensed under the GNU General Public License v3 or later.",
            dialog,
        )
        details.setObjectName("aboutDetails")
        details.setTextFormat(Qt.TextFormat.RichText)
        details.setAlignment(Qt.AlignmentFlag.AlignCenter)
        details.setOpenExternalLinks(True)
        details.setTextInteractionFlags(Qt.TextInteractionFlag.TextBrowserInteraction)
        layout.addWidget(details)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok, dialog)
        ok_button = buttons.button(QDialogButtonBox.StandardButton.Ok)
        if ok_button is not None:
            ok_button.setText("OK")
        buttons.accepted.connect(dialog.close)
        layout.addWidget(buttons)

        dialog.finished.connect(lambda _result: setattr(self, "about_dialog", None))
        self.about_dialog = dialog
        dialog.show()

    def closeEvent(self, event) -> None:  # noqa: N802 - Qt API name
        self._save_settings()
        if self.worker and self.worker.isRunning():
            answer = QMessageBox.question(
                self,
                self._dialog_title("Check in Progress"),
                "A bookmark check is still running. Stop it and exit when cleanup is complete?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if answer != QMessageBox.StandardButton.Yes:
                event.ignore()
                return
            self._close_when_worker_finishes = True
            self.status_message.setText("Stopping before exit…")
            self.worker.stop()
            event.ignore()
            return
        try:
            self._session_log_path.unlink(missing_ok=True)
        except OSError:
            pass
        event.accept()


def _run_gui_smoke_test(app: QApplication) -> int:
    """Construct the real GUI off-screen and verify packaging-critical controls."""
    window = SbooqydooWindow()
    window.show()
    app.processEvents()
    window.show_about()
    app.processEvents()
    about_ok = window.about_dialog is not None and window.about_dialog.isVisible()
    about_family_layout_ok = False
    if window.about_dialog is not None:
        about_family_layout_ok = all(
            window.about_dialog.findChild(QLabel, object_name) is not None
            for object_name in (
                "aboutLogo",
                "aboutApplicationName",
                "aboutVersion",
                "aboutTagline",
                "aboutDescription",
                "aboutDetails",
            )
        )
        window.about_dialog.close()
        app.processEvents()
    checks = {
        "about dialog opens": about_ok,
        "about Pad-family layout": about_family_layout_ok,
        "window title": window.windowTitle() == APP_NAME,
        "three inspector tabs": window.log_tabs.count() == 3,
        "results tab first": window.log_tabs.tabText(0).startswith("Results"),
        "errors tab second": window.log_tabs.tabText(1).startswith("Errors"),
        "activity tab third": window.log_tabs.tabText(2) == "Activity",
        "source-first placeholder": window.file_edit.placeholderText() == "No source selected",
        "source classification": hasattr(window, "source_type_label"),
        "text-first bookmark entrance": window.choose_bookmarks_button.text().startswith("Open Bookmark File"),
        "text-first report entrance": window.import_saved_report_button.text().startswith("Import Saved Report"),
        "primary action text-first": bool(window.check_toggle_button.text()),
        "drag drop enabled": window.acceptDrops(),
        "import report action": hasattr(window, "import_report_action"),
        "reanalyse report action": hasattr(window, "reanalyse_report_action"),
        "worker range": window.speed_combo.count() >= 1,
        "progress strip": window.progress_frame.objectName() == "bookmarkProgressStrip",
        "summary organisation column": window.result_tree.headerItem().text(1) == "Organisation",
        "summary domain column": window.result_tree.headerItem().text(2) == "Domain",
        "summary meaning column": window.result_tree.headerItem().text(6) == "Meaning",
        "extract action": hasattr(window, "extract_results_action"),
        "error columns": window.error_tree.headerItem().text(0) == "Errno / Type",
        "combined default": window.report_mode == REPORT_MODE_COMBINED,
    }
    failed = [name for name, ok in checks.items() if not ok]
    window.close()
    app.processEvents()
    if failed:
        print("GUI smoke test failed: " + ", ".join(failed), file=sys.stderr)
        return 2
    print("GUI smoke test passed.")
    return 0


def _install_crash_logging():
    """Keep diagnostics for Python exceptions and fatal interpreter signals without changing normal UI flow."""
    try:
        CONFIG_DIRECTORY.mkdir(parents=True, exist_ok=True)
        stream = CRASH_LOG.open("a", encoding="utf-8", buffering=1)
    except OSError:
        return None
    stream.write(f"\n[{datetime.now().isoformat(timespec='seconds')}] {APP_NAME} {APP_VERSION} started\n")
    try:
        faulthandler.enable(file=stream, all_threads=True)
    except (RuntimeError, OSError):
        pass
    previous_hook = sys.excepthook

    def hook(exc_type, exc_value, exc_tb):
        try:
            stream.write(f"[{datetime.now().isoformat(timespec='seconds')}] Unhandled exception\n")
            traceback.print_exception(exc_type, exc_value, exc_tb, file=stream)
            stream.flush()
        except Exception:
            pass
        previous_hook(exc_type, exc_value, exc_tb)

    sys.excepthook = hook
    return stream


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if "--version" in args:
        print(f"{APP_NAME} {APP_VERSION}")
        return 0
    crash_stream = _install_crash_logging()
    try:
        smoke_test = "--sbooqydoo-smoke-test" in args
        qt_args = [sys.argv[0]] + [arg for arg in args if arg != "--sbooqydoo-smoke-test"]
        app = QApplication(qt_args)
        app.setApplicationName(APP_NAME)
        app.setApplicationVersion(APP_VERSION)
        app.setOrganizationName(ORGANISATION)
        app.setDesktopFileName(DESKTOP_ID)
        if APP_ICON.is_file():
            app.setWindowIcon(QIcon(str(APP_ICON)))
        if smoke_test:
            return _run_gui_smoke_test(app)
        window = SbooqydooWindow()
        window.show()
        return app.exec()
    finally:
        if crash_stream is not None:
            try:
                crash_stream.write(f"[{datetime.now().isoformat(timespec='seconds')}] clean shutdown\n")
                crash_stream.flush()
                if faulthandler.is_enabled():
                    faulthandler.disable()
                crash_stream.close()
            except OSError:
                pass


if __name__ == "__main__":
    raise SystemExit(main())
