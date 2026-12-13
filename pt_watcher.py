"""
Packet Tracer Background Watcher Daemon.
Runs silently in the background with pythonw.exe or as a frozen --watcher process.
Monitors Cisco Packet Tracer lifecycle:
- Launches PT-Tabs when Packet Tracer starts.
- Never resurrects PT-Tabs if user intentionally closes it during an active PT session.
- Never kills a manually opened PT-Tabs instance when Packet Tracer was never active.
- Cleanly closes PT-Tabs when an active Packet Tracer session exits.
- Exits cleanly on Win32 stop event so PyInstaller --onefile cleans up its temp directory.
"""

from __future__ import annotations

import os
import sys
import time
import subprocess
import ctypes
from ctypes import wintypes
import psutil
import atexit

from settings_manager import (
    is_autostart_enabled,
    MAIN_SCRIPT,
    _get_pythonw_executable,
    is_user_manually_closed,
    clear_user_manually_closed,
    get_clean_subprocess_env,
    get_app_data_dir,
    sanitize_log_path,
)
from config import (
    APP_MUTEX_NAME,
    APP_WINDOW_TITLES,
    WATCHER_MUTEX_NAME,
    WATCHER_STOP_EVENT_NAME,
    WATCHER_LAUNCH_COOLDOWN,
    is_packet_tracer_process_name,
)

# Module-private WinDLL instances with complete 64-bit prototypes
_kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
_kernel32.CreateMutexW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR]
_kernel32.CreateMutexW.restype = wintypes.HANDLE
_kernel32.OpenMutexW.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.LPCWSTR]
_kernel32.OpenMutexW.restype = wintypes.HANDLE
_kernel32.CreateEventW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.BOOL, wintypes.LPCWSTR]
_kernel32.CreateEventW.restype = wintypes.HANDLE
_kernel32.ResetEvent.argtypes = [wintypes.HANDLE]
_kernel32.ResetEvent.restype = wintypes.BOOL
_kernel32.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
_kernel32.WaitForSingleObject.restype = wintypes.DWORD
_kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
_kernel32.CloseHandle.restype = wintypes.BOOL

_user32 = ctypes.WinDLL("user32", use_last_error=True)
try:
    _user32.AllowSetForegroundWindow.argtypes = [wintypes.DWORD]
    _user32.AllowSetForegroundWindow.restype = wintypes.BOOL
except AttributeError:
    pass

ERROR_ALREADY_EXISTS = 183
ERROR_ACCESS_DENIED = 5
SYNCHRONIZE = 0x00100000
WAIT_OBJECT_0 = 0x00000000
ASFW_ANY = 0xFFFFFFFF


def get_default_log_file() -> str:
    """Returns unified log path for watcher.log (respects portable.txt and %APPDATA%)."""
    return os.path.join(get_app_data_dir(), "watcher.log")


LOG_FILE = get_default_log_file()


def log(msg: str) -> None:
    """Writes sanitized, timestamped debug log message with atomic 1MB rotation."""
    try:
        safe_msg = sanitize_log_path(msg)
        if os.path.exists(LOG_FILE) and os.path.getsize(LOG_FILE) > 1024 * 1024:
            bak_file = LOG_FILE + ".bak"
            try:
                os.replace(LOG_FILE, bak_file)
            except Exception:
                pass
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] [PID:{os.getpid()}] {safe_msg}\n")
    except Exception:
        pass


def init_watcher_mutex():
    """Acquires single-instance mutex for watcher or returns None if already running."""
    mutex_handle = _kernel32.CreateMutexW(None, False, WATCHER_MUTEX_NAME)
    if ctypes.get_last_error() == ERROR_ALREADY_EXISTS or not mutex_handle:
        log("Single instance mutex already exists; watcher already active. Exiting.")
        if mutex_handle:
            _kernel32.CloseHandle(mutex_handle)
        return None

    atexit.register(lambda: _kernel32.CloseHandle(mutex_handle))
    log("Watcher mutex acquired successfully.")
    return mutex_handle


def _create_stop_event():
    """Creates and resets the named Win32 stop event used by stop_watcher_process() for clean exit."""
    try:
        evt = _kernel32.CreateEventW(None, True, False, WATCHER_STOP_EVENT_NAME)
        if evt:
            # Clear any stale signaled state if a previous stop_watcher_process() just ran
            _kernel32.ResetEvent(evt)
            atexit.register(lambda: _kernel32.CloseHandle(evt))
        return evt
    except Exception:
        return None


