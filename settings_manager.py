"""
Settings Manager and Windows Startup Integration for Packet Tracer Tabbed Device Manager.
Handles atomic JSON preferences, session flag IPC, HKCU Run integration,
log path sanitization, and graceful background watcher lifecycle management.
"""

from __future__ import annotations

import logging
import os
import re
import sys
import json
import time
import winreg
import subprocess
import ctypes
from ctypes import wintypes
import shutil
import psutil

from config import WATCHER_MUTEX_NAME, WATCHER_STOP_EVENT_NAME

logger = logging.getLogger(__name__)

# Module-private kernel32 instance with complete 64-bit handle prototypes
_kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
_kernel32.OpenMutexW.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.LPCWSTR]
_kernel32.OpenMutexW.restype = wintypes.HANDLE
_kernel32.OpenEventW.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.LPCWSTR]
_kernel32.OpenEventW.restype = wintypes.HANDLE
_kernel32.SetEvent.argtypes = [wintypes.HANDLE]
_kernel32.SetEvent.restype = wintypes.BOOL
_kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
_kernel32.CloseHandle.restype = wintypes.BOOL
_kernel32.GetUserDefaultUILanguage.argtypes = []
_kernel32.GetUserDefaultUILanguage.restype = wintypes.WORD

SYNCHRONIZE = 0x00100000
EVENT_MODIFY_STATE = 0x0002
ERROR_ACCESS_DENIED = 5


def sanitize_log_path(path_str: str) -> str:
    """Case-insensitively masks the user's home directory (both \\ and / forms) from log output."""
    if not path_str:
        return path_str
    user_profile = os.environ.get("USERPROFILE", "")
    if user_profile:
        path_str = re.sub(re.escape(user_profile), "<USER_HOME>", path_str, flags=re.IGNORECASE)
        posix_profile = user_profile.replace("\\", "/")
        if posix_profile != user_profile:
            path_str = re.sub(re.escape(posix_profile), "<USER_HOME>", path_str, flags=re.IGNORECASE)
    return path_str


def get_app_data_dir() -> str:
    """
    Returns unified writable directory for settings.json, app.log, watcher.log, and state flags.
    Respects portable.txt adjacent to the executable/script, falling back cleanly to %APPDATA%\\PTTabManager.
    """
    base_dir = os.path.dirname(
        os.path.abspath(sys.executable if getattr(sys, "frozen", False) else __file__)
    )
    if os.path.exists(os.path.join(base_dir, "portable.txt")):
        return base_dir

    app_data = os.environ.get("APPDATA") or os.environ.get("LOCALAPPDATA")
    if app_data:
        target_dir = os.path.join(app_data, "PTTabManager")
        try:
            os.makedirs(target_dir, exist_ok=True)
            return target_dir
        except Exception:
            pass
    return base_dir


def get_default_settings_file() -> str:
    """Returns the standard path for settings.json (APPDATA with portable.txt override)."""
    return os.path.join(get_app_data_dir(), "settings.json")


SETTINGS_FILE = get_default_settings_file()
USER_CLOSED_FLAG_FILE = os.path.join(os.path.dirname(SETTINGS_FILE), "user_closed.flag")


def _atomic_write_json(target_path: str, payload: dict) -> None:
    """Writes JSON atomically via a PID-scoped .tmp file, fsync, and os.replace with AV-lock retries."""
    temp_file = f"{target_path}.{os.getpid()}.tmp"
    try:
        target_dir = os.path.dirname(target_path)
        if target_dir:
            os.makedirs(target_dir, exist_ok=True)

        with open(temp_file, "w", encoding="utf-8") as f:
            json.dump(payload, f, indent=2, ensure_ascii=False)
            f.flush()
            os.fsync(f.fileno())

        for attempt in range(3):
            try:
                os.replace(temp_file, target_path)
                return
            except PermissionError:
                if attempt < 2:
                    time.sleep(0.1)
                else:
                    raise
    except Exception:
        logger.warning("Failed atomic JSON write to %s", sanitize_log_path(target_path), exc_info=True)
        try:
            if os.path.exists(temp_file):
                os.remove(temp_file)
        except Exception:
            pass


def mark_user_manually_closed(pt_pids: set[int] | list[int] | None = None) -> None:
    """Atomically records PT PIDs for which the user intentionally closed Tab Manager."""
    if not pt_pids:
        return
    _atomic_write_json(
        USER_CLOSED_FLAG_FILE,
        {"pids": list(pt_pids), "timestamp": time.time()},
    )


def clear_user_manually_closed() -> None:
    """Clears the user manually closed flag when Packet Tracer exits or a fresh PT session starts."""
    try:
        if os.path.exists(USER_CLOSED_FLAG_FILE):
            os.remove(USER_CLOSED_FLAG_FILE)
    except Exception as e:
        logger.debug("clear_user_manually_closed skipped: %s", e)


