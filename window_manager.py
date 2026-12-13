"""
Win32 Window Management and Reparenting Module for Packet Tracer Windows.
Engineered for 64-bit WinDLL safety, reference-counted cross-process keyboard input,
timeout-guarded messaging, single-pass window enumeration, and safe lifecycle cleanup.
"""

from __future__ import annotations

import logging
import atexit
import time
import ctypes
from ctypes import wintypes
import threading
import psutil
import win32gui
import win32con
import win32process
import win32api
import pywintypes

from config import (
    EXCLUDED_TITLE_PREFIXES,
    EXCLUDED_EXACT_TITLES,
    EXCLUDED_CLASSES,
    MIN_DEVICE_WINDOW_WIDTH,
    MIN_DEVICE_WINDOW_HEIGHT,
    MIN_RESTORED_WIDTH,
    MIN_RESTORED_HEIGHT,
    PID_CACHE_TTL,
    EMPTY_PID_CACHE_TTL,
    is_packet_tracer_process_name,
)

logger = logging.getLogger(__name__)

# Global registry of all currently docked windows for safe cleanup on exit
ALL_DOCKED_WINDOWS: dict[int, "DockedWindow"] = {}
_ALL_DOCKED_LOCK = threading.Lock()

# Reference-counted AttachThreadInput registry: (host_tid, child_tid) -> refcount
_ATTACHED_THREAD_REFS: dict[tuple[int, int], int] = {}
_ATTACH_LOCK = threading.Lock()

# Module-private WinDLL instances (never mutate process-global ctypes.windll singletons)
user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

# Complete 64-bit handle & pointer prototypes
user32.OpenDesktopW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
user32.OpenDesktopW.restype = wintypes.HDESK
user32.CloseDesktop.argtypes = [wintypes.HDESK]
user32.CloseDesktop.restype = wintypes.BOOL
user32.SetThreadDesktop.argtypes = [wintypes.HDESK]
user32.SetThreadDesktop.restype = wintypes.BOOL
user32.GetThreadDesktop.argtypes = [wintypes.DWORD]
user32.GetThreadDesktop.restype = wintypes.HDESK
user32.GetUserObjectInformationW.argtypes = [
    wintypes.HANDLE,
    ctypes.c_int,
    ctypes.c_void_p,
    wintypes.DWORD,
    ctypes.POINTER(wintypes.DWORD),
]
user32.GetUserObjectInformationW.restype = wintypes.BOOL
user32.IsHungAppWindow.argtypes = [wintypes.HWND]
user32.IsHungAppWindow.restype = wintypes.BOOL
user32.AttachThreadInput.argtypes = [wintypes.DWORD, wintypes.DWORD, wintypes.BOOL]
user32.AttachThreadInput.restype = wintypes.BOOL
user32.SetActiveWindow.argtypes = [wintypes.HWND]
user32.SetActiveWindow.restype = wintypes.HWND
user32.EnableWindow.argtypes = [wintypes.HWND, wintypes.BOOL]
user32.EnableWindow.restype = wintypes.BOOL
user32.RedrawWindow.argtypes = [wintypes.HWND, ctypes.c_void_p, ctypes.c_void_p, wintypes.UINT]
user32.RedrawWindow.restype = wintypes.BOOL
user32.SendMessageTimeoutW.argtypes = [
    wintypes.HWND,
    wintypes.UINT,
    wintypes.WPARAM,
    wintypes.LPARAM,
    wintypes.UINT,
    wintypes.UINT,
    ctypes.POINTER(ctypes.c_size_t),
]
user32.SendMessageTimeoutW.restype = ctypes.c_ssize_t

kernel32.GetCurrentThreadId.argtypes = []
kernel32.GetCurrentThreadId.restype = wintypes.DWORD

# Optional Windows 10 1803+ DPI Hosting Behavior support
try:
    user32.SetThreadDpiHostingBehavior.argtypes = [ctypes.c_int]
    user32.SetThreadDpiHostingBehavior.restype = ctypes.c_int
except AttributeError:
    pass

