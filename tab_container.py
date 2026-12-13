"""
Tab container widget hosting embedded Packet Tracer windows in PyQt6.
Manages native HWND container hosts, cross-process mouse/keyboard focus delegation,
integrated top-bar QTabBar support, and safe tab lifecycle actions.
"""

from __future__ import annotations

import logging
import ctypes
from ctypes import wintypes
import win32gui
import win32con
import pywintypes

from PyQt6.QtWidgets import (
    QApplication,
    QWidget,
    QTabBar,
    QStackedWidget,
    QVBoxLayout,
    QToolButton,
    QMenu,
    QInputDialog,
)
from PyQt6.QtCore import Qt, QTimer, QSize, pyqtSignal
from PyQt6.QtGui import QAction, QCursor, QPainter, QColor

from window_manager import (
    DockedWindow,
    set_thread_dpi_hosting,
    DPI_HOSTING_BEHAVIOR_MIXED,
    is_hung_window,
)
from ui_theme import BG_SURFACE, make_icon, apply_dark_titlebar
from i18n import tr

logger = logging.getLogger(__name__)

# Module-private user32 instance (never mutates process-global ctypes.windll.user32)
_user32 = ctypes.WinDLL("user32", use_last_error=True)
_user32.SendMessageTimeoutW.argtypes = [
    wintypes.HWND,
    wintypes.UINT,
    wintypes.WPARAM,
    ctypes.c_void_p,
    wintypes.UINT,
    wintypes.UINT,
    ctypes.POINTER(ctypes.c_size_t),
]
_user32.SendMessageTimeoutW.restype = ctypes.c_ssize_t
_user32.ShowWindowAsync.argtypes = [wintypes.HWND, ctypes.c_int]
_user32.ShowWindowAsync.restype = wintypes.BOOL

SMTO_ABORTIFHUNG = 0x0002
WM_SETTEXT = 0x000C


def safe_set_window_text(hwnd: int, text: str, timeout_ms: int = 250) -> bool:
    """Safely updates foreign window title using SendMessageTimeoutW to prevent GUI hang."""
    if not hwnd or not win32gui.IsWindow(hwnd) or is_hung_window(hwnd):
        return False
    try:
        buf = ctypes.create_unicode_buffer(text)
        result = ctypes.c_size_t(0)
        res = _user32.SendMessageTimeoutW(
            hwnd,
            WM_SETTEXT,
            0,
            ctypes.cast(buf, ctypes.c_void_p),
            SMTO_ABORTIFHUNG,
            timeout_ms,
            ctypes.byref(result),
        )
        return bool(res)
    except Exception as e:
        logger.debug("safe_set_window_text failed for hwnd=%s: %s", hwnd, e)
        return False


def _ensure_clip_styles(hwnd_container: int) -> None:
    """Ensures native host container has WS_CLIPCHILDREN | WS_CLIPSIBLINGS to eliminate paint artifacts."""
    try:
        cur_style = win32gui.GetWindowLong(hwnd_container, win32con.GWL_STYLE)
        required = win32con.WS_CLIPCHILDREN | win32con.WS_CLIPSIBLINGS
        if (cur_style & required) != required:
            win32gui.SetWindowLong(hwnd_container, win32con.GWL_STYLE, cur_style | required)
    except Exception as e:
        logger.debug("Failed to apply clip styles to container hwnd=%s: %s", hwnd_container, e)