def get_clean_subprocess_env() -> dict[str, str]:
    """
    Returns an environment dictionary stripped of PyInstaller --onefile runtime variables.
    Prevents child processes spawned by a frozen executable from inheriting the parent's
    temporary _MEI directory (deleted when parent exits) or broken QT_PLUGIN_PATH.
    """
    env = os.environ.copy()
    strip_exact = {
        "_MEIPASS2",
        "QT_PLUGIN_PATH",
        "QML2_IMPORT_PATH",
        "TCL_LIBRARY",
        "TK_LIBRARY",
    }
    for key in list(env.keys()):
        if key in strip_exact or key.startswith("_PYI_"):
            env.pop(key, None)
    return env


def is_user_manually_closed(current_pt_pid: int | set[int] | list[int] | None = None) -> bool:
    """Checks if the user intentionally closed Tab Manager during the active PT session."""
    if not os.path.exists(USER_CLOSED_FLAG_FILE):
        return False
    try:
        if os.path.getsize(USER_CLOSED_FLAG_FILE) > 16384:
            return False
        with open(USER_CLOSED_FLAG_FILE, "r", encoding="utf-8") as f:
            content = f.read().strip()
            if not content:
                return False
            data = json.loads(content)
            if not isinstance(data, dict):
                return False
            raw_pids = data.get("pids", [])
            if not isinstance(raw_pids, list):
                return False
            suppressed_pids = {p for p in raw_pids if isinstance(p, int)}
            if not suppressed_pids:
                return False
            if current_pt_pid is None:
                return bool(suppressed_pids)
            if isinstance(current_pt_pid, (set, list, tuple)):
                if not current_pt_pid:
                    return False
                # Suppress ONLY if every active PT PID belongs to the dismissed session
                return all(pid in suppressed_pids for pid in current_pt_pid)
            return current_pt_pid in suppressed_pids
    except Exception:
        return False


RUN_KEY_PATH = r"Software\Microsoft\Windows\CurrentVersion\Run"
REG_VALUE_NAME = "PacketTracerTabManagerWatcher"

DEFAULT_SETTINGS: dict[str, object] = {
    "first_run": True,
    "autostart_with_pt": False,
    "always_on_top": True,
    "autodock": True,
    "language": "",  # Empty string indicates auto-detect from system
    "geometry": "",
}


def _get_watcher_script() -> str:
    """Locates pt_watcher.py or pt_watcher.pyw adjacent to the current directory."""
    base_dir = os.path.dirname(os.path.abspath(__file__))
    candidate_py = os.path.join(base_dir, "pt_watcher.py")
    if os.path.exists(candidate_py):
        return candidate_py
    return os.path.join(base_dir, "pt_watcher.pyw")


MAIN_SCRIPT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "main.py")


def get_system_language() -> str:
    """Detects Windows system UI language. Returns 'tr' if Turkish, else 'en'."""
    try:
        lang_id = _kernel32.GetUserDefaultUILanguage()
        if lang_id == 0x041F or (lang_id & 0xFF) == 0x1F:
            return "tr"
    except Exception as e:
        logger.debug("GetUserDefaultUILanguage failed: %s", e)
    return "en"


def get_language() -> str:
    """Returns the saved language preference ('tr' or 'en'), detecting system language if unset."""
    settings = load_settings()
    lang = settings.get("language", "")
    if isinstance(lang, str) and lang in ("tr", "en"):
        return lang
    return get_system_language()


def set_language(lang: str) -> None:
    """Saves validated language preference ('tr' or 'en') to settings.json."""
    if lang not in ("tr", "en"):
        return
    settings = load_settings()
    settings["language"] = lang
    save_settings(settings)


