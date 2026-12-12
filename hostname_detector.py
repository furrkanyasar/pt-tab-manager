"""
Hostname and Device Name Detector for Cisco Packet Tracer.
Combines Windows UI Automation (UIA) direct terminal inspection with regex
pattern matching for real-time hostname extraction and synchronization.
"""

from __future__ import annotations

import logging
import re
import ctypes
from ctypes import wintypes
import threading
import win32gui
from PyQt6.QtCore import QObject, QThread, pyqtSignal
import uiautomation as auto

logger = logging.getLogger(__name__)

# Module-private user32 handle (never mutates process-global ctypes.windll.user32)
_user32 = ctypes.WinDLL("user32", use_last_error=True)
_user32.IsHungAppWindow.argtypes = [wintypes.HWND]
_user32.IsHungAppWindow.restype = wintypes.BOOL

# RFC 952/1123 Cisco IOS hostnames begin with a letter (prevents matching "--->", "...#", "1#")
PROMPT_PATTERN: re.Pattern = re.compile(r"^([A-Za-z][A-Za-z0-9_\-\.]*)(?:\([^\)]+\))?[>#]")
HOSTNAME_CMD_PATTERN: re.Pattern = re.compile(r"(?:^|[>#])\s*hostname\s+([A-Za-z][A-Za-z0-9_\-\.]*)", re.IGNORECASE)
CON0_PATTERN: re.Pattern = re.compile(r"^([A-Za-z][A-Za-z0-9_\-\.]*)\s+con0\s+is\s+now\s+available", re.IGNORECASE)
IPV4_PATTERN: re.Pattern = re.compile(r"^\d{1,3}(?:\.\d{1,3}){3}$")

# Disallowed prompt candidates that are command keywords or system words
COMMAND_KEYWORDS: set[str] = {
    "enable", "exit", "end", "quit", "show", "config", "configure",
    "terminal", "press", "return", "cisco", "invalid", "incomplete",
    "bytes", "boot", "rom", "rommon", "system", "image", "ok", "yes", "no",
    "hostname", "host",
}


def _is_valid_hostname(candidate: str) -> bool:
    return bool(candidate) and candidate.lower() not in COMMAND_KEYWORDS and not IPV4_PATTERN.match(candidate)


def extract_hostname_from_cli(cli_text: str) -> str | None:
    """
    Analyzes Cisco IOS terminal output buffer to extract current hostname.
    Scans the last 4000 characters and up to the last 50 lines for highest responsiveness.
    """
    if not cli_text:
        return None

    lines = [line.strip() for line in cli_text[-4000:].splitlines() if line.strip()]
    if not lines:
        return None

    for line in reversed(lines[-50:]):
        m = HOSTNAME_CMD_PATTERN.search(line)
        if m and _is_valid_hostname(m.group(1)):
            return m.group(1)

        m = PROMPT_PATTERN.match(line)
        if m and _is_valid_hostname(m.group(1)):
            return m.group(1)

        m = CON0_PATTERN.match(line)
        if m and _is_valid_hostname(m.group(1)):
            return m.group(1)

    return None