class DeviceTabHost(QWidget):
    """A dedicated QWidget that hosts an embedded native HWND."""

    def __init__(self, docked_win: DockedWindow, parent: QWidget | None = None):
        super().__init__(parent)
        self.docked_win = docked_win
        self.suppress_show_focus = False
        self.setAttribute(Qt.WidgetAttribute.WA_NativeWindow, True)
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent, True)
        self.setMinimumSize(100, 100)
        self.setStyleSheet(f"background-color: {BG_SURFACE};")

        self._focus_timer = QTimer(self)
        self._focus_timer.setSingleShot(True)
        self._focus_timer.timeout.connect(self._apply_focus_if_visible)

    def _apply_focus_if_visible(self) -> None:
        if QApplication.activeModalWidget() is not None or QApplication.activePopupWidget() is not None:
            return
        if self.isVisible() and self.docked_win and self.docked_win.is_docked:
            self.docked_win.focus()

    def schedule_focus(self, delay_ms: int = 50) -> None:
        """Schedules owned debounced focus transfer, cancelled automatically if host is destroyed."""
        if self.docked_win and self.docked_win.is_docked:
            self._focus_timer.start(delay_ms)

    def paintEvent(self, event) -> None:
        """Paints a solid neutral charcoal background matching Packet Tracer's dark UI."""
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor(BG_SURFACE))

    def mousePressEvent(self, event):
        """When user clicks inside the container area, immediately delegate input focus to the child window."""
        super().mousePressEvent(event)
        if self.docked_win and self.docked_win.is_docked:
            self.docked_win.focus()

    def focusInEvent(self, event):
        """When the Qt host container receives keyboard focus, forward focus to the child window."""
        super().focusInEvent(event)
        self.schedule_focus(30)

    def resize_child_to_fill(self) -> None:
        """Calculates exact physical pixel bounds of host and resizes the child window."""
        if not self.docked_win or not self.docked_win.is_docked:
            return
        prev_dpi = set_thread_dpi_hosting(DPI_HOSTING_BEHAVIOR_MIXED)
        try:
            hwnd_container = int(self.winId())
            if not hwnd_container or not win32gui.IsWindow(hwnd_container):
                return
            if not win32gui.IsWindow(self.docked_win.hwnd):
                return

            _ensure_clip_styles(hwnd_container)
            rect = win32gui.GetClientRect(hwnd_container)
            w = rect[2] - rect[0]
            h = rect[3] - rect[1]
            if w > 10 and h > 10:
                self.docked_win.resize(w, h)
        except Exception as e:
            logger.debug("resize_child_to_fill error: %s", e)
        finally:
            set_thread_dpi_hosting(prev_dpi)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        if self.suppress_show_focus:
            return

        # Must enter MIXED DPI hosting BEFORE winId() creates the native container HWND
        prev_dpi = set_thread_dpi_hosting(DPI_HOSTING_BEHAVIOR_MIXED)
        try:
            hwnd_container = int(self.winId())
            if not hwnd_container or not win32gui.IsWindow(hwnd_container):
                return
            _ensure_clip_styles(hwnd_container)
            rect = win32gui.GetClientRect(hwnd_container)
            w = rect[2] - rect[0]
            h = rect[3] - rect[1]
            if not self.docked_win.is_docked:
                if self.docked_win.dock(hwnd_container, w, h):
                    self.schedule_focus(50)
            else:
                self.resize_child_to_fill()
                self.schedule_focus(50)
        except Exception as e:
            logger.debug("DeviceTabHost.showEvent error: %s", e)
        finally:
            set_thread_dpi_hosting(prev_dpi)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self.resize_child_to_fill()


class _TabCloseButton(QToolButton):
    """Crisp cached vector close button embedded on each tab."""

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("tabCloseBtn")
        self.setFixedSize(18, 18)
        self.setCursor(Qt.CursorShape.ArrowCursor)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._icon_normal = make_icon("tab_close", "#7f838f", 12)
        self._icon_hover = make_icon("tab_close", "#f4f4f8", 12)
        self.setIcon(self._icon_normal)
        self.setIconSize(QSize(12, 12))

    def enterEvent(self, event) -> None:
        self.setIcon(self._icon_hover)
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self.setIcon(self._icon_normal)
        super().leaveEvent(event)


class _TopTabBar(QTabBar):
    """QTabBar that allows shrinking smoothly below natural tab width via scroll buttons."""

    def minimumSizeHint(self) -> QSize:
        sh = super().minimumSizeHint()
        return QSize(0, sh.height())