def _is_stop_requested(stop_event) -> bool:
    if not stop_event:
        return False
    try:
        return _kernel32.WaitForSingleObject(stop_event, 0) == WAIT_OBJECT_0
    except Exception:
        return False


def get_active_packet_tracer_pids() -> set[int]:
    """Returns the full set of active Cisco Packet Tracer process IDs (excluding installers)."""
    pids: set[int] = set()
    for proc in psutil.process_iter(["pid", "name"]):
        try:
            if is_packet_tracer_process_name(proc.info["name"]):
                pids.add(proc.info["pid"])
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
    return pids


def is_packet_tracer_running() -> bool:
    """Checks if any Packet Tracer process is currently active."""
    return bool(get_active_packet_tracer_pids())


def _frozen_exe_basename() -> str:
    return os.path.basename(sys.executable).lower() if getattr(sys, "frozen", False) else ""


def is_tab_manager_running() -> bool:
    """Checks if Tab Manager is active via application mutex, window title, or process cmdline."""
    # 1. Primary check: Win32 named mutex (ERROR_ACCESS_DENIED implies running elevated)
    try:
        h = _kernel32.OpenMutexW(SYNCHRONIZE, False, APP_MUTEX_NAME)
        if h:
            _kernel32.CloseHandle(h)
            return True
        if ctypes.get_last_error() == ERROR_ACCESS_DENIED:
            return True
    except Exception:
        pass

    # 2. Secondary check: Main window title
    try:
        import win32gui
        for title in APP_WINDOW_TITLES:
            hwnd = win32gui.FindWindow(None, title)
            if hwnd and win32gui.IsWindow(hwnd):
                return True
    except Exception:
        pass

    # 3. Tertiary check: Process command line
    my_pid = os.getpid()
    parent_pid = os.getppid() if getattr(sys, "frozen", False) else -1
    main_script_clean = MAIN_SCRIPT.lower().replace("\\", "/")
    frozen_name = _frozen_exe_basename()

    for proc in psutil.process_iter(["pid", "name", "cmdline"]):
        try:
            pid = proc.info["pid"]
            if pid == my_pid or pid == parent_pid:
                continue
            name = (proc.info["name"] or "").lower()
            raw_cmd = proc.info["cmdline"] or []
            if "python" in name:
                cmdline = " ".join(raw_cmd).lower().replace("\\", "/")
                if main_script_clean in cmdline and "--watcher" not in cmdline:
                    return True
            elif name.startswith("pt-tab-manager") or (frozen_name and name == frozen_name):
                cmdline_args = [str(a).lower() for a in raw_cmd]
                if cmdline_args and "--watcher" not in cmdline_args:
                    return True
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
    return False


def close_tab_manager() -> bool:
    """
    Posts WM_CLOSE to Tab Manager to trigger its clean graceful shutdown.
    Returns True if a close message was posted, False if no target or blocked by UIPI/AccessDenied.
    """
    posted = False
    try:
        import win32gui
        import win32process
        import win32con

        my_pid = os.getpid()
        frozen_name = _frozen_exe_basename()

        def enum_cb(hwnd: int, _):
            nonlocal posted
            if win32gui.IsWindow(hwnd) and win32gui.IsWindowVisible(hwnd):
                try:
                    title = win32gui.GetWindowText(hwnd).strip()
                    if any(title.startswith(t) for t in APP_WINDOW_TITLES):
                        _, pid = win32process.GetWindowThreadProcessId(hwnd)
                        if pid == my_pid:
                            return True
                        try:
                            proc = psutil.Process(pid)
                            p_name = (proc.name() or "").lower()
                            cmdline = " ".join(proc.cmdline() or []).lower().replace("\\", "/")
                            if (
                                "main.py" in cmdline
                                or p_name.startswith("pt-tab")
                                or (frozen_name and p_name == frozen_name)
                            ):
                                win32gui.PostMessage(hwnd, win32con.WM_CLOSE, 0, 0)
                                posted = True
                        except psutil.AccessDenied:
                            log("Tab Manager appears elevated; cannot send WM_CLOSE across UIPI.")
                        except psutil.NoSuchProcess:
                            pass
                except Exception:
                    pass
            return True

        win32gui.EnumWindows(enum_cb, None)
    except Exception as e:
        log(f"close_tab_manager error: {e}")
    return posted