def load_settings() -> dict:
    """Loads settings from settings.json or returns defaults with strict schema validation."""
    if not os.path.exists(SETTINGS_FILE):
        return dict(DEFAULT_SETTINGS)

    try:
        if os.path.getsize(SETTINGS_FILE) > 65536:
            logger.warning("settings.json exceeds 64KB limit, resetting to defaults")
            return dict(DEFAULT_SETTINGS)

        with open(SETTINGS_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
            if not isinstance(data, dict):
                return dict(DEFAULT_SETTINGS)

            validated = dict(DEFAULT_SETTINGS)
            for k in ("first_run", "autostart_with_pt", "always_on_top", "autodock"):
                if k in data and isinstance(data[k], bool):
                    validated[k] = data[k]

            if "language" in data and isinstance(data["language"], str):
                if data["language"] in ("tr", "en", ""):
                    validated["language"] = data["language"]

            if "geometry" in data and isinstance(data["geometry"], str):
                geom = data["geometry"]
                if len(geom) <= 1024 and all(c in "0123456789abcdefABCDEF" for c in geom):
                    validated["geometry"] = geom

            return validated
    except Exception:
        logger.warning(
            "Failed to load settings from %s, using defaults",
            sanitize_log_path(SETTINGS_FILE),
            exc_info=True,
        )
        return dict(DEFAULT_SETTINGS)


def save_settings(settings: dict) -> None:
    """Saves settings dict to settings.json atomically."""
    _atomic_write_json(SETTINGS_FILE, settings)


def is_first_run() -> bool:
    """Returns True if the application is running for the first time."""
    return bool(load_settings().get("first_run", True))


def mark_first_run_completed() -> None:
    """Marks first run as completed."""
    settings = load_settings()
    settings["first_run"] = False
    save_settings(settings)


def is_autostart_enabled() -> bool:
    """Checks if autostart is enabled in user settings."""
    return bool(load_settings().get("autostart_with_pt", False))


def _is_windows_store_stub(path: str) -> bool:
    return "windowsapps" in path.lower()


def _get_pythonw_executable() -> str:
    """Safely locates real pythonw.exe (ignoring Microsoft Store WindowsApps stubs)."""
    candidate = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
    if os.path.isfile(candidate) and not _is_windows_store_stub(candidate):
        return os.path.abspath(candidate)

    base_dir = os.path.dirname(os.path.abspath(__file__))
    for venv_dir in (".venv", "venv"):
        venv_pyw = os.path.join(base_dir, venv_dir, "Scripts", "pythonw.exe")
        if os.path.isfile(venv_pyw):
            return os.path.abspath(venv_pyw)

    resolved = shutil.which("pythonw.exe")
    if resolved and os.path.isabs(resolved) and os.path.isfile(resolved) and not _is_windows_store_stub(resolved):
        return resolved

    return os.path.abspath(sys.executable)


def _build_autostart_command() -> str:
    """Builds the quoted HKCU Run command for the current execution mode (frozen or script)."""
    if getattr(sys, "frozen", False):
        return f'"{os.path.abspath(sys.executable)}" --watcher'
    pythonw_path = _get_pythonw_executable()
    watcher_path = _get_watcher_script()
    return f'"{pythonw_path}" "{watcher_path}"'


def enable_watcher_autostart() -> bool:
    """
    Registers the watcher in HKCU Run key and starts the watcher process.
    Uses CreateKeyEx so fresh Windows user profiles missing the Run subkey succeed.
    Returns False (without enabling the setting) if Windows Registry write fails.
    """
    cmd = _build_autostart_command()
    try:
        with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, RUN_KEY_PATH, 0, winreg.KEY_SET_VALUE) as key:
            winreg.SetValueEx(key, REG_VALUE_NAME, 0, winreg.REG_SZ, cmd)
    except Exception:
        logger.warning("Failed to register autostart in Windows Registry", exc_info=True)
        return False

    settings = load_settings()
    settings["autostart_with_pt"] = True
    save_settings(settings)

    start_watcher_process()
    return True


def sync_autostart_registry_path() -> None:
    """
    Keeps the HKCU Run entry synchronized if the user moved the portable .exe
    to a different folder while autostart is enabled.
    """
    if not is_autostart_enabled():
        return
    expected = _build_autostart_command()
    try:
        with winreg.CreateKeyEx(
            winreg.HKEY_CURRENT_USER,
            RUN_KEY_PATH,
            0,
            winreg.KEY_QUERY_VALUE | winreg.KEY_SET_VALUE,
        ) as key:
            try:
                current, _ = winreg.QueryValueEx(key, REG_VALUE_NAME)
            except FileNotFoundError:
                current = ""
            if current != expected:
                winreg.SetValueEx(key, REG_VALUE_NAME, 0, winreg.REG_SZ, expected)
                logger.info("Updated HKCU Run autostart path for current executable location.")
    except Exception as e:
        logger.debug("sync_autostart_registry_path skipped: %s", e)


def disable_watcher_autostart() -> bool:
    """Removes the watcher from HKCU Run key and gracefully stops any running watcher daemon."""
    settings = load_settings()
    settings["autostart_with_pt"] = False
    save_settings(settings)

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY_PATH, 0, winreg.KEY_SET_VALUE) as key:
            winreg.DeleteValue(key, REG_VALUE_NAME)
    except (FileNotFoundError, OSError):
        pass

    stop_watcher_process()
    return True