class PTTabWidget(QWidget):
    """
    Custom tab container supporting closing, undocking, renaming, context menus,
    and optional external tab bar placement (for integrated top titlebar tabs).
    """

    deviceUndocked = pyqtSignal(int)    # hwnd
    deviceClosed = pyqtSignal(int)      # hwnd
    tabRenamed = pyqtSignal(int, str)   # index, new_title
    unlockRequested = pyqtSignal(int)   # hwnd — resume automatic CLI hostname tracking
    currentChanged = pyqtSignal(int)    # index
    tabCountChanged = pyqtSignal(int)   # total tab count

    def __init__(self, parent: QWidget | None = None, external_tab_bar: bool = False):
        super().__init__(parent)
        self._external_tab_bar = external_tab_bar

        self._tab_bar = _TopTabBar(None if external_tab_bar else self)
        self._tab_bar.setObjectName("ptTabBar")
        self._tab_bar.setMovable(True)
        self._tab_bar.setExpanding(False)
        self._tab_bar.setDrawBase(False)
        self._tab_bar.setUsesScrollButtons(True)
        self._tab_bar.setElideMode(Qt.TextElideMode.ElideRight)
        self._tab_bar.setTabsClosable(False)
        self._tab_bar.setDocumentMode(True)

        self._pages = QStackedWidget(self)
        self._pages.setStyleSheet(f"background-color: {BG_SURFACE};")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        if not external_tab_bar:
            layout.addWidget(self._tab_bar)
        layout.addWidget(self._pages, 1)

        self._tab_bar.currentChanged.connect(self._on_bar_current_changed)
        self._tab_bar.tabMoved.connect(self._on_tab_moved)
        self._tab_bar.tabBarDoubleClicked.connect(self._on_tab_double_clicked)

        self._tab_bar.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self._tab_bar.customContextMenuRequested.connect(self._show_tab_context_menu)

    # ---- QTabWidget-compatible API ----

    def tabBar(self) -> QTabBar:
        return self._tab_bar

    def count(self) -> int:
        return self._tab_bar.count()

    def currentIndex(self) -> int:
        return self._tab_bar.currentIndex()

    def setCurrentIndex(self, index: int) -> None:
        if 0 <= index < self._tab_bar.count():
            self._tab_bar.setCurrentIndex(index)
            self._pages.setCurrentIndex(index)

    def widget(self, index: int) -> QWidget | None:
        if 0 <= index < self._pages.count():
            return self._pages.widget(index)
        return None

    def tabText(self, index: int) -> str:
        return self._tab_bar.tabText(index)

    def setTabText(self, index: int, text: str) -> None:
        self._tab_bar.setTabText(index, text)
        self._tab_bar.setTabToolTip(index, text)

    def retranslate(self) -> None:
        """Updates tooltips on all existing per-tab close buttons after a language switch."""
        tip = tr("tooltip_close")
        for i in range(self._tab_bar.count()):
            btn = self._tab_bar.tabButton(i, QTabBar.ButtonPosition.RightSide)
            if btn is not None:
                btn.setToolTip(tip)

    def addTab(self, widget: QWidget, label: str) -> int:
        self._pages.addWidget(widget)
        idx = self._tab_bar.addTab(label)
        self._tab_bar.setTabToolTip(idx, label)
        self._attach_close_button(idx)
        self.tabCountChanged.emit(self.count())
        return idx

    def removeTab(self, index: int) -> None:
        if index < 0 or index >= self._tab_bar.count():
            return
        w = self._pages.widget(index)
        if w is not None:
            self._pages.removeWidget(w)
        self._tab_bar.removeTab(index)
        cur = self._tab_bar.currentIndex()
        if 0 <= cur < self._pages.count():
            self._pages.setCurrentIndex(cur)
        self.tabCountChanged.emit(self.count())

    def _attach_close_button(self, index: int) -> None:
        btn = _TabCloseButton(self._tab_bar)
        btn.setToolTip(tr("tooltip_close"))
        btn.clicked.connect(lambda _checked=False, b=btn: self._on_close_button_clicked(b))
        self._tab_bar.setTabButton(index, QTabBar.ButtonPosition.RightSide, btn)

    def _on_close_button_clicked(self, btn: QToolButton) -> None:
        for i in range(self._tab_bar.count()):
            if self._tab_bar.tabButton(i, QTabBar.ButtonPosition.RightSide) is btn:
                self.close_tab(i)
                return

    def _on_tab_moved(self, from_index: int, to_index: int) -> None:
        """
        Keeps stacked DeviceTabHost widgets aligned when user drags tabs to reorder,
        suppressing spurious showEvent focus theft on transient neighboring hosts.
        """
        w = self._pages.widget(from_index)
        if w is None:
            return
        hosts = [self._pages.widget(i) for i in range(self._pages.count())]
        for h in hosts:
            if isinstance(h, DeviceTabHost):
                h.suppress_show_focus = True
        try:
            self._pages.blockSignals(True)
            self._pages.removeWidget(w)
            self._pages.insertWidget(to_index, w)
            cur = self._tab_bar.currentIndex()
            if 0 <= cur < self._pages.count():
                self._pages.setCurrentIndex(cur)
            self._pages.blockSignals(False)
        finally:
            for h in hosts:
                if isinstance(h, DeviceTabHost):
                    h.suppress_show_focus = False

        cur_host = self.widget(self._tab_bar.currentIndex())
        if isinstance(cur_host, DeviceTabHost):
            cur_host.schedule_focus(40)

    def _on_bar_current_changed(self, index: int) -> None:
        if 0 <= index < self._pages.count():
            self._pages.setCurrentIndex(index)
        self._on_tab_changed(index)
        self.currentChanged.emit(index)

    # ---- Device Docking & Lifecycle ----

    def add_device_tab(self, docked_win: DockedWindow) -> int:
        """Adds a new tab for the given DockedWindow and performs initial reparenting under MIXED DPI hosting."""
        prev_dpi = set_thread_dpi_hosting(DPI_HOSTING_BEHAVIOR_MIXED)
        try:
            host = DeviceTabHost(docked_win, self._pages)
            host.suppress_show_focus = True
            index = self.addTab(host, docked_win.title)
            self.setCurrentIndex(index)

            hwnd_container = int(host.winId())
            _ensure_clip_styles(hwnd_container)
            rect = win32gui.GetClientRect(hwnd_container)
            client_w = rect[2] - rect[0]
            client_h = rect[3] - rect[1]
            w = client_w if client_w > 50 else 800
            h = client_h if client_h > 50 else 600
            success = host.docked_win.dock(hwnd_container, w, h)
            host.suppress_show_focus = False
        finally:
            set_thread_dpi_hosting(prev_dpi)

        if success is False:
            self.removeTab(index)
            host.deleteLater()
            return -1

        host.schedule_focus(80)
        return index

    def get_docked_window(self, index: int) -> DockedWindow | None:
        """Returns the DockedWindow object for the tab at given index."""
        host = self.widget(index)
        if isinstance(host, DeviceTabHost):
            return host.docked_win
        return None

    def rename_tab(self, index: int, new_title: str, is_user: bool = False) -> None:
        """Renames a tab and synchronizes the underlying window title."""
        if index < 0 or index >= self.count():
            return
        new_title = new_title.strip()
        if not new_title:
            return

        self.setTabText(index, new_title)
        docked = self.get_docked_window(index)
        if docked:
            docked.title = new_title
            docked.custom_title = new_title
            docked.last_external_title = new_title
            if is_user:
                docked.is_user_locked = True
                docked.is_user_manually_renamed = True
            safe_set_window_text(docked.hwnd, new_title)
        self.tabRenamed.emit(index, new_title)

    def _on_tab_double_clicked(self, index: int) -> None:
        """Prompts to rename the tab (re-resolving by HWND after modal close to prevent index shift)."""
        if index < 0 or index >= self.count():
            return
        docked = self.get_docked_window(index)
        target_hwnd = docked.hwnd if docked else 0
        current_title = self.tabText(index)

        dlg = QInputDialog(self.window())
        dlg.setWindowTitle(tr("dlg_rename_title"))
        dlg.setLabelText(tr("dlg_rename_prompt"))
        dlg.setTextValue(current_title)
        dlg.resize(360, 120)
        try:
            apply_dark_titlebar(int(dlg.winId()))
        except Exception:
            pass

        ok = dlg.exec() == QInputDialog.DialogCode.Accepted
        new_title = dlg.textValue()

        # Re-resolve fresh tab index in case another tab closed while dialog was open
        fresh_idx = self.find_tab_by_hwnd(target_hwnd) if target_hwnd else index
        if fresh_idx < 0 or fresh_idx >= self.count():
            return

        if ok and new_title.strip():
            self.rename_tab(fresh_idx, new_title, is_user=True)

        host = self.widget(fresh_idx)
        if isinstance(host, DeviceTabHost):
            host.schedule_focus(80)

    def find_tab_by_hwnd(self, hwnd: int) -> int:
        """Finds current tab index for a specific HWND, immune to index shifting."""
        for i in range(self.count()):
            d = self.get_docked_window(i)
            if d and d.hwnd == hwnd:
                return i
        return -1

    def undock_tab(self, index: int) -> None:
        """Undocks the window at the specified tab and removes the tab only when detachment succeeds."""
        docked = self.get_docked_window(index)
        if not docked:
            if 0 <= index < self.count():
                host = self.widget(index)
                self.removeTab(index)
                if host:
                    host.deleteLater()
            return

        hwnd = docked.hwnd
        try:
            docked.undock()
        except Exception as e:
            logger.warning("Undock error for hwnd=%s: %s", hwnd, e)

        # Safety invariant: never destroy host HWND while child is still parented inside it
        if docked.is_docked and win32gui.IsWindow(hwnd):
            logger.warning("Aborting tab removal for hwnd=%s because window is still embedded.", hwnd)
            return

        fresh_index = self.find_tab_by_hwnd(hwnd)
        if fresh_index >= 0:
            host = self.widget(fresh_index)
            self.removeTab(fresh_index)
            if host:
                host.deleteLater()
        elif 0 <= index < self.count():
            host = self.widget(index)
            self.removeTab(index)
            if host:
                host.deleteLater()

        self.deviceUndocked.emit(hwnd)

    def close_tab(self, index: int) -> None:
        """Closes the device window and removes the tab only when detachment succeeds."""
        docked = self.get_docked_window(index)
        if not docked:
            return
        hwnd = docked.hwnd
        try:
            docked.close()
        except Exception as e:
            logger.warning("Close tab error for hwnd=%s: %s", hwnd, e)

        # Safety invariant: never destroy host HWND while child is still parented inside it
        if docked.is_docked and win32gui.IsWindow(hwnd):
            logger.warning("Aborting close_tab host removal for hwnd=%s because window is still embedded.", hwnd)
            return

        fresh_index = self.find_tab_by_hwnd(hwnd)
        if fresh_index >= 0:
            host = self.widget(fresh_index)
            self.removeTab(fresh_index)
            if host:
                host.deleteLater()
        self.deviceClosed.emit(hwnd)

    def undock_by_hwnd(self, hwnd: int) -> None:
        """Undocks a window by its unchanging HWND."""
        idx = self.find_tab_by_hwnd(hwnd)
        if idx >= 0:
            self.undock_tab(idx)

    def close_by_hwnd(self, hwnd: int) -> None:
        """Closes a window by its unchanging HWND."""
        idx = self.find_tab_by_hwnd(hwnd)
        if idx >= 0:
            self.close_tab(idx)

    def _on_tab_changed(self, index: int) -> None:
        """When active tab changes, show & resize current tab, hide all others, and transfer keyboard focus."""
        for i in range(self.count()):
            host = self.widget(i)
            docked = self.get_docked_window(i)
            if not docked or not docked.is_docked or not win32gui.IsWindow(docked.hwnd):
                continue
            if is_hung_window(docked.hwnd):
                continue

            try:
                if i == index:
                    _user32.ShowWindowAsync(docked.hwnd, win32con.SW_SHOW)
                    if isinstance(host, DeviceTabHost):
                        host.resize_child_to_fill()
                        host.schedule_focus(50)
                else:
                    _user32.ShowWindowAsync(docked.hwnd, win32con.SW_HIDE)
            except (pywintypes.error, OSError) as e:
                logger.debug("ShowWindowAsync failed for hwnd=%s: %s", docked.hwnd, e)

    def _show_tab_context_menu(self, point) -> None:
        tab_index = self._tab_bar.tabAt(point)
        if tab_index < 0:
            return

        docked = self.get_docked_window(tab_index)
        if not docked:
            return

        target_hwnd = docked.hwnd
        safe_title = docked.title.replace("&", "&&")
        menu = QMenu(self.window())

        def _do_rename():
            idx = self.find_tab_by_hwnd(target_hwnd)
            if idx >= 0:
                self._on_tab_double_clicked(idx)

        rename_act = QAction(f"{tr('menu_rename_clean')}  ({safe_title})", menu)
        rename_act.triggered.connect(_do_rename)
        menu.addAction(rename_act)

        if getattr(docked, "is_user_manually_renamed", False) or getattr(docked, "is_user_locked", False):
            def _do_unlock():
                idx = self.find_tab_by_hwnd(target_hwnd)
                if idx >= 0:
                    d = self.get_docked_window(idx)
                    if d:
                        d.is_user_locked = False
                        d.is_user_manually_renamed = False
                        d.cli_detected_hostname = None
                        self.unlockRequested.emit(target_hwnd)

            unlock_act = QAction(tr("menu_unlock_clean"), menu)
            unlock_act.triggered.connect(_do_unlock)
            menu.addAction(unlock_act)

        menu.addSeparator()

        undock_act = QAction(f"{tr('menu_undock_clean')}  ({safe_title})", menu)
        undock_act.triggered.connect(lambda: self.undock_by_hwnd(target_hwnd))
        menu.addAction(undock_act)

        close_act = QAction(f"{tr('menu_close_clean')}  ({safe_title})", menu)
        close_act.triggered.connect(lambda: self.close_by_hwnd(target_hwnd))
        menu.addAction(close_act)

        menu.addSeparator()

        undock_all_act = QAction(tr("menu_undock_all_clean"), menu)
        undock_all_act.triggered.connect(self.undock_all)
        menu.addAction(undock_all_act)

        menu.exec(QCursor.pos())

    def undock_all(self) -> None:
        """Undocks all tabs back to regular windows, safely stopping if a window fails to detach."""
        idx = 0
        while idx < self.count():
            count_before = self.count()
            self.undock_tab(idx)
            if self.count() == count_before:
                # Never forcibly delete a host whose foreign child window failed to undock
                idx += 1
