"""PT-Tabs (Packet Tracer Tabbed Device Manager) - Entry Point."""
from __future__ import annotations

import os
import sys

# Fast-path dispatch for --watcher BEFORE importing PyQt6 / UIA / COM (~60MB RAM saved)
if __name__ == "__main__" and "--watcher" in sys.argv:
    import pt_watcher
    pt_watcher.main()
    sys.exit(0)

import ctypes
from ctypes import wintypes
import logging
from logging.handlers import RotatingFileHandler
import win32gui
import win32con

from config import APP_MUTEX_NAME, APP_WINDOW_TITLES
from settings_manager import clear_user_manually_closed, get_app_data_dir, sanitize_log_path

_kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
_kernel32.CreateMutexW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR]
_kernel32.CreateMutexW.restype = wintypes.HANDLE
_kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
_kernel32.CloseHandle.restype = wintypes.BOOL
_app_mutex = None


class _SanitizingFormatter(logging.Formatter):
    """Redacts the current user's home directory from log messages and exception tracebacks."""
    def format(self, record: logging.LogRecord) -> str:
        return sanitize_log_path(super().format(record))


def _acquire_single_instance() -> bool:
    global _app_mutex
    handle = _kernel32.CreateMutexW(None, False, APP_MUTEX_NAME)
    if ctypes.get_last_error() == 183 or not handle:
        if handle:
            _kernel32.CloseHandle(handle)
        return False
    _app_mutex = handle
    return True


def _configure_logging() -> None:
    try:
        log_dir = get_app_data_dir()
        os.makedirs(log_dir, exist_ok=True)
        h = RotatingFileHandler(os.path.join(log_dir, "app.log"), maxBytes=2 * 1024 * 1024, backupCount=2, encoding="utf-8")
        h.setFormatter(_SanitizingFormatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s"))
        logging.basicConfig(level=logging.INFO, handlers=[h])
    except Exception:
        logging.basicConfig(level=logging.INFO, handlers=[logging.NullHandler()])


def _bring_window_to_front(hwnd: int) -> None:
    try:
        if hwnd and win32gui.IsWindow(hwnd):
            if win32gui.IsIconic(hwnd):
                win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
            win32gui.SetForegroundWindow(hwnd)
    except Exception:
        pass


def main() -> None:
    # Also handle --watcher fast-path when invoked via console/gui script entry point
    if "--watcher" in sys.argv:
        import pt_watcher
        pt_watcher.main()
        sys.exit(0)

    _configure_logging()
    logger = logging.getLogger("main")
    logger.info("main() started PID=%s", os.getpid())
    try:
        shell32 = ctypes.WinDLL("shell32")
        shell32.SetCurrentProcessExplicitAppUserModelID.argtypes = [wintypes.LPCWSTR]
        shell32.SetCurrentProcessExplicitAppUserModelID("pttabs.tabmanager.2.0")
    except Exception:
        pass
    if not _acquire_single_instance():
        logger.warning("Single instance mutex already held! Focusing existing window.")
        for t in APP_WINDOW_TITLES:
            hwnd = win32gui.FindWindow(None, t)
            if hwnd and win32gui.IsWindow(hwnd):
                _bring_window_to_front(hwnd)
                break
        sys.exit(0)
    try:
        os.environ.setdefault("QT_QPA_PLATFORM", "windows")
        from PyQt6.QtWidgets import QApplication
        from PyQt6.QtGui import QIcon
        from window_manager import ensure_default_desktop, cleanup_all_docked_windows
        from app import MainWindow, ICON_PATH

        clear_user_manually_closed()
        ensure_default_desktop()
        app = QApplication(sys.argv)
        app.setApplicationName("PT-Tabs")
        if os.path.exists(ICON_PATH):
            app.setWindowIcon(QIcon(ICON_PATH))
        app.aboutToQuit.connect(cleanup_all_docked_windows)
        window = MainWindow()
        window.show()
        window.raise_()
        window.activateWindow()
        _bring_window_to_front(int(window.winId()))
        sys.exit(app.exec())
    except Exception as e:
        logger.exception("Fatal exception in main(): %s", e)
        sys.exit(1)


if __name__ == "__main__":
    main()