# Named Win32 constants
DPI_HOSTING_BEHAVIOR_DEFAULT = 0
DPI_HOSTING_BEHAVIOR_MIXED = 1
UOI_NAME = 2
# Least-privilege desktop access (read, create window, write, enumerate — NO journal/hook rights)
DESKTOP_LEAST_PRIVILEGE = 0x0001 | 0x0002 | 0x0040 | 0x0080  # 0x00C3
SMTO_ABORTIFHUNG = 0x0002
# Non-blocking full repaint flags (intentionally excludes synchronous RDW_UPDATENOW = 0x0100)
RDW_FULL_REFRESH = 0x0001 | 0x0002 | 0x0080  # INVALIDATE | ERASE | ALLCHILDREN


def safe_send_message(
    hwnd: int,
    msg: int,
    wparam: int = 0,
    lparam: int = 0,
    timeout_ms: int = 150,
) -> bool:
    """Timeout-guarded Win32 message dispatch that cannot deadlock on hung foreign windows."""
    if not hwnd or not win32gui.IsWindow(hwnd) or is_hung_window(hwnd):
        return False
    try:
        res_out = ctypes.c_size_t(0)
        ok = user32.SendMessageTimeoutW(
            hwnd,
            msg,
            wparam,
            lparam,
            SMTO_ABORTIFHUNG,
            timeout_ms,
            ctypes.byref(res_out),
        )
        return bool(ok)
    except Exception as e:
        logger.debug("safe_send_message failed hwnd=%s msg=0x%X: %s", hwnd, msg, e)
        return False


def _attach_thread_ref(host_tid: int, child_tid: int) -> bool:
    """Reference-counted AttachThreadInput(host_tid, child_tid, True)."""
    if not host_tid or not child_tid or host_tid == child_tid:
        return False
    pair = (host_tid, child_tid)
    with _ATTACH_LOCK:
        count = _ATTACHED_THREAD_REFS.get(pair, 0)
        if count == 0:
            try:
                ok = user32.AttachThreadInput(host_tid, child_tid, True)
                if not ok:
                    logger.debug("AttachThreadInput(True) returned FALSE for %s (err=%s)", pair, ctypes.get_last_error())
                    return False
            except Exception as e:
                logger.debug("AttachThreadInput(True) failed %s: %s", pair, e)
                return False
        _ATTACHED_THREAD_REFS[pair] = count + 1
    return True


def _detach_thread_ref(pair: tuple[int, int] | None) -> None:
    """Reference-counted AttachThreadInput(..., False); only detaches when last tab releases."""
    if not pair:
        return
    host_tid, child_tid = pair
    with _ATTACH_LOCK:
        count = _ATTACHED_THREAD_REFS.get(pair, 0)
        if count <= 0:
            return
        if count == 1:
            _ATTACHED_THREAD_REFS.pop(pair, None)
            # Only detach when invoked on the original GUI host thread (avoid console-ctrl thread mismatch)
            try:
                if win32api.GetCurrentThreadId() == host_tid:
                    user32.AttachThreadInput(host_tid, child_tid, False)
            except Exception as e:
                logger.debug("AttachThreadInput(False) failed %s: %s", pair, e)
        else:
            _ATTACHED_THREAD_REFS[pair] = count - 1


def cleanup_all_docked_windows() -> None:
    """Emergency and normal cleanup: undocks all windows cleanly before process exits."""
    with _ALL_DOCKED_LOCK:
        docked_list = list(ALL_DOCKED_WINDOWS.values())
    for docked in docked_list:
        try:
            docked.undock()
        except Exception as e:
            logger.warning("Undock cleanup error for hwnd=%s: %s", getattr(docked, "hwnd", None), e)


atexit.register(cleanup_all_docked_windows)

try:
    def _console_ctrl_handler(ctrl_type: int) -> bool:
        cleanup_all_docked_windows()
        return False

    win32api.SetConsoleCtrlHandler(_console_ctrl_handler, True)
except Exception as e:
    logger.debug("SetConsoleCtrlHandler registration skipped: %s", e)


def set_thread_dpi_hosting(behavior: int = DPI_HOSTING_BEHAVIOR_MIXED) -> int:
    """Sets thread DPI hosting behavior (MIXED=1 for embedded foreign windows). Returns previous behavior."""
    try:
        return user32.SetThreadDpiHostingBehavior(behavior)
    except Exception:
        return DPI_HOSTING_BEHAVIOR_DEFAULT


