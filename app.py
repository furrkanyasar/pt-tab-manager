"""
Application coordinator and MainWindow for Packet Tracer Tabbed Device Manager.
Features a modern borderless top title-tab bar,
cohesive neutral obsidian-graphite palette, unified settings menu, and slim status bar.
"""

from __future__ import annotations

import ctypes
from ctypes import wintypes
import logging
import os
import sys
import win32gui
import win32con

from PyQt6.QtWidgets import (
    QApplication,
    QMainWindow,
    QDialog,
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QToolButton,
    QAbstractButton,
    QMenu,
    QStackedWidget,
    QFrame,
    QScrollArea,
    QMessageBox,
    QSizePolicy,
)
from PyQt6.QtCore import QTimer, Qt, QEvent, QByteArray, QSize, QPoint, pyqtSignal
from PyQt6.QtGui import (
    QIcon,
    QPixmap,
    QShortcut,
    QKeySequence,
    QAction,
    QActionGroup,
    QGuiApplication,
)

from config import (
    POLL_INTERVAL_MS,
    MAX_DISCONNECT_TICKS,
    EXCLUDED_EXACT_TITLES,
    EXCLUDED_TITLE_PREFIXES,
)
from window_manager import (
    get_packet_tracer_pids,
    scan_all_windows,
    DockedWindow,
    cleanup_all_docked_windows,
    is_hung_window,
)
from tab_container import PTTabWidget
from hostname_detector import HostnameDetector, DEFAULT_GENERIC_HOSTNAMES
from settings_manager import (
    is_first_run,
    mark_first_run_completed,
    is_autostart_enabled,
    is_watcher_running,
    start_watcher_process,
    enable_watcher_autostart,
    disable_watcher_autostart,
    sync_autostart_registry_path,
    mark_user_manually_closed,
    clear_user_manually_closed,
    load_settings,
    save_settings,
    get_language,
    set_language,
    get_system_language,
)
from ui_theme import (
    MODERN_DARK_STYLESHEET,
    BG_ELEVATED,
    BORDER_SUBTLE,
    TEXT_PRIMARY,
    TEXT_SECONDARY,
    ACCENT_HOVER,
    STATUS_OK,
    STATUS_WARN,
    STATUS_ERR,
    NCCALCSIZE_PARAMS,
    make_icon,
    get_frame_thickness,
    is_window_zoomed,
    screen_to_client,
    apply_dark_titlebar,
    apply_borderless_dwm_frame,
)
from i18n import tr, set_current_language, get_current_language, LANG_TR, LANG_EN

logger = logging.getLogger(__name__)

# Backward-compatible export name
DARK_STYLESHEET = MODERN_DARK_STYLESHEET


def resource_path(relative_path: str) -> str:
    """Returns absolute path to resource, compatible with dev and PyInstaller."""
    base_path = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base_path, relative_path)


LOGO_PATH = resource_path(os.path.join("assets", "logo.png"))
ICON_PATH = LOGO_PATH


class _DraggableTitleBar(QFrame):
    """
    Top title/tab strip providing native OS dragging (startSystemMove) and
    double-click maximize/restore as a guaranteed companion to WM_NCHITTEST.
    """

    doubleClicked = pyqtSignal()

    def __init__(self, tab_bar_getter, parent: QWidget | None = None):
        super().__init__(parent)
        self._tab_bar_getter = tab_bar_getter

    def _is_interactive_at(self, local_pos: QPoint) -> bool:
        child = self.childAt(local_pos)
        w = child
        while w is not None and w is not self:
            if isinstance(w, QAbstractButton):
                return True
            w = w.parentWidget()
        tab_bar = self._tab_bar_getter()
        if tab_bar is not None and tab_bar.isVisible():
            tb_pt = tab_bar.mapFrom(self, local_pos)
            if tab_bar.rect().contains(tb_pt) and tab_bar.tabAt(tb_pt) >= 0:
                return True
        return False

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            pos = event.position().toPoint()
            if not self._is_interactive_at(pos):
                win = self.window()
                handle = win.windowHandle() if win is not None else None
                if handle is not None and handle.startSystemMove():
                    event.accept()
                    return
        super().mousePressEvent(event)

    def mouseDoubleClickEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            pos = event.position().toPoint()
            if not self._is_interactive_at(pos):
                self.doubleClicked.emit()
                event.accept()
                return
        super().mouseDoubleClickEvent(event)


class _CloseWindowButton(QPushButton):
    """Windows 11-style close button that turns its X icon crisp white on red hover."""

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("winCloseBtn")
        self.setFixedSize(44, 38)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._icon_normal = make_icon("win_close", "#b5b8c2", 12)
        self._icon_hover = make_icon("win_close", "#ffffff", 12)
        self.setIcon(self._icon_normal)
        self.setIconSize(QSize(12, 12))

    def enterEvent(self, event) -> None:
        self.setIcon(self._icon_hover)
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self.setIcon(self._icon_normal)
        super().leaveEvent(event)