def launch_tab_manager() -> None:
    """Launches Tab Manager in the interactive user desktop session with a clean environment."""
    if getattr(sys, "frozen", False):
        args = [sys.executable]
        cwd = os.path.dirname(sys.executable)
    else:
        pythonw_path = _get_pythonw_executable()
        args = [pythonw_path, MAIN_SCRIPT]
        cwd = os.path.dirname(MAIN_SCRIPT)

    log(f"Launching tab manager: {' '.join(args)} in {cwd}")

    try:
        CREATE_NEW_PROCESS_GROUP = 0x00000200
        startupinfo = subprocess.STARTUPINFO()
        startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        startupinfo.wShowWindow = 1  # SW_SHOWNORMAL
        try:
            _user32.AllowSetForegroundWindow(ASFW_ANY)
        except Exception:
            pass
        proc = subprocess.Popen(
            args,
            cwd=cwd,
            env=get_clean_subprocess_env(),
            creationflags=CREATE_NEW_PROCESS_GROUP,
            startupinfo=startupinfo,
            close_fds=True,
        )
        log(f"Tab manager launched, PID: {proc.pid}")
    except Exception as e:
        log(f"Failed to launch tab manager: {e}")


def step_watcher_once(state: dict, now: float) -> bool:
    """
    Executes a single watcher poll iteration (isolated for unit testing).
    Returns True if Packet Tracer is currently active.
    """
    pt_pids = get_active_packet_tracer_pids()
    pt_active = bool(pt_pids)

    if pt_active:
        state["was_pt_active"] = True
        state["consecutive_pt_closed"] = 0
        state["close_attempts"] = 0
        if not is_user_manually_closed(pt_pids):
            clear_user_manually_closed()
            in_grace = now < state["launch_grace_until"]
            if not in_grace and not is_tab_manager_running():
                if now - state["last_launch_time"] >= WATCHER_LAUNCH_COOLDOWN:
                    state["last_launch_time"] = now
                    state["launch_grace_until"] = now + 15.0
                    log(f"Packet Tracer active (PIDs={sorted(pt_pids)}) and Tab Manager not running. Launching Tab Manager.")
                    launch_tab_manager()
    else:
        state["consecutive_pt_closed"] += 1
        state["launch_grace_until"] = 0.0
        clear_user_manually_closed()

        # CRITICAL: Only close Tab Manager if Packet Tracer WAS actually active before exiting!
        # Never kill a manually opened Tab Manager when PT was never started.
        if state["was_pt_active"] and state["consecutive_pt_closed"] >= 2:
            if is_tab_manager_running():
                if state["close_attempts"] < 3:
                    state["close_attempts"] += 1
                    log("Packet Tracer closed. Closing Tab Manager.")
                    close_tab_manager()
                else:
                    # Stop spamming WM_CLOSE (e.g. elevated Tab Manager or open modal dialog)
                    state["was_pt_active"] = False
            else:
                state["was_pt_active"] = False
                state["close_attempts"] = 0

    return pt_active


def main() -> None:
    log("Starting pt_watcher...")
    mutex_handle = init_watcher_mutex()
    if not mutex_handle:
        sys.exit(0)

    stop_event = _create_stop_event()
    log("Entering main watcher loop.")

    state = {
        "was_pt_active": False,
        "consecutive_pt_closed": 0,
        "last_launch_time": -WATCHER_LAUNCH_COOLDOWN,
        "launch_grace_until": 0.0,
        "close_attempts": 0,
    }

    while True:
        if _is_stop_requested(stop_event):
            log("Stop event received. Exiting cleanly.")
            break

        pt_active = False
        try:
            if not is_autostart_enabled():
                log("Autostart is disabled in settings. Exiting watcher cleanly.")
                break
            pt_active = step_watcher_once(state, time.monotonic())
        except Exception as e:
            log(f"Unexpected exception in watcher loop: {e}")

        poll_interval = 1.0 if pt_active else 1.5
        if stop_event:
            if _kernel32.WaitForSingleObject(stop_event, int(poll_interval * 1000)) == WAIT_OBJECT_0:
                log("Stop event received during sleep. Exiting cleanly.")
                break
        else:
            time.sleep(poll_interval)

    log("Watcher main loop terminated.")


if __name__ == "__main__":
    main()