_desktop_ensured = False


def ensure_default_desktop(force: bool = False) -> None:
    """
    Switches thread to 'Default' desktop safely using least-privilege access rights
    and guarantees OpenDesktop handle closure via CloseDesktop().
    """
    global _desktop_ensured
    if _desktop_ensured and not force:
        return

    try:
        if not force:
            curr_desk = user32.GetThreadDesktop(kernel32.GetCurrentThreadId())
            if curr_desk:
                buf = ctypes.create_unicode_buffer(256)
                needed = wintypes.DWORD(0)
                if user32.GetUserObjectInformationW(
                    curr_desk, UOI_NAME, buf, ctypes.sizeof(buf), ctypes.byref(needed)
                ):
                    if buf.value.lower() == "default":
                        _desktop_ensured = True
                        return
    except Exception as e:
        logger.debug("GetThreadDesktop check skipped: %s", e)

    hdesk = None
    try:
        hdesk = user32.OpenDesktopW("Default", 0, False, DESKTOP_LEAST_PRIVILEGE)
        if hdesk:
            if user32.SetThreadDesktop(hdesk):
                _desktop_ensured = True
    except Exception as e:
        logger.debug("ensure_default_desktop exception: %s", e)
    finally:
        if hdesk:
            try:
                user32.CloseDesktop(hdesk)
            except Exception:
                pass


def is_hung_window(hwnd: int) -> bool:
    """Checks if a window's thread/message queue is hung or unresponsive."""
    if not hwnd or not win32gui.IsWindow(hwnd):
        return False
    try:
        return bool(user32.IsHungAppWindow(hwnd))
    except Exception:
        return False


_CACHED_PT_PIDS: set[int] = set()
_LAST_FULL_PID_SCAN_TIME: float = 0.0
_PID_SCAN_LOCK = threading.Lock()


def get_packet_tracer_pids(force_refresh: bool = False) -> set[int]:
    """
    Returns all running process IDs corresponding to Cisco Packet Tracer.
    Uses TTL caching for both active and empty states to minimize idle CPU usage.
    """
    global _CACHED_PT_PIDS, _LAST_FULL_PID_SCAN_TIME
    now = time.monotonic()

    with _PID_SCAN_LOCK:
        if not force_refresh:
            if _CACHED_PT_PIDS:
                alive_pids = set()
                for pid in _CACHED_PT_PIDS:
                    try:
                        if psutil.pid_exists(pid):
                            p = psutil.Process(pid)
                            if p.is_running() and is_packet_tracer_process_name(p.name()):
                                alive_pids.add(pid)
                    except (psutil.NoSuchProcess, psutil.AccessDenied):
                        continue

                _CACHED_PT_PIDS = alive_pids
                if _CACHED_PT_PIDS and (now - _LAST_FULL_PID_SCAN_TIME < PID_CACHE_TTL):
                    return set(_CACHED_PT_PIDS)
            elif _LAST_FULL_PID_SCAN_TIME > 0.0 and (now - _LAST_FULL_PID_SCAN_TIME < EMPTY_PID_CACHE_TTL):
                return set()

        pids: set[int] = set()
        for proc in psutil.process_iter(["pid", "name"]):
            try:
                if is_packet_tracer_process_name(proc.info["name"]):
                    pids.add(proc.info["pid"])
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue

        _CACHED_PT_PIDS = pids
        _LAST_FULL_PID_SCAN_TIME = now
        return set(_CACHED_PT_PIDS)