class EmptyPlaceholder(QFrame):
    """Minimalist studio-grade empty workspace shown when no device windows are docked."""

    scanRequested = pyqtSignal()

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("emptyPlaceholder")
        layout = QVBoxLayout(self)
        layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.setContentsMargins(32, 24, 32, 24)
        layout.setSpacing(14)

        if os.path.exists(LOGO_PATH):
            icon_lbl = QLabel()
            pix = QPixmap(LOGO_PATH).scaled(
                56, 56,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
            icon_lbl.setPixmap(pix)
            icon_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            layout.addWidget(icon_lbl)

        self.title_lbl = QLabel(tr("placeholder_title"))
        self.title_lbl.setObjectName("emptyTitle")
        self.title_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.title_lbl.setWordWrap(True)
        layout.addWidget(self.title_lbl)

        self.info_lbl = QLabel(tr("placeholder_desc_clean"))
        self.info_lbl.setObjectName("emptyDesc")
        self.info_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.info_lbl.setWordWrap(True)
        self.info_lbl.setMaximumWidth(440)
        layout.addWidget(self.info_lbl, 0, Qt.AlignmentFlag.AlignHCenter)

        # Compact keycap hints strip
        self._hints_wrap = QWidget()
        hints_layout = QVBoxLayout(self._hints_wrap)
        hints_layout.setContentsMargins(0, 6, 0, 6)
        hints_layout.setSpacing(6)

        self._hint_rows: list[tuple[QLabel, QLabel, str, str]] = []
        for key_id, txt_id in (
            ("hint_hostname_key", "hint_hostname_text"),
            ("hint_rename_key", "hint_rename_text"),
            ("hint_undock_key", "hint_undock_text"),
        ):
            pill = QFrame()
            pill.setObjectName("hintPill")
            pl = QHBoxLayout(pill)
            pl.setContentsMargins(10, 5, 12, 5)
            pl.setSpacing(8)
            k_lbl = QLabel(tr(key_id))
            k_lbl.setObjectName("hintKey")
            k_lbl.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
            t_lbl = QLabel(tr(txt_id))
            t_lbl.setObjectName("hintText")
            t_lbl.setWordWrap(True)
            pl.addWidget(k_lbl, 0, Qt.AlignmentFlag.AlignVCenter)
            pl.addWidget(t_lbl, 1, Qt.AlignmentFlag.AlignVCenter)
            hints_layout.addWidget(pill)
            self._hint_rows.append((k_lbl, t_lbl, key_id, txt_id))

        self._hints_wrap.setMaximumWidth(410)
        layout.addWidget(self._hints_wrap, 0, Qt.AlignmentFlag.AlignHCenter)

        self.btn_scan_now = QPushButton(tr("btn_scan_empty"))
        self.btn_scan_now.setObjectName("emptyScanBtn")
        self.btn_scan_now.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_scan_now.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.btn_scan_now.clicked.connect(self.scanRequested.emit)
        layout.addWidget(self.btn_scan_now, 0, Qt.AlignmentFlag.AlignHCenter)

    def set_compact(self, compact: bool) -> None:
        self._hints_wrap.setVisible(not compact)

    def retranslate(self) -> None:
        self.title_lbl.setText(tr("placeholder_title"))
        self.info_lbl.setText(tr("placeholder_desc_clean"))
        self.btn_scan_now.setText(tr("btn_scan_empty"))
        for k_lbl, t_lbl, key_id, txt_id in self._hint_rows:
            k_lbl.setText(tr(key_id))
            t_lbl.setText(tr(txt_id))


class HelpDialog(QDialog):
    """Clean dark user guide and feature tips dialog."""

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setWindowTitle(tr("help_title"))
        if os.path.exists(ICON_PATH):
            self.setWindowIcon(QIcon(ICON_PATH))
        self.setModal(True)
        self.resize(540, 500)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(12)

        header_layout = QHBoxLayout()
        header_layout.setSpacing(12)
        if os.path.exists(LOGO_PATH):
            logo_lbl = QLabel()
            pix = QPixmap(LOGO_PATH).scaled(
                32, 32,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
            logo_lbl.setPixmap(pix)
            logo_lbl.setFixedSize(32, 32)
            header_layout.addWidget(logo_lbl)

        title_vbox = QVBoxLayout()
        title_vbox.setSpacing(2)
        h_title = QLabel(tr("help_title"))
        h_title.setStyleSheet(f"color: {TEXT_PRIMARY}; font-size: 14px; font-weight: 600;")
        title_vbox.addWidget(h_title)
        h_sub = QLabel(tr("help_subtitle"))
        h_sub.setStyleSheet(f"color: {TEXT_SECONDARY}; font-size: 11.5px;")
        title_vbox.addWidget(h_sub)
        header_layout.addLayout(title_vbox)
        header_layout.addStretch()
        layout.addLayout(header_layout)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setStyleSheet("QScrollArea { background: transparent; border: none; }")
        scroll_content = QWidget()
        scroll_content.setStyleSheet("background: transparent;")
        scroll_layout = QVBoxLayout(scroll_content)
        scroll_layout.setContentsMargins(0, 0, 4, 0)
        scroll_layout.setSpacing(8)

        steps = [
            (tr("help_step1_title"), tr("help_step1_desc")),
            (tr("help_step2_title"), tr("help_step2_desc")),
            (tr("help_step3_title"), tr("help_step3_desc")),
            (tr("help_step4_title"), tr("help_step4_desc")),
            (tr("help_step5_title"), tr("help_step5_desc")),
        ]
        for s_title, s_desc in steps:
            card = QFrame()
            card.setStyleSheet(
                f"QFrame {{ background-color: {BG_ELEVATED}; border: 1px solid {BORDER_SUBTLE}; border-radius: 7px; }}"
            )
            card_layout = QVBoxLayout(card)
            card_layout.setContentsMargins(12, 10, 12, 10)
            card_layout.setSpacing(4)
            lbl_t = QLabel(s_title)
            lbl_t.setStyleSheet(f"color: {ACCENT_HOVER}; font-weight: 600; font-size: 12px; border: none;")
            card_layout.addWidget(lbl_t)
            lbl_d = QLabel(s_desc)
            lbl_d.setWordWrap(True)
            lbl_d.setStyleSheet(f"color: {TEXT_SECONDARY}; font-size: 12px; border: none;")
            card_layout.addWidget(lbl_d)
            scroll_layout.addWidget(card)

        scroll.setWidget(scroll_content)
        layout.addWidget(scroll)

        btn_close = QPushButton(tr("help_close"))
        btn_close.setObjectName("primaryBtn")
        btn_close.setFixedHeight(34)
        btn_close.clicked.connect(self.accept)
        layout.addWidget(btn_close)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        try:
            apply_dark_titlebar(int(self.winId()))
        except Exception:
            pass


class FirstRunDialog(QDialog):
    """First-run permission prompt for background watcher autostart."""

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setWindowTitle(tr("first_run_title"))
        if os.path.exists(ICON_PATH):
            self.setWindowIcon(QIcon(ICON_PATH))
        self.setModal(True)
        self.setFixedSize(480, 260)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 22, 24, 20)
        layout.setSpacing(12)

        header = QLabel(tr("first_run_header_clean"))
        header.setStyleSheet(f"color: {TEXT_PRIMARY}; font-size: 15px; font-weight: 600;")
        header.setWordWrap(True)
        layout.addWidget(header)

        body = QLabel(tr("first_run_body_clean"))
        body.setStyleSheet(f"color: {TEXT_SECONDARY}; font-size: 12.5px; line-height: 1.5;")
        body.setWordWrap(True)
        layout.addWidget(body)

        layout.addStretch()
        btn_layout = QHBoxLayout()
        btn_layout.setSpacing(10)
        btn_layout.addStretch()

        self.btn_no = QPushButton(tr("first_run_no"))
        self.btn_no.setFixedHeight(34)
        self.btn_no.clicked.connect(self.reject)
        btn_layout.addWidget(self.btn_no)

        self.btn_yes = QPushButton(tr("first_run_yes"))
        self.btn_yes.setObjectName("primaryBtn")
        self.btn_yes.setFixedHeight(34)
        self.btn_yes.clicked.connect(self.accept)
        btn_layout.addWidget(self.btn_yes)

        layout.addLayout(btn_layout)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        try:
            apply_dark_titlebar(int(self.winId()))
        except Exception:
            pass


class MainWindow(QMainWindow):
    """MainWindow coordinator with integrated top title-tab bar and borderless Windows frame."""

    def __init__(self):
        super().__init__()
        self._dwm_applied = False
        self._topmost_applied = False
        self._transient_status = False
        self._is_pt_closing_exit = False
        self._uipi_warned = False

        # Owned single-shot timers (avoid overlapping or orphaned QTimer.singleShot callbacks)
        self._status_timer = QTimer(self)
        self._status_timer.setSingleShot(True)
        self._status_timer.timeout.connect(self._clear_transient_status)

        self._focus_timer = QTimer(self)
        self._focus_timer.setSingleShot(True)
        self._focus_timer.timeout.connect(self._focus_active_tab)

        self._first_run_timer = QTimer(self)
        self._first_run_timer.setSingleShot(True)
        self._first_run_timer.timeout.connect(self._prompt_first_run)

        first_run = is_first_run()
        settings = load_settings()
        saved_lang = settings.get("language")
        if first_run and not saved_lang:
            initial_lang = get_system_language()
            set_language(initial_lang)
            set_current_language(initial_lang)
        elif saved_lang in (LANG_TR, LANG_EN):
            set_current_language(saved_lang)
        else:
            set_current_language(get_language())

        self.setWindowTitle(tr("app_title"))
        if os.path.exists(ICON_PATH):
            self.setWindowIcon(QIcon(ICON_PATH))

        geom_hex = settings.get("geometry")
        restored = False
        if geom_hex:
            try:
                restored = self.restoreGeometry(QByteArray.fromHex(geom_hex.encode("ascii")))
            except Exception:
                restored = False
        if restored:
            screens = QGuiApplication.screens()
            if screens and not any(s.availableGeometry().intersects(self.frameGeometry()) for s in screens):
                restored = False
        if not restored:
            self.setWindowState(Qt.WindowState.WindowNoState)
            self.resize(1060, 720)
            primary = QGuiApplication.primaryScreen()
            if primary is not None:
                avail = primary.availableGeometry()
                self.move(
                    avail.left() + max(0, (avail.width() - self.width()) // 2),
                    avail.top() + max(0, (avail.height() - self.height()) // 2),
                )
        self.setMinimumSize(360, 240)

        # Clear manual close flag on active startup
        try:
            clear_user_manually_closed()
        except Exception:
            pass

        self.setStyleSheet(MODERN_DARK_STYLESHEET)
        self.docked_windows: dict[int, DockedWindow] = {}
        self.temporarily_ignored_hwnds: set[int] = set()
        self._pt_was_connected = False
        self._pt_disconnect_counter = 0

        self._init_ui(settings)

        # Ensure background watcher path & lifecycle stay healthy when autostart is enabled
        if self.act_autostart.isChecked():
            try:
                sync_autostart_registry_path()
            except Exception as e:
                logger.debug("sync_autostart_registry_path failed: %s", e)
            if not is_watcher_running():
                start_watcher_process()

        self._init_hostname_detector()
        self._init_scanner()

        if first_run:
            self._first_run_timer.start(350)

    # ------------------------------------------------------------------
    # UI Construction (Integrated Top Title-Tab Bar + Slim Status Bar)
    # ------------------------------------------------------------------
    def _init_ui(self, settings: dict) -> None:
        central = QWidget(self)
        self.setCentralWidget(central)
        main_layout = QVBoxLayout(central)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        # Create tab widget with external tab bar mounted in the top title strip
        self.tab_widget = PTTabWidget(self, external_tab_bar=True)
        self.tab_widget.deviceUndocked.connect(self._on_device_undocked)
        self.tab_widget.deviceClosed.connect(self._on_device_closed)
        self.tab_widget.unlockRequested.connect(self._on_tab_unlock_requested)
        self.tab_widget.currentChanged.connect(self._on_tab_changed)
        self.tab_widget.tabCountChanged.connect(self._sync_tab_bar_state)

        # 1. Unified Top Title & Tab Bar (38px)
        self._build_title_tab_bar(settings)
        main_layout.addWidget(self.title_bar)

        # 2. Main Workspace Stack (Empty State <-> Embedded Device Tabs)
        self.stack = QStackedWidget()
        self.placeholder = EmptyPlaceholder()
        self.placeholder.scanRequested.connect(self.scan_and_dock)
        self.stack.addWidget(self.placeholder)
        self.stack.addWidget(self.tab_widget)
        self.stack.setCurrentIndex(0)
        main_layout.addWidget(self.stack, 1)

        # 3. Ultra-Slim Bottom Status Bar (24px)
        self._build_status_bar()
        main_layout.addWidget(self.status_bar_frame)

        # 4. Shortcuts & initial UI sync
        self._setup_shortcuts()
        self._sync_tab_bar_state(0)
        self._update_autodock_pill()

    def _build_title_tab_bar(self, settings: dict) -> None:
        self.title_bar = _DraggableTitleBar(lambda: self.tab_widget.tabBar(), self)
        self.title_bar.setObjectName("titleTabBar")
        self.title_bar.setFixedHeight(38)
        self.title_bar.doubleClicked.connect(self._toggle_maximize)

        tb = QHBoxLayout(self.title_bar)
        tb.setContentsMargins(8, 0, 0, 0)
        tb.setSpacing(2)

        # Subtle app mark on far left
        if os.path.exists(LOGO_PATH):
            self.logo_label = QLabel()
            pix = QPixmap(LOGO_PATH).scaled(
                18, 18,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
            self.logo_label.setPixmap(pix)
            self.logo_label.setFixedSize(24, 38)
            self.logo_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self.logo_label.setToolTip(tr("app_tooltip"))
            self.logo_label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
            tb.addWidget(self.logo_label)

        # Compact brand title shown only when no tabs are docked
        self.brand_label = QLabel(tr("brand_short"))
        self.brand_label.setObjectName("appTitleMuted")
        self.brand_label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        tb.addWidget(self.brand_label)

        # Integrated top title-tab bar
        tab_bar = self.tab_widget.tabBar()
        tab_bar.setParent(self.title_bar)
        tab_bar.setFixedHeight(38)
        tab_bar.setMinimumWidth(0)
        tab_bar.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
        tb.addWidget(tab_bar)

        # Quick Scan '+' button right next to tabs
        self.btn_scan = QToolButton()
        self.btn_scan.setObjectName("titleIconBtn")
        self.btn_scan.setFixedSize(28, 28)
        self.btn_scan.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.btn_scan.setIcon(make_icon("plus", "#b5b8c2", 14))
        self.btn_scan.setIconSize(QSize(14, 14))
        self.btn_scan.setToolTip(tr("tooltip_scan"))
        self.btn_scan.clicked.connect(self.scan_and_dock)
        tb.addWidget(self.btn_scan, 0, Qt.AlignmentFlag.AlignVCenter)

        # Draggable empty space (always at least 14px grab handle)
        tb.addSpacing(14)
        tb.addStretch(1)

        # Undock All button (shown only when 1+ device tabs exist)
        self.btn_undock_all = QToolButton()
        self.btn_undock_all.setObjectName("titleIconBtn")
        self.btn_undock_all.setFixedSize(28, 28)
        self.btn_undock_all.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.btn_undock_all.setIcon(make_icon("undock", "#9a9da8", 14))
        self.btn_undock_all.setIconSize(QSize(14, 14))
        self.btn_undock_all.setToolTip(tr("tooltip_undock_all"))
        self.btn_undock_all.clicked.connect(self._undock_all_devices)
        tb.addWidget(self.btn_undock_all, 0, Qt.AlignmentFlag.AlignVCenter)

        # Always-on-Top Pin toggle button
        initial_ontop = bool(settings.get("always_on_top", True))
        self.btn_pin = QToolButton()
        self.btn_pin.setObjectName("titleIconBtn")
        self.btn_pin.setFixedSize(28, 28)
        self.btn_pin.setCheckable(True)
        self.btn_pin.setChecked(initial_ontop)
        self.btn_pin.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.btn_pin.setIconSize(QSize(14, 14))
        self.btn_pin.setToolTip(tr("tooltip_pin"))
        self._update_pin_icon(initial_ontop)
        self.btn_pin.toggled.connect(self._toggle_always_on_top)
        tb.addWidget(self.btn_pin, 0, Qt.AlignmentFlag.AlignVCenter)

        # Unified Settings & Actions Dropdown Menu button
        self._build_app_menu(settings, initial_ontop)
        self.btn_menu = QToolButton()
        self.btn_menu.setObjectName("titleIconBtn")
        self.btn_menu.setFixedSize(28, 28)
        self.btn_menu.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.btn_menu.setIcon(make_icon("menu", "#b5b8c2", 15))
        self.btn_menu.setIconSize(QSize(15, 15))
        self.btn_menu.setToolTip(tr("tooltip_menu"))
        self.btn_menu.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.btn_menu.setMenu(self.app_menu)
        tb.addWidget(self.btn_menu, 0, Qt.AlignmentFlag.AlignVCenter)

        # Hairline vertical divider before window controls
        tb.addSpacing(4)
        divider = QFrame()
        divider.setObjectName("titleDivider")
        divider.setFixedSize(1, 16)
        divider.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        tb.addWidget(divider, 0, Qt.AlignmentFlag.AlignVCenter)
        tb.addSpacing(4)

        # Native Windows 11-style Minimize / Maximize / Close controls
        self.btn_min = QPushButton()
        self.btn_min.setObjectName("winCtrlBtn")
        self.btn_min.setFixedSize(40, 38)
        self.btn_min.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.btn_min.setIcon(make_icon("win_min", "#b5b8c2", 12))
        self.btn_min.setIconSize(QSize(12, 12))
        self.btn_min.setToolTip(tr("tooltip_min"))
        self.btn_min.clicked.connect(self.showMinimized)
        tb.addWidget(self.btn_min)

        self.btn_max = QPushButton()
        self.btn_max.setObjectName("winCtrlBtn")
        self.btn_max.setFixedSize(40, 38)
        self.btn_max.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._icon_max = make_icon("win_max", "#b5b8c2", 12)
        self._icon_restore = make_icon("win_restore", "#b5b8c2", 12)
        self.btn_max.setIcon(self._icon_max)
        self.btn_max.setIconSize(QSize(12, 12))
        self.btn_max.setToolTip(tr("tooltip_max"))
        self.btn_max.clicked.connect(self._toggle_maximize)
        tb.addWidget(self.btn_max)

        self.btn_close = _CloseWindowButton()
        self.btn_close.setToolTip(tr("tooltip_close"))
        self.btn_close.clicked.connect(self.close)
        tb.addWidget(self.btn_close)

    def _build_app_menu(self, settings: dict, initial_ontop: bool) -> None:
        self.app_menu = QMenu(self)
        self._ico_chk_on = make_icon("checkbox_on", size=14)
        self._ico_chk_off = make_icon("checkbox_off", size=14)
        self._ico_rad_on = make_icon("radio_on", size=14)
        self._ico_rad_off = make_icon("radio_off", size=14)

        # Toggle actions (also aliased as cb_* for full API compatibility)
        autodock_active = bool(settings.get("autodock", True))
        self.act_autodock = QAction(tr("cb_autodock"), self)
        self.act_autodock.setCheckable(True)
        self.act_autodock.setChecked(autodock_active)
        self.act_autodock.setIcon(self._ico_chk_on if autodock_active else self._ico_chk_off)
        self.act_autodock.toggled.connect(self._toggle_autodock)
        self.app_menu.addAction(self.act_autodock)
        self.cb_autodock = self.act_autodock

        autostart_active = is_autostart_enabled()
        self.act_autostart = QAction(tr("cb_autostart"), self)
        self.act_autostart.setCheckable(True)
        self.act_autostart.setChecked(autostart_active)
        self.act_autostart.setIcon(self._ico_chk_on if autostart_active else self._ico_chk_off)
        self.act_autostart.toggled.connect(self._toggle_pt_autostart)
        self.app_menu.addAction(self.act_autostart)
        self.cb_autostart = self.act_autostart

        self.act_ontop = QAction(tr("cb_ontop"), self)
        self.act_ontop.setCheckable(True)
        self.act_ontop.setChecked(initial_ontop)
        self.act_ontop.setIcon(self._ico_chk_on if initial_ontop else self._ico_chk_off)
        self.act_ontop.toggled.connect(self._toggle_always_on_top)
        self.app_menu.addAction(self.act_ontop)
        self.cb_ontop = self.act_ontop

        self.app_menu.addSeparator()

        self.act_scan = QAction(f"{tr('menu_scan_clean')}\tF5", self)
        self.act_scan.triggered.connect(self.scan_and_dock)
        self.app_menu.addAction(self.act_scan)

        self.act_rename = QAction(f"{tr('menu_rename_clean')}\tF2", self)
        self.act_rename.triggered.connect(self._rename_active_tab)
        self.app_menu.addAction(self.act_rename)

        self.act_undock_active = QAction(f"{tr('menu_undock_active')}\tCtrl+Shift+U", self)
        self.act_undock_active.triggered.connect(self._undock_active_tab)
        self.app_menu.addAction(self.act_undock_active)

        self.act_undock_all = QAction(tr("menu_undock_all_clean"), self)
        self.act_undock_all.triggered.connect(self._undock_all_devices)
        self.app_menu.addAction(self.act_undock_all)

        self.app_menu.addSeparator()

        # Language submenu
        self.lang_menu = QMenu(tr("menu_language"), self.app_menu)
        lang_group = QActionGroup(self)
        lang_group.setExclusive(True)
        curr_lang = get_current_language()

        self.act_lang_tr = QAction("Türkçe (TR)", self)
        self.act_lang_tr.setCheckable(True)
        self.act_lang_tr.setChecked(curr_lang == LANG_TR)
        self.act_lang_tr.setIcon(self._ico_rad_on if curr_lang == LANG_TR else self._ico_rad_off)
        self.act_lang_tr.triggered.connect(lambda: self._switch_language(LANG_TR))
        lang_group.addAction(self.act_lang_tr)
        self.lang_menu.addAction(self.act_lang_tr)

        self.act_lang_en = QAction("English (EN)", self)
        self.act_lang_en.setCheckable(True)
        self.act_lang_en.setChecked(curr_lang == LANG_EN)
        self.act_lang_en.setIcon(self._ico_rad_on if curr_lang == LANG_EN else self._ico_rad_off)
        self.act_lang_en.triggered.connect(lambda: self._switch_language(LANG_EN))
        lang_group.addAction(self.act_lang_en)
        self.lang_menu.addAction(self.act_lang_en)

        self.app_menu.addMenu(self.lang_menu)

        self.act_help = QAction(f"{tr('menu_help_clean')}\tF1", self)
        self.act_help.triggered.connect(self._show_help_dialog)
        self.app_menu.addAction(self.act_help)

    def _build_status_bar(self) -> None:
        self.status_bar_frame = QFrame()
        self.status_bar_frame.setObjectName("statusBarFrame")
        self.status_bar_frame.setFixedHeight(24)

        sb = QHBoxLayout(self.status_bar_frame)
        sb.setContentsMargins(10, 0, 8, 0)
        sb.setSpacing(6)

        self.status_dot = QFrame()
        self.status_dot.setFixedSize(7, 7)
        self._set_status_dot_color(STATUS_WARN)
        sb.addWidget(self.status_dot, 0, Qt.AlignmentFlag.AlignVCenter)

        self.status_label = QLabel(tr("status_searching_clean"))
        self.status_label.setObjectName("statusLabel")
        self.status_label.setMinimumWidth(0)
        self.status_label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        sb.addWidget(self.status_label, 1)

        self.btn_status_autodock = QPushButton()
        self.btn_status_autodock.setObjectName("statusPillBtn")
        self.btn_status_autodock.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_status_autodock.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.btn_status_autodock.setToolTip(tr("cb_autodock_tip"))
        self.btn_status_autodock.clicked.connect(lambda: self.act_autodock.toggle())
        sb.addWidget(self.btn_status_autodock)

        self.btn_status_lang = QPushButton(get_current_language().upper())
        self.btn_status_lang.setObjectName("statusPillBtn")
        self.btn_status_lang.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_status_lang.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.btn_status_lang.setToolTip(tr("lang_tip"))
        self.btn_status_lang.clicked.connect(self._cycle_language)
        sb.addWidget(self.btn_status_lang)

        self.btn_status_help = QPushButton("?")
        self.btn_status_help.setObjectName("statusPillBtn")
        self.btn_status_help.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_status_help.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.btn_status_help.setToolTip(tr("btn_help_tip"))
        self.btn_status_help.clicked.connect(self._show_help_dialog)
        sb.addWidget(self.btn_status_help)

    def _set_status_dot_color(self, hex_color: str) -> None:
        self.status_dot.setStyleSheet(
            f"background-color: {hex_color}; border-radius: 3px; border: none;"
        )

    def _update_pin_icon(self, pinned: bool) -> None:
        color = ACCENT_HOVER if pinned else "#9a9da8"
        self.btn_pin.setIcon(make_icon("pin", color, 14))

    def _update_autodock_pill(self) -> None:
        if hasattr(self, "btn_status_autodock"):
            key = "status_autodock_on" if self.act_autodock.isChecked() else "status_autodock_off"
            self.btn_status_autodock.setText(tr(key))

    def _sync_tab_bar_state(self, count: int) -> None:
        has_tabs = count > 0
        self.brand_label.setVisible(not has_tabs)
        self.tab_widget.tabBar().setVisible(has_tabs)
        self.btn_undock_all.setVisible(has_tabs)
        self.act_rename.setEnabled(has_tabs)
        self.act_undock_active.setEnabled(has_tabs)
        self.act_undock_all.setEnabled(has_tabs)

    def _toggle_maximize(self) -> None:
        if self.isMaximized():
            self.showNormal()
        else:
            self.showMaximized()

    def _update_max_button_icon(self) -> None:
        if not hasattr(self, "btn_max"):
            return
        if self.isMaximized():
            self.btn_max.setIcon(self._icon_restore)
            self.btn_max.setToolTip(tr("tooltip_restore"))
        else:
            self.btn_max.setIcon(self._icon_max)
            self.btn_max.setToolTip(tr("tooltip_max"))

    # ------------------------------------------------------------------
    # Native Windows 11 Borderless Frame (WM_NCCALCSIZE + WM_NCHITTEST)
    # ------------------------------------------------------------------
    def nativeEvent(self, eventType, message):
        """
        Extends client area into the top titlebar while preserving native Windows 10/11
        left/right/bottom resize borders, Aero Snap, rounded corners, and drop shadow.
        Always returns (False, 0) for unhandled messages (never calls super().nativeEvent).
        """
        try:
            if eventType == b"windows_generic_MSG":
                msg = wintypes.MSG.from_address(int(message))
                if msg.message == 0x0083 and msg.wParam and msg.lParam:  # WM_NCCALCSIZE
                    params = NCCALCSIZE_PARAMS.from_address(msg.lParam)
                    fx, fy = get_frame_thickness(msg.hWnd)
                    params.rgrc[0].left += fx
                    params.rgrc[0].right -= fx
                    params.rgrc[0].bottom -= fy
                    if is_window_zoomed(msg.hWnd):
                        params.rgrc[0].top += fy
                    return True, 0

                if msg.message == 0x0084:  # WM_NCHITTEST
                    x = ctypes.c_short(msg.lParam & 0xFFFF).value
                    y = ctypes.c_short((msg.lParam >> 16) & 0xFFFF).value
                    dpr = self.devicePixelRatioF() or 1.0

                    if not is_window_zoomed(msg.hWnd):
                        rect = win32gui.GetWindowRect(msg.hWnd)
                        top_border = max(5, int(5 * dpr))
                        if rect[1] <= y < rect[1] + top_border:
                            fx, _ = get_frame_thickness(msg.hWnd)
                            corner = max(12, int(12 * dpr))
                            if x < rect[0] + fx + corner:
                                return True, 13  # HTTOPLEFT
                            if x > rect[2] - fx - corner:
                                return True, 14  # HTTOPRIGHT
                            return True, 12  # HTTOP

                    if hasattr(self, "title_bar") and hasattr(self, "tab_widget"):
                        cx, cy = screen_to_client(msg.hWnd, x, y)
                        client_pt = QPoint(int(round(cx / dpr)), int(round(cy / dpr)))
                        tb_pos = self.title_bar.mapFrom(self, client_pt)
                        if self.title_bar.rect().contains(tb_pos):
                            if not self.title_bar._is_interactive_at(tb_pos):
                                return True, 2  # HTCAPTION
                            return False, 0
        except Exception as e:
            logger.debug("nativeEvent error: %s", e)
        return False, 0

    # ------------------------------------------------------------------
    # Keyboard Shortcuts & Tab Navigation
    # ------------------------------------------------------------------
    def _setup_shortcuts(self):
        QShortcut(QKeySequence("F1"), self, self._show_help_dialog)
        QShortcut(QKeySequence("F2"), self, self._rename_active_tab)
        QShortcut(QKeySequence("F5"), self, self.scan_and_dock)
        QShortcut(QKeySequence("Ctrl+Tab"), self, self._next_tab)
        QShortcut(QKeySequence("Ctrl+Shift+Tab"), self, self._prev_tab)
        QShortcut(QKeySequence("Ctrl+F4"), self, self._close_current_tab)
        QShortcut(QKeySequence("Ctrl+Shift+W"), self, self._close_current_tab)
        QShortcut(QKeySequence("Ctrl+Shift+U"), self, self._undock_active_tab)
        for i in range(1, 10):
            QShortcut(QKeySequence(f"Ctrl+{i}"), self, lambda idx=i - 1: self._select_tab_by_index(idx))

    def _undock_active_tab(self):
        idx = self.tab_widget.currentIndex()
        if idx >= 0:
            self.tab_widget.undock_tab(idx)

    def _next_tab(self):
        count = self.tab_widget.count()
        if count > 1:
            self.tab_widget.setCurrentIndex((self.tab_widget.currentIndex() + 1) % count)

    def _prev_tab(self):
        count = self.tab_widget.count()
        if count > 1:
            self.tab_widget.setCurrentIndex((self.tab_widget.currentIndex() - 1 + count) % count)

    def _close_current_tab(self):
        idx = self.tab_widget.currentIndex()
        if idx >= 0:
            self.tab_widget.close_tab(idx)

    def _select_tab_by_index(self, idx: int):
        if 0 <= idx < self.tab_widget.count():
            self.tab_widget.setCurrentIndex(idx)

    # ------------------------------------------------------------------
    # Hostname Detection & Periodic Scanner
    # ------------------------------------------------------------------
    def _init_hostname_detector(self):
        self.hostname_detector = HostnameDetector(self)
        self.hostname_detector.deviceHostnameDetected.connect(self._on_device_hostname_detected)
        self.hostname_detector.start()

    def _on_tab_unlock_requested(self, hwnd: int):
        """Resets cached CLI hostname and immediately triggers re-detection when user unlocks naming."""
        if hasattr(self, "hostname_detector"):
            if hasattr(self.hostname_detector, "clear_cached_hostname"):
                self.hostname_detector.clear_cached_hostname(hwnd)
            self.hostname_detector.trigger_check()

    def _focus_active_tab(self):
        if not hasattr(self, "tab_widget"):
            return
        if QApplication.activeModalWidget() is not None or QApplication.activePopupWidget() is not None:
            return
        idx = self.tab_widget.currentIndex()
        if idx >= 0:
            docked = self.tab_widget.get_docked_window(idx)
            if docked and docked.is_alive():
                docked.focus()

    def _on_tab_changed(self, index: int):
        docked = self.tab_widget.get_docked_window(index)
        if docked and docked.is_alive():
            self.hostname_detector.set_active_hwnd(docked.hwnd)
            self._focus_timer.start(50)
            QTimer.singleShot(100, self.hostname_detector.trigger_check)
        else:
            self.hostname_detector.set_active_hwnd(0)
        self._resize_active_tab()

    def _clear_transient_status(self) -> None:
        self._transient_status = False
        self._update_status_badge()

    def _show_transient_status(self, message: str, color: str = ACCENT_HOVER, duration_ms: int = 3000) -> None:
        self._transient_status = True
        self._set_status_dot_color(color)
        self.status_label.setText(message)
        self.status_label.setStyleSheet(f"color: {color}; font-weight: 500;")
        self._status_timer.start(duration_ms)

    def _on_device_hostname_detected(self, hwnd: int, new_hostname: str):
        """Called when a device's CLI prompt changes. Dynamically updates tab title."""
        for i in range(self.tab_widget.count()):
            docked = self.tab_widget.get_docked_window(i)
            if docked and docked.hwnd == hwnd:
                if (
                    getattr(docked, "is_user_manually_renamed", False)
                    or getattr(docked, "is_user_locked", False)
                ):
                    break
                # Do not overwrite numbered/localized device names (Router0, Switch1, Yönlendirici2)
                # with default generic IOS prompts ('Router' / 'Switch') before a custom hostname is set.
                if (
                    getattr(docked, "cli_detected_hostname", None) is None
                    and new_hostname.lower() in DEFAULT_GENERIC_HOSTNAMES
                ):
                    break
                if docked.title != new_hostname:
                    self.tab_widget.rename_tab(i, new_hostname, is_user=False)
                    docked.cli_detected_hostname = new_hostname
                    docked.last_external_title = new_hostname
                    docked.title = new_hostname
                    self._show_transient_status(
                        tr("status_hostname_updated_clean", name=new_hostname),
                        color=STATUS_OK,
                    )
                break

    def _on_hostname_detected(self, new_hostname: str):
        idx = self.tab_widget.currentIndex()
        if idx >= 0:
            docked = self.tab_widget.get_docked_window(idx)
            if docked:
                self._on_device_hostname_detected(docked.hwnd, new_hostname)

    def _rename_active_tab(self):
        idx = self.tab_widget.currentIndex()
        if idx >= 0:
            self.tab_widget._on_tab_double_clicked(idx)

    def _init_scanner(self):
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._periodic_check)
        self.timer.start(POLL_INTERVAL_MS)

    # ------------------------------------------------------------------
    # Settings & Preference Toggles
    # ------------------------------------------------------------------
    def _toggle_always_on_top(self, checked: bool):
        self.act_ontop.blockSignals(True)
        self.act_ontop.setChecked(checked)
        self.act_ontop.setIcon(self._ico_chk_on if checked else self._ico_chk_off)
        self.act_ontop.blockSignals(False)

        self.btn_pin.blockSignals(True)
        self.btn_pin.setChecked(checked)
        self.btn_pin.blockSignals(False)
        self._update_pin_icon(checked)

        hwnd = int(self.winId())
        if hwnd and win32gui.IsWindow(hwnd):
            insert = win32con.HWND_TOPMOST if checked else win32con.HWND_NOTOPMOST
            win32gui.SetWindowPos(
                hwnd, insert, 0, 0, 0, 0,
                win32con.SWP_NOMOVE | win32con.SWP_NOSIZE | win32con.SWP_NOACTIVATE,
            )
        try:
            settings = load_settings()
            settings["always_on_top"] = checked
            save_settings(settings)
        except Exception:
            pass

    def _toggle_pt_autostart(self, checked: bool):
        if checked:
            ok = enable_watcher_autostart()
            if ok is False:
                self.act_autostart.blockSignals(True)
                self.act_autostart.setChecked(False)
                self.act_autostart.setIcon(self._ico_chk_off)
                self.act_autostart.blockSignals(False)
                self._show_transient_status(tr("status_autostart_failed"), color=STATUS_WARN, duration_ms=5000)
                return
            self.act_autostart.setIcon(self._ico_chk_on)
            self._show_transient_status(tr("status_autostart_enabled_clean"), color=ACCENT_HOVER)
        else:
            self.act_autostart.setIcon(self._ico_chk_off)
            disable_watcher_autostart()
            self._show_transient_status(tr("status_autostart_disabled_clean"), color=TEXT_SECONDARY)

    def _prompt_first_run(self):
        dlg = FirstRunDialog(self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            ok = enable_watcher_autostart()
            enabled = ok is not False
            self.act_autostart.blockSignals(True)
            self.act_autostart.setChecked(enabled)
            self.act_autostart.setIcon(self._ico_chk_on if enabled else self._ico_chk_off)
            self.act_autostart.blockSignals(False)
            if enabled:
                self._show_transient_status(tr("status_autostart_enabled_first_clean"), color=STATUS_OK, duration_ms=4000)
            else:
                self._show_transient_status(tr("status_autostart_failed"), color=STATUS_WARN, duration_ms=5000)
        else:
            disable_watcher_autostart()
            self.act_autostart.blockSignals(True)
            self.act_autostart.setChecked(False)
            self.act_autostart.setIcon(self._ico_chk_off)
            self.act_autostart.blockSignals(False)
            self._show_transient_status(tr("status_autostart_disabled_first_clean"), color=TEXT_SECONDARY, duration_ms=4000)
        mark_first_run_completed()

    def _toggle_autodock(self, checked: bool):
        self.act_autodock.setIcon(self._ico_chk_on if checked else self._ico_chk_off)
        settings = load_settings()
        settings["autodock"] = checked
        save_settings(settings)
        self._update_autodock_pill()

    # ------------------------------------------------------------------
    # Window Events & Responsive Adaptation
    # ------------------------------------------------------------------
    def showEvent(self, event):
        super().showEvent(event)
        hwnd = int(self.winId())
        if hwnd and not self._dwm_applied:
            self._dwm_applied = True
            apply_borderless_dwm_frame(hwnd)
            try:
                win32gui.SetWindowPos(
                    hwnd, 0, 0, 0, 0, 0,
                    win32con.SWP_FRAMECHANGED | win32con.SWP_NOMOVE | win32con.SWP_NOSIZE
                    | win32con.SWP_NOZORDER | win32con.SWP_NOACTIVATE,
                )
            except Exception:
                pass
        if hwnd and not self._topmost_applied:
            self._topmost_applied = True
            if self.btn_pin.isChecked():
                try:
                    win32gui.SetWindowPos(
                        hwnd, win32con.HWND_TOPMOST, 0, 0, 0, 0,
                        win32con.SWP_NOMOVE | win32con.SWP_NOSIZE | win32con.SWP_NOACTIVATE,
                    )
                except Exception:
                    pass
        handle = self.windowHandle()
        if handle and not getattr(self, "_screen_hooked", False):
            self._screen_hooked = True
            handle.screenChanged.connect(lambda _: QTimer.singleShot(100, self._resize_active_tab))
        self._update_max_button_icon()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._resize_active_tab()
        # Keep status bar & empty state clutter-free at narrow window widths
        w = self.width()
        if hasattr(self, "btn_status_autodock"):
            self.btn_status_autodock.setVisible(w >= 460)
        if hasattr(self, "placeholder"):
            self.placeholder.set_compact(self.height() < 340 or w < 420)

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == QEvent.Type.WindowStateChange:
            self._update_max_button_icon()
            QTimer.singleShot(60, self._resize_active_tab)

    def _resize_active_tab(self):
        if not hasattr(self, "tab_widget"):
            return
        idx = self.tab_widget.currentIndex()
        if idx >= 0:
            host = self.tab_widget.widget(idx)
            if hasattr(host, "resize_child_to_fill"):
                host.resize_child_to_fill()
                host.update()

    def _show_help_dialog(self):
        HelpDialog(self).exec()

    def _switch_language(self, new_lang: str):
        if new_lang in (LANG_TR, LANG_EN):
            set_language(new_lang)
            set_current_language(new_lang)
            self.act_lang_tr.setChecked(new_lang == LANG_TR)
            self.act_lang_en.setChecked(new_lang == LANG_EN)
            self.act_lang_tr.setIcon(self._ico_rad_on if new_lang == LANG_TR else self._ico_rad_off)
            self.act_lang_en.setIcon(self._ico_rad_on if new_lang == LANG_EN else self._ico_rad_off)
            self.retranslate_ui()

    def _cycle_language(self):
        next_lang = LANG_EN if get_current_language() == LANG_TR else LANG_TR
        self._switch_language(next_lang)

    def retranslate_ui(self):
        self.setWindowTitle(tr("app_title"))
        if hasattr(self, "logo_label"):
            self.logo_label.setToolTip(tr("app_tooltip"))
        self.brand_label.setText(tr("brand_short"))
        self.btn_scan.setToolTip(tr("tooltip_scan"))
        self.btn_undock_all.setToolTip(tr("tooltip_undock_all"))
        self.btn_pin.setToolTip(tr("tooltip_pin"))
        self.btn_menu.setToolTip(tr("tooltip_menu"))
        self.btn_min.setToolTip(tr("tooltip_min"))
        self._update_max_button_icon()
        self.btn_close.setToolTip(tr("tooltip_close"))

        self.act_autodock.setText(tr("cb_autodock"))
        self.act_autostart.setText(tr("cb_autostart"))
        self.act_ontop.setText(tr("cb_ontop"))
        self.act_scan.setText(f"{tr('menu_scan_clean')}\tF5")
        self.act_rename.setText(f"{tr('menu_rename_clean')}\tF2")
        self.act_undock_active.setText(f"{tr('menu_undock_active')}\tCtrl+Shift+U")
        self.act_undock_all.setText(tr("menu_undock_all_clean"))
        self.lang_menu.setTitle(tr("menu_language"))
        self.act_help.setText(f"{tr('menu_help_clean')}\tF1")

        self.btn_status_lang.setText(get_current_language().upper())
        self.btn_status_lang.setToolTip(tr("lang_tip"))
        self.btn_status_autodock.setToolTip(tr("cb_autodock_tip"))
        self.btn_status_help.setToolTip(tr("btn_help_tip"))
        self._update_autodock_pill()

        if hasattr(self, "placeholder"):
            self.placeholder.retranslate()
        if hasattr(self, "tab_widget") and hasattr(self.tab_widget, "retranslate"):
            self.tab_widget.retranslate()
        self._update_status_badge()

    def _update_status_badge(self, pt_pids: set[int] | None = None):
        if self._transient_status:
            return
        if pt_pids is None:
            pt_pids = get_packet_tracer_pids()
        if pt_pids:
            self._set_status_dot_color(STATUS_OK)
            count = len(self.docked_windows)
            if count == 1:
                self.status_label.setText(tr("status_connected_single_clean"))
            else:
                self.status_label.setText(tr("status_connected_clean", count=count))
            self.status_label.setStyleSheet(f"color: {TEXT_SECONDARY}; font-weight: 500;")
        else:
            self._set_status_dot_color(STATUS_ERR)
            self.status_label.setText(tr("status_disconnected_clean"))
            self.status_label.setStyleSheet(f"color: {TEXT_SECONDARY}; font-weight: 500;")

    # ------------------------------------------------------------------
    # Lifecycle, Periodic Scanning, Docking & Undocking
    # ------------------------------------------------------------------
    def _force_application_exit(self):
        """Single clean exit triggered when Packet Tracer closes."""
        logger.info("Packet Tracer closed, initiating clean exit.")
        self._is_pt_closing_exit = True
        self.close()

    def _periodic_check(self):
        """Single-pass 400ms periodic scanner for PT processes, main window, and device windows."""
        pt_pids = get_packet_tracer_pids()
        already_tracked = set(self.docked_windows.keys()) | self.temporarily_ignored_hwnds
        pt_gui_open, candidate_devices = scan_all_windows(pt_pids, ignored_hwnds=already_tracked) if pt_pids else (False, [])

        # Lifecycle management: stay open while PT runs; require MAX_DISCONNECT_TICKS grace before exit
        if pt_pids:
            if pt_gui_open or len(self.docked_windows) > 0:
                self._pt_was_connected = True
            self._pt_disconnect_counter = 0
        else:
            if self._pt_was_connected:
                self._pt_disconnect_counter += 1
                if self._pt_disconnect_counter >= MAX_DISCONNECT_TICKS:
                    self._force_application_exit()
                    return

        # HWND recycling defense: remove stale destroyed HWNDs from temporarily_ignored_hwnds
        stale = {h for h in self.temporarily_ignored_hwnds if not win32gui.IsWindow(h)}
        self.temporarily_ignored_hwnds -= stale

        # Keep HostnameDetector's PID and HWND caches updated
        self.hostname_detector.update_pids(pt_pids)
        self.hostname_detector.update_docked_hwnds(set(self.docked_windows.keys()))
        self._update_status_badge(pt_pids)

        # Clean up dead docked windows
        dead_hwnds = [h for h, d in self.docked_windows.items() if not d.is_alive()]
        for h in dead_hwnds:
            self._cleanup_dead_hwnd(h)

        # Title synchronization with is_user_locked defense
        for i in range(self.tab_widget.count()):
            docked = self.tab_widget.get_docked_window(i)
            if docked and docked.is_alive():
                if is_hung_window(docked.hwnd):
                    continue
                try:
                    curr_pt_title = win32gui.GetWindowText(docked.hwnd).strip()
                    if curr_pt_title and curr_pt_title != docked.last_external_title:
                        if (
                            getattr(docked, "is_user_locked", False)
                            or getattr(docked, "is_user_manually_renamed", False)
                            or getattr(docked, "cli_detected_hostname", None)
                        ):
                            docked.last_external_title = curr_pt_title
                            continue
                        t_lower = curr_pt_title.lower()
                        if t_lower not in EXCLUDED_EXACT_TITLES and not any(t_lower.startswith(p) for p in EXCLUDED_TITLE_PREFIXES):
                            docked.last_external_title = curr_pt_title
                            docked.title = curr_pt_title
                            docked.custom_title = None
                            self.tab_widget.setTabText(i, curr_pt_title)
                except Exception:
                    pass

        # Auto-dock newly discovered candidate device
        if self.cb_autodock.isChecked() and pt_pids and candidate_devices:
            hwnd, title = candidate_devices[0]
            self.dock_window(hwnd, title)

    def dock_window(self, hwnd: int, title: str):
        if hwnd in self.docked_windows:
            return
        docked = DockedWindow(hwnd, title)
        tab_idx = self.tab_widget.add_device_tab(docked)
        if tab_idx < 0:
            self.temporarily_ignored_hwnds.add(hwnd)
            if getattr(docked, "last_dock_error", 0) == 5 and not self._uipi_warned:
                self._uipi_warned = True
                self._show_transient_status(
                    tr("status_uipi_error"),
                    color=STATUS_WARN,
                    duration_ms=8000,
                )
            return

        self.docked_windows[hwnd] = docked
        self.hostname_detector.update_docked_hwnds(set(self.docked_windows.keys()))
        self.hostname_detector.set_active_hwnd(hwnd)

        if self.stack.currentIndex() == 0:
            self.stack.setCurrentIndex(1)
        QTimer.singleShot(50, self._resize_active_tab)
        self._focus_timer.start(120)
        QTimer.singleShot(300, self.hostname_detector.trigger_check)

    def scan_and_dock(self):
        self._uipi_warned = False
        pt_pids = get_packet_tracer_pids(force_refresh=True)
        if not pt_pids:
            box = QMessageBox(QMessageBox.Icon.Information, tr("msg_pt_not_found_title"), tr("msg_pt_not_found_body"), parent=self)
            try:
                apply_dark_titlebar(int(box.winId()))
            except Exception:
                pass
            box.exec()
            return

        already_tracked = set(self.docked_windows.keys())
        self.temporarily_ignored_hwnds.clear()
        _, candidates = scan_all_windows(pt_pids, ignored_hwnds=already_tracked)
        if not candidates:
            box = QMessageBox(QMessageBox.Icon.Information, tr("msg_no_windows_title"), tr("msg_no_windows_body"), parent=self)
            try:
                apply_dark_titlebar(int(box.winId()))
            except Exception:
                pass
            box.exec()
            return

        for hwnd, title in candidates:
            self.dock_window(hwnd, title)

    def _on_device_undocked(self, hwnd: int):
        self.temporarily_ignored_hwnds.add(hwnd)
        self.docked_windows.pop(hwnd, None)
        self.hostname_detector.update_docked_hwnds(set(self.docked_windows.keys()))
        self._check_tab_count()

    def _on_device_closed(self, hwnd: int):
        self.docked_windows.pop(hwnd, None)
        self.temporarily_ignored_hwnds.discard(hwnd)
        self.hostname_detector.update_docked_hwnds(set(self.docked_windows.keys()))
        self._check_tab_count()

    def _cleanup_dead_hwnd(self, hwnd: int):
        for i in range(self.tab_widget.count()):
            docked = self.tab_widget.get_docked_window(i)
            if docked and docked.hwnd == hwnd:
                if hasattr(docked, "mark_dead"):
                    docked.mark_dead()
                elif hasattr(docked, "release_thread_attachment"):
                    docked.release_thread_attachment()
                host = self.tab_widget.widget(i)
                self.tab_widget.removeTab(i)
                if host:
                    host.deleteLater()
                break
        dead_ref = self.docked_windows.pop(hwnd, None)
        if dead_ref is not None and hasattr(dead_ref, "mark_dead"):
            dead_ref.mark_dead()
        self.temporarily_ignored_hwnds.discard(hwnd)
        self.hostname_detector.update_docked_hwnds(set(self.docked_windows.keys()))
        self._check_tab_count()

    def _check_tab_count(self):
        count = self.tab_widget.count()
        self._sync_tab_bar_state(count)
        if count == 0:
            self.stack.setCurrentIndex(0)

    def _undock_all_devices(self):
        self.tab_widget.undock_all()

    def closeEvent(self, event):
        """Single clean shutdown point. Cancels timers, thread, undocks windows, persists geometry."""
        self.timer.stop()
        if hasattr(self, "_status_timer"):
            self._status_timer.stop()
        if hasattr(self, "_focus_timer"):
            self._focus_timer.stop()
        if hasattr(self, "_first_run_timer"):
            self._first_run_timer.stop()
        if hasattr(self, "hostname_detector"):
            self.hostname_detector.stop()

        try:
            settings = load_settings()
            settings["geometry"] = self.saveGeometry().toHex().data().decode("ascii")
            save_settings(settings)
        except Exception as e:
            logger.debug("Failed to persist window geometry: %s", e)

        cleanup_all_docked_windows()
        self.docked_windows.clear()

        # If user manually closed via 'X' while PT is still running, prevent watcher from resurrecting it
        if not getattr(self, "_is_pt_closing_exit", False):
            try:
                active_pt_pids = get_packet_tracer_pids(force_refresh=True)
            except TypeError:
                active_pt_pids = get_packet_tracer_pids()
            if active_pt_pids:
                try:
                    mark_user_manually_closed(active_pt_pids)
                except Exception as e:
                    logger.debug("Failed to persist user_closed flag: %s", e)

        event.accept()
        QApplication.quit()