def _is_watcher_process_info(name: str, raw_cmdline: list[str] | None) -> bool:
    """Matches both script-mode (pt_watcher.py/pyw) and frozen (--watcher) daemons while protecting dev tools."""
    name_low = (name or "").lower()
    cmdline = [str(arg).strip() for arg in (raw_cmdline or []) if str(arg).strip()]
    if not cmdline:
        return False

    dev_tools = {
        "pytest", "unittest", "pylint", "flake8", "ruff",
        "mypy", "black", "coverage", "pyinstaller", "debugpy",
    }

    # Check only executable name and script/module tokens (never parent user directory names like C:\Users\Black\)
    exe_stem = os.path.splitext(os.path.basename(name_low.replace("/", "\\")))[0]
    if exe_stem in dev_tools:
        return False

    args_after_exe = cmdline[1:]
    args_low = [a.lower() for a in args_after_exe]

    # Frozen standalone executable running in --watcher mode
    if "--watcher" in args_low and (
        name_low.startswith("pt-tab")
        or (getattr(sys, "frozen", False) and name_low == os.path.basename(sys.executable).lower())
    ):
        return True

    # Script mode: python/pythonw directly executing pt_watcher.py or pt_watcher.pyw (not -m/-c or dev tools)
    if "python" in name_low:
        if any(flag in args_low for flag in ("-m", "-c")):
            return False
        for arg in args_low:
            base = os.path.basename(arg.replace("/", "\\"))
            stem = os.path.splitext(base)[0]
            if stem in dev_tools:
                return False
        for arg in args_low:
            if arg.startswith("-"):
                continue
            base = os.path.basename(arg.replace("/", "\\"))
            return base in ("pt_watcher.pyw", "pt_watcher.py")

    return False


def is_watcher_running() -> bool:
    """Checks if the watcher daemon is currently active via named mutex or process scan."""
    try:
        h = _kernel32.OpenMutexW(SYNCHRONIZE, False, WATCHER_MUTEX_NAME)
        if h:
            _kernel32.CloseHandle(h)
            return True
        if ctypes.get_last_error() == ERROR_ACCESS_DENIED:
            return True
    except Exception:
        pass

    my_pid = os.getpid()
    parent_pid = os.getppid() if getattr(sys, "frozen", False) else -1
    for proc in psutil.process_iter(["pid", "name", "cmdline"]):
        try:
            pid = proc.info["pid"]
            if pid == my_pid or pid == parent_pid:
                continue
            if _is_watcher_process_info(proc.info["name"], proc.info["cmdline"]):
                return True
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
    return False


def start_watcher_process() -> None:
    """Starts the watcher daemon silently in the background with a clean subprocess environment."""
    if is_watcher_running():
        return

    watcher_path = _get_watcher_script()
    if getattr(sys, "frozen", False):
        args = [sys.executable, "--watcher"]
        cwd = os.path.dirname(sys.executable)
    else:
        pythonw_path = _get_pythonw_executable()
        args = [pythonw_path, watcher_path]
        cwd = os.path.dirname(watcher_path)

    DETACHED_PROCESS = 0x00000008
    CREATE_NEW_PROCESS_GROUP = 0x00000200
    CREATE_NO_WINDOW = 0x08000000
    creationflags = DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP | CREATE_NO_WINDOW

    try:
        subprocess.Popen(
            args,
            cwd=cwd,
            env=get_clean_subprocess_env(),
            creationflags=creationflags,
            close_fds=True,
        )
    except Exception:
        logger.warning("Failed to start watcher process", exc_info=True)


def _signal_watcher_stop_event() -> bool:
    """Signals pt_watcher's named Win32 stop event so frozen --onefile daemons clean up _MEI temp folders."""
    try:
        h = _kernel32.OpenEventW(EVENT_MODIFY_STATE, False, WATCHER_STOP_EVENT_NAME)
        if h:
            try:
                return bool(_kernel32.SetEvent(h))
            finally:
                _kernel32.CloseHandle(h)
    except Exception:
        pass
    return False


def stop_watcher_process() -> None:
    """Gracefully requests pt_watcher shutdown via Win32 event, falling back to terminate() if unresponsive."""
    if _signal_watcher_stop_event():
        # Give watcher up to 2.5s to exit cleanly so PyInstaller cleans up its _MEI temp folder
        deadline = time.monotonic() + 2.5
        while time.monotonic() < deadline:
            if not is_watcher_running():
                return
            time.sleep(0.15)

    my_pid = os.getpid()
    parent_pid = os.getppid() if getattr(sys, "frozen", False) else -1
    for proc in psutil.process_iter(["pid", "name", "cmdline"]):
        try:
            pid = proc.info["pid"]
            if pid == my_pid or pid == parent_pid:
                continue
            if _is_watcher_process_info(proc.info["name"], proc.info["cmdline"]):
                proc.terminate()
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