def is_device_window(hwnd: int, pt_pids: set[int]) -> tuple[bool, str]:
    """
    7-layer verification ensuring ONLY true top-level Packet Tracer device windows
    (Router, Switch, PC, Server) are docked—never internal Qt widgets or modal dialogs.
    """
    if not win32gui.IsWindow(hwnd) or not win32gui.IsWindowVisible(hwnd) or is_hung_window(hwnd):
        return False, ""

    try:
        # Layer 1: Belongs to a running Packet Tracer process
        _, pid = win32process.GetWindowThreadProcessId(hwnd)
        if pid not in pt_pids:
            return False, ""

        # Layer 2: Top-level window (Parent == 0)
        if win32gui.GetParent(hwnd) != 0:
            return False, ""

        # Layer 3: Unowned window (GW_OWNER == 0)
        if win32gui.GetWindow(hwnd, win32con.GW_OWNER) != 0:
            return False, ""

        # Layer 4: Qt top-level window class
        class_name = win32gui.GetClassName(hwnd).lower()
        if class_name in EXCLUDED_CLASSES:
            return False, ""
        if not ("qwindow" in class_name or "qt" in class_name):
            return False, ""

        # Layer 5: Resizable/maximizable style
        style = win32gui.GetWindowLong(hwnd, win32con.GWL_STYLE)
        if not (style & win32con.WS_MAXIMIZEBOX) or not (style & win32con.WS_THICKFRAME):
            return False, ""

        # Layer 6: Non-excluded title
        title = win32gui.GetWindowText(hwnd).strip()
        if not title:
            return False, ""
        title_lower = title.lower()
        if title_lower in EXCLUDED_EXACT_TITLES:
            return False, ""
        for prefix in EXCLUDED_TITLE_PREFIXES:
            if title_lower.startswith(prefix):
                return False, ""

        # Layer 7: Minimum physical dimensions
        rect = win32gui.GetWindowRect(hwnd)
        if (rect[2] - rect[0]) < MIN_DEVICE_WINDOW_WIDTH or (rect[3] - rect[1]) < MIN_DEVICE_WINDOW_HEIGHT:
            return False, ""

        return True, title
    except Exception:
        return False, ""


def scan_all_windows(
    pt_pids: set[int],
    ignored_hwnds: set[int] | None = None,
) -> tuple[bool, list[tuple[int, str]]]:
    """
    Single-pass EnumWindows checking both PT main window presence and candidate device windows.
    Returns: (is_main_window_present, [(hwnd, title), ...])
    """
    main_found = False
    devices: list[tuple[int, str]] = []
    if ignored_hwnds is None:
        ignored_hwnds = set()

    def enum_cb(hwnd: int, _):
        nonlocal main_found
        if not win32gui.IsWindow(hwnd) or not win32gui.IsWindowVisible(hwnd) or is_hung_window(hwnd):
            return True
        try:
            _, pid = win32process.GetWindowThreadProcessId(hwnd)
            if pid not in pt_pids:
                return True

            title = win32gui.GetWindowText(hwnd).strip()
            title_lower = title.lower()

            # Main Packet Tracer window check
            if "cisco packet tracer" in title_lower or "packet tracer" in title_lower:
                if title_lower in EXCLUDED_EXACT_TITLES or any(
                    title_lower.startswith(p) for p in EXCLUDED_TITLE_PREFIXES
                ):
                    main_found = True
                    return True

            # Device window candidate check
            if hwnd not in ignored_hwnds:
                is_dev, dev_title = is_device_window(hwnd, pt_pids)
                if is_dev:
                    devices.append((hwnd, dev_title))
        except Exception as e:
            logger.debug("EnumWindows callback error hwnd=%s: %s", hwnd, e)
        return True

    try:
        win32gui.EnumWindows(enum_cb, None)
    except Exception as e:
        logger.warning("EnumWindows scan failed: %s", e)

    return main_found, devices