class CLIScannerThread(QThread):
    """
    Dedicated background worker thread that queries Packet Tracer CLI widgets
    via Windows UI Automation without ever blocking the Qt GUI thread.
    """
    hostnameDetected = pyqtSignal(int, str)  # (hwnd, new_hostname)

    def __init__(self, parent: QObject | None = None):
        super().__init__(parent)
        self._running = True
        self._trigger_event = threading.Event()
        self._lock = threading.Lock()
        self._active_hwnd: int = 0
        self._docked_hwnds: set[int] = set()
        self._last_detected: dict[int, str] = {}

    def set_active_hwnd(self, hwnd: int) -> None:
        with self._lock:
            self._active_hwnd = hwnd
        self._trigger_event.set()

    def clear_cached_hostname(self, hwnd: int) -> None:
        """Clears cached hostname for hwnd so re-enabling auto-naming triggers immediate re-sync."""
        with self._lock:
            self._last_detected.pop(hwnd, None)
        self._trigger_event.set()

    def update_docked_hwnds(self, hwnds: set[int]) -> None:
        with self._lock:
            self._docked_hwnds = set(hwnds)
            dead = [h for h in self._last_detected if h not in self._docked_hwnds]
            for h in dead:
                self._last_detected.pop(h, None)
        self._trigger_event.set()

    def trigger_immediate_check(self) -> None:
        self._trigger_event.set()

    def stop(self) -> None:
        """Stops the worker thread cleanly, preventing Qt fatal abort if a COM call stalls."""
        self._running = False
        self._trigger_event.set()
        if self.isRunning() and not self.wait(2000):
            logger.warning("CLIScannerThread did not exit within 2s (stalled UIA call); terminating.")
            self.terminate()
            self.wait(500)

    def run(self) -> None:
        try:
            with auto.UIAutomationInitializerInThread():
                tick_count = 0
                while self._running:
                    self._trigger_event.wait(timeout=0.25)
                    self._trigger_event.clear()

                    if not self._running:
                        break

                    tick_count += 1
                    with self._lock:
                        active_h = self._active_hwnd
                        all_h = list(self._docked_hwnds)

                    if active_h and active_h in all_h:
                        self._check_window(active_h)

                    if tick_count % 4 == 0:
                        for h in all_h:
                            if h != active_h and self._running:
                                self._check_window(h)
        except Exception as e:
            logger.debug("CLIScannerThread loop terminated with error: %s", e)

    def _check_window(self, hwnd: int) -> None:
        if not win32gui.IsWindow(hwnd):
            return
        try:
            if _user32.IsHungAppWindow(hwnd):
                return
        except Exception:
            pass

        try:
            ctrl = auto.ControlFromHandle(hwnd)
            if ctrl is None:
                return

            cli = ctrl.EditControl(ClassName="CCommandLine")
            if not cli.Exists(maxSearchSeconds=0.15):
                cli = ctrl.EditControl()
                if not cli.Exists(maxSearchSeconds=0.05):
                    return

            val = None
            try:
                pattern = cli.GetValuePattern()
                if pattern is not None:
                    val = pattern.Value
            except Exception:
                val = None

            if not val:
                try:
                    text_pattern = cli.GetTextPattern()
                    if text_pattern is not None:
                        val = text_pattern.DocumentRange.GetText(16384)
                        if not val:
                            val = text_pattern.DocumentRange.GetText(-1)
                except Exception:
                    val = None

            if not val:
                try:
                    val = cli.GetWindowText()
                except Exception:
                    val = None

            if not val:
                return

            detected = extract_hostname_from_cli(val)
            if detected:
                with self._lock:
                    last = self._last_detected.get(hwnd)
                    if detected != last:
                        self._last_detected[hwnd] = detected
                        should_emit = True
                    else:
                        should_emit = False
                if should_emit:
                    self.hostnameDetected.emit(hwnd, detected)
        except Exception as e:
            logger.debug("UIA scan error hwnd=%s: %s", hwnd, e)


class HostnameDetector(QObject):
    """Coordinator for Packet Tracer CLI hostname inspection wrapping CLIScannerThread."""

    hostnameDetected = pyqtSignal(str)            # Legacy compatibility signal
    deviceHostnameDetected = pyqtSignal(int, str) # (hwnd, hostname)

    def __init__(self, parent: QObject | None = None):
        super().__init__(parent)
        self.cached_pt_pids: set[int] = set()
        self._active_hwnd: int = 0

        self.scanner = CLIScannerThread(self)
        self.scanner.hostnameDetected.connect(self._on_scanner_detected)

    def update_pids(self, pids: set[int]) -> None:
        self.cached_pt_pids = pids

    def set_active_hwnd(self, hwnd: int) -> None:
        self._active_hwnd = hwnd
        self.scanner.set_active_hwnd(hwnd)

    def clear_cached_hostname(self, hwnd: int) -> None:
        self.scanner.clear_cached_hostname(hwnd)

    def update_docked_hwnds(self, hwnds: set[int]) -> None:
        self.scanner.update_docked_hwnds(hwnds)

    def trigger_check(self) -> None:
        """Triggers an immediate scan of the active CLI window."""
        self.scanner.trigger_immediate_check()

    def start(self) -> None:
        """Starts background UIA scanner thread."""
        if not self.scanner.isRunning():
            self.scanner.start()

    def stop(self) -> None:
        """Stops background UIA scanner thread."""
        self.scanner.stop()

    def _on_scanner_detected(self, hwnd: int, new_hostname: str) -> None:
        self.deviceHostnameDetected.emit(hwnd, new_hostname)
        if hwnd == self._active_hwnd:
            self.hostnameDetected.emit(new_hostname)