class DockedWindow:
    """Manages reparenting, reference-counted keyboard focus, resizing, and safe undocking."""

    def __init__(self, hwnd: int, title: str):
        self.hwnd = hwnd
        self.title = title
        self.last_external_title = title
        self.custom_title: str | None = None
        self.is_user_locked = False
        self.is_user_manually_renamed = False
        self.cli_detected_hostname: str | None = None
        self.original_parent: int | None = None
        self.original_style: int | None = None
        self.original_ex_style: int | None = None
        self.original_rect: tuple[int, int, int, int] | None = None
        self.is_docked = False
        self.last_dock_error: int = 0
        self._attached_pair: tuple[int, int] | None = None

    def _rollback_dock_styles(self) -> None:
        """Restores original parent and styles cleanly if docking fails mid-sequence."""
        try:
            if win32gui.IsWindow(self.hwnd):
                win32gui.SetParent(self.hwnd, self.original_parent or 0)
                if self.original_style is not None:
                    win32gui.SetWindowLong(self.hwnd, win32con.GWL_STYLE, self.original_style)
                if self.original_ex_style is not None:
                    win32gui.SetWindowLong(self.hwnd, win32con.GWL_EXSTYLE, self.original_ex_style)
                win32gui.SetWindowPos(
                    self.hwnd, 0, 0, 0, 0, 0,
                    win32con.SWP_NOMOVE | win32con.SWP_NOSIZE | win32con.SWP_NOZORDER | win32con.SWP_FRAMECHANGED,
                )
        except Exception as e:
            logger.debug("Dock rollback failed for hwnd=%s: %s", self.hwnd, e)

    def dock(self, container_hwnd: int, width: int, height: int) -> bool:
        """
        Reparents the device window into container_hwnd safely:
        1. Temporarily set Mixed DPI hosting (restored in finally)
        2. Restore minimized/maximized state so geometry and styles are clean
        3. Save original styles & rect, apply WS_CHILD + WS_EX_CONTROLPARENT + WS_THICKFRAME
        4. Call SetParent and verify GetParent == container_hwnd (full rollback on failure)
        5. Acquire reference-counted thread input attachment
        """
        self.last_dock_error = 0
        if self.is_docked:
            return True
        if not win32gui.IsWindow(self.hwnd) or not win32gui.IsWindow(container_hwnd):
            return False
        if is_hung_window(self.hwnd):
            logger.debug("Skipping dock for hung hwnd=%s", self.hwnd)
            return False

        prev_dpi = set_thread_dpi_hosting(DPI_HOSTING_BEHAVIOR_MIXED)
        styles_modified = False
        reparented = False
        try:
            # Restore minimized or maximized device window before capturing original geometry/styles
            try:
                if win32gui.IsIconic(self.hwnd) or bool(
                    win32gui.GetWindowLong(self.hwnd, win32con.GWL_STYLE) & win32con.WS_MAXIMIZE
                ):
                    win32gui.ShowWindow(self.hwnd, win32con.SW_RESTORE)
            except Exception:
                pass

            self.original_parent = win32gui.GetParent(self.hwnd)
            self.original_style = win32gui.GetWindowLong(self.hwnd, win32con.GWL_STYLE)
            self.original_ex_style = win32gui.GetWindowLong(self.hwnd, win32con.GWL_EXSTYLE)
            rect = win32gui.GetWindowRect(self.hwnd)
            # Only remember valid on-screen rects (ignore Windows minimized -32000 coords)
            if rect[0] > -10000 and rect[1] > -10000:
                self.original_rect = rect

            # Keep WS_THICKFRAME so Packet Tracer's Qt layout allows smooth resizing
            child_style = (
                self.original_style
                & ~(
                    win32con.WS_POPUP
                    | win32con.WS_CAPTION
                    | win32con.WS_MINIMIZEBOX
                    | win32con.WS_MAXIMIZEBOX
                    | win32con.WS_MAXIMIZE
                    | win32con.WS_MINIMIZE
                    | win32con.WS_SYSMENU
                )
            ) | win32con.WS_CHILD | win32con.WS_VISIBLE | win32con.WS_CLIPCHILDREN | win32con.WS_CLIPSIBLINGS | win32con.WS_THICKFRAME

            child_ex_style = (self.original_ex_style & ~win32con.WS_EX_APPWINDOW) | win32con.WS_EX_CONTROLPARENT

            win32gui.SetWindowLong(self.hwnd, win32con.GWL_STYLE, child_style)
            styles_modified = True
            win32gui.SetWindowLong(self.hwnd, win32con.GWL_EXSTYLE, child_ex_style)
            win32gui.SetParent(self.hwnd, container_hwnd)

            if win32gui.GetParent(self.hwnd) != container_hwnd:
                self._rollback_dock_styles()
                return False
            reparented = True

            current_thread_id = win32api.GetCurrentThreadId()
            child_thread_id, _ = win32process.GetWindowThreadProcessId(self.hwnd)
            if _attach_thread_ref(current_thread_id, child_thread_id):
                self._attached_pair = (current_thread_id, child_thread_id)

            self.is_docked = True
            with _ALL_DOCKED_LOCK:
                ALL_DOCKED_WINDOWS[self.hwnd] = self
            self.resize(width, height)
            return True
        except pywintypes.error as e:
            self.last_dock_error = getattr(e, "winerror", 0) or 0
            logger.warning("Win32 error docking hwnd=%s (winerror=%s): %s", self.hwnd, self.last_dock_error, e)
            if styles_modified or reparented:
                self.release_thread_attachment()
                with _ALL_DOCKED_LOCK:
                    ALL_DOCKED_WINDOWS.pop(self.hwnd, None)
                self.is_docked = False
                self._rollback_dock_styles()
            return False
        except Exception as e:
            logger.warning("Failed to dock hwnd=%s: %s", self.hwnd, e)
            if styles_modified or reparented:
                self.release_thread_attachment()
                with _ALL_DOCKED_LOCK:
                    ALL_DOCKED_WINDOWS.pop(self.hwnd, None)
                self.is_docked = False
                self._rollback_dock_styles()
            return False
        finally:
            set_thread_dpi_hosting(prev_dpi)

    def resize(self, width: int, height: int) -> None:
        """Resizes the embedded window to match the tab container bounds in physical pixels."""
        if not self.is_docked or not win32gui.IsWindow(self.hwnd) or is_hung_window(self.hwnd):
            return
        w = max(50, width)
        h = max(50, height)

        try:
            win32gui.SetWindowPos(
                self.hwnd,
                0,
                0,
                0,
                w,
                h,
                (
                    win32con.SWP_NOZORDER
                    | win32con.SWP_NOACTIVATE
                    | win32con.SWP_FRAMECHANGED
                    | win32con.SWP_SHOWWINDOW
                    | win32con.SWP_ASYNCWINDOWPOS
                ),
            )
            safe_send_message(self.hwnd, win32con.WM_SIZE, win32con.SIZE_RESTORED, (h << 16) | (w & 0xFFFF))
            user32.RedrawWindow(self.hwnd, None, None, RDW_FULL_REFRESH)
        except pywintypes.error as e:
            logger.warning("Resize failed for hwnd=%s: %s", self.hwnd, e)

    def release_thread_attachment(self) -> None:
        """Releases this window's reference on the shared AttachThreadInput pair."""
        if self._attached_pair:
            pair = self._attached_pair
            self._attached_pair = None
            _detach_thread_ref(pair)

    def mark_dead(self) -> None:
        """Cleans up local tracking for an externally destroyed window without calling Win32 on a recycled HWND."""
        self.release_thread_attachment()
        self.is_docked = False
        with _ALL_DOCKED_LOCK:
            if ALL_DOCKED_WINDOWS.get(self.hwnd) is self:
                ALL_DOCKED_WINDOWS.pop(self.hwnd, None)

    def undock(
        self,
        default_x: int = 150,
        default_y: int = 150,
        default_w: int = 800,
        default_h: int = 600,
    ) -> None:
        """
        Safely restores the window back to its independent top-level floating state.
        Only clears is_docked once SetParent(hwnd, 0) detachment is actually verified.
        """
        if not self.is_docked or not win32gui.IsWindow(self.hwnd):
            self.mark_dead()
            return
        if is_hung_window(self.hwnd):
            logger.warning("Skipping synchronous undock for hung hwnd=%s", self.hwnd)
            return

        try:
            # Step 1: Detach from container first
            win32gui.SetParent(self.hwnd, 0)

            # Step 2: Restore original styles
            if self.original_style is not None:
                win32gui.SetWindowLong(self.hwnd, win32con.GWL_STYLE, self.original_style)
            if self.original_ex_style is not None:
                win32gui.SetWindowLong(self.hwnd, win32con.GWL_EXSTYLE, self.original_ex_style)

            # Step 3: Reposition onto an active monitor and redraw frame
            if self.original_rect:
                x, y = self.original_rect[0], self.original_rect[1]
                w = max(MIN_RESTORED_WIDTH, self.original_rect[2] - self.original_rect[0])
                h = max(MIN_RESTORED_HEIGHT, self.original_rect[3] - self.original_rect[1])
                try:
                    if not win32api.MonitorFromRect((x, y, x + w, y + h), win32con.MONITOR_DEFAULTTONULL):
                        x, y, w, h = default_x, default_y, default_w, default_h
                except Exception:
                    pass
            else:
                x, y, w, h = default_x, default_y, default_w, default_h

            win32gui.SetWindowPos(
                self.hwnd,
                0,
                x,
                y,
                w,
                h,
                win32con.SWP_NOZORDER | win32con.SWP_FRAMECHANGED | win32con.SWP_SHOWWINDOW,
            )
        except pywintypes.error as e:
            logger.warning("Win32 error undocking hwnd=%s: %s", self.hwnd, e)
        except Exception as e:
            logger.warning("Undock failed for hwnd=%s: %s", self.hwnd, e)
        finally:
            try:
                detached = (not win32gui.IsWindow(self.hwnd)) or (win32gui.GetParent(self.hwnd) == 0)
            except pywintypes.error:
                detached = not win32gui.IsWindow(self.hwnd)
            if detached:
                self.release_thread_attachment()
                self.is_docked = False
                with _ALL_DOCKED_LOCK:
                    ALL_DOCKED_WINDOWS.pop(self.hwnd, None)

    def close(self) -> None:
        """Detaches the window from Qt, restores its top-level frame, and posts WM_CLOSE."""
        if not win32gui.IsWindow(self.hwnd):
            self.mark_dead()
            return

        if self.is_docked and not is_hung_window(self.hwnd):
            try:
                win32gui.SetParent(self.hwnd, 0)
                if self.original_style is not None:
                    win32gui.SetWindowLong(self.hwnd, win32con.GWL_STYLE, self.original_style)
                if self.original_ex_style is not None:
                    win32gui.SetWindowLong(self.hwnd, win32con.GWL_EXSTYLE, self.original_ex_style)
                # Include SWP_SHOWWINDOW so an inactive/hidden tab cannot become a hidden zombie if PT cancels close
                win32gui.SetWindowPos(
                    self.hwnd,
                    0,
                    0,
                    0,
                    0,
                    0,
                    (
                        win32con.SWP_NOMOVE
                        | win32con.SWP_NOSIZE
                        | win32con.SWP_NOZORDER
                        | win32con.SWP_FRAMECHANGED
                        | win32con.SWP_SHOWWINDOW
                    ),
                )
            except Exception as e:
                logger.debug("Pre-close undock error hwnd=%s: %s", self.hwnd, e)

        try:
            detached = (not win32gui.IsWindow(self.hwnd)) or (win32gui.GetParent(self.hwnd) == 0)
        except pywintypes.error:
            detached = not win32gui.IsWindow(self.hwnd)

        if detached:
            self.release_thread_attachment()
            self.is_docked = False
            with _ALL_DOCKED_LOCK:
                ALL_DOCKED_WINDOWS.pop(self.hwnd, None)

        try:
            if win32gui.IsWindow(self.hwnd):
                win32gui.PostMessage(self.hwnd, win32con.WM_CLOSE, 0, 0)
        except Exception as e:
            logger.debug("PostMessage(WM_CLOSE) failed hwnd=%s: %s", self.hwnd, e)

    def focus(self) -> None:
        """
        Cross-process keyboard focus transfer guarded against hung windows.
        Uses reference-counted thread input attachment and timeout-protected activation messages.
        """
        if not win32gui.IsWindow(self.hwnd) or is_hung_window(self.hwnd):
            return
        try:
            current_thread_id = win32api.GetCurrentThreadId()
            child_thread_id, _ = win32process.GetWindowThreadProcessId(self.hwnd)

            if current_thread_id != child_thread_id:
                if self._attached_pair is None:
                    if _attach_thread_ref(current_thread_id, child_thread_id):
                        self._attached_pair = (current_thread_id, child_thread_id)

            user32.SetActiveWindow(self.hwnd)
            win32gui.SetFocus(self.hwnd)

            safe_send_message(self.hwnd, win32con.WM_NCACTIVATE, 1, 0)
            safe_send_message(self.hwnd, win32con.WM_ACTIVATE, win32con.WA_ACTIVE, 0)
        except pywintypes.error as e:
            logger.warning("Win32 error setting focus on hwnd=%s: %s", self.hwnd, e)
        except Exception as e:
            logger.warning("Failed to set focus on hwnd=%s: %s", self.hwnd, e)

    def is_alive(self) -> bool:
        """Returns True if the underlying HWND still exists in Windows."""
        return bool(self.hwnd and win32gui.IsWindow(self.hwnd))
