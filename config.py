"""
Configuration settings, thresholds, and filters for Packet Tracer Tabbed Device Manager.
Centralizes all application constants, process identifiers, dimensions, and IPC keys.
"""

from __future__ import annotations

# Target process names (case-insensitive)
TARGET_PROCESS_NAMES: set[str] = {
    "packettracer.exe",
    "packet tracer.exe",
    "ciscopackettracer.exe",
    "packettracer7.exe",
    "packettracer8.exe",
    "packettracer9.exe",
}

# Installer/updater process substrings that must NEVER trigger PT detection
_EXCLUDED_PROCESS_KEYWORDS: tuple[str, ...] = (
    "setup",
    "install",
    "unins",
    "update",
    "patch",
    "downloader",
)


def is_packet_tracer_process_name(name: str | None) -> bool:
    """
    Returns True if the executable name belongs to Cisco Packet Tracer itself,
    strictly rejecting installers, updaters, and uninstallers.
    """
    if not name:
        return False
    low = name.strip().lower()
    if any(kw in low for kw in _EXCLUDED_PROCESS_KEYWORDS):
        return False
    return low in TARGET_PROCESS_NAMES or "packettracer" in low or "packet tracer" in low


# Canonical localized MainWindow titles used for single-instance focus & watcher IPC
APP_WINDOW_TITLES: tuple[str, ...] = (
    "Cisco Packet Tracer - Sekmeli Cihaz Yöneticisi",
    "Cisco Packet Tracer - Tabbed Device Manager",
)

# Window titles that belong to Packet Tracer but should NOT be docked into tabs
EXCLUDED_TITLE_PREFIXES: list[str] = [
    "cisco packet tracer",
    "packettracer",
    "packet tracer",
    "activity wizard",
    "etkinlik sihirbazı",
    "preferences",
    "tercihler",
    "options",
    "seçenekler",
    "about",
    "hakkında",
    "command log",
    "komut günlüğü",
    "save as",
    "open file",
    "kaydet",
    "dosya aç",
    "proje aç",
    "error",
    "hata",
    "warning",
    "uyarı",
    "confirm",
    "onay",
    "cluster",
    "küme",
    "simulation",
    "simülasyon",
    "dmp",
]

# Exact titles to exclude
EXCLUDED_EXACT_TITLES: set[str] = {
    "cisco packet tracer",
    "packettracer",
    "packet tracer",
    "preferences",
    "tercihler",
    "about",
    "hakkında",
    "network component",
    "simulation",
    "simülasyon",
    "command log",
}

# Excluded window class names (Qt internal menus, tooltips, dialogs, etc.)
EXCLUDED_CLASSES: set[str] = {
    "tooltips_class32",
    "qpopupmenu",
    "qtiplabel",
    "qt5qwindowpopupdrop",
    "qt6qwindowpopupdrop",
    "combobox",
    "#32770",  # Standard Windows dialog box / message box
}

# Minimum window dimensions for valid device windows
MIN_DEVICE_WINDOW_WIDTH: int = 350
MIN_DEVICE_WINDOW_HEIGHT: int = 250

# Minimum restored window dimensions (px) when undocking
MIN_RESTORED_WIDTH: int = 400
MIN_RESTORED_HEIGHT: int = 300

# Scanner timing and grace intervals
POLL_INTERVAL_MS: int = 400
MAX_DISCONNECT_TICKS: int = 6          # ~2.4s grace period before exit after PT closes
WATCHER_LAUNCH_COOLDOWN: float = 10.0  # Minimum seconds between consecutive watcher launches
PID_CACHE_TTL: float = 3.0             # Active process cache TTL in seconds
EMPTY_PID_CACHE_TTL: float = 1.0       # Idle scan throttle when PT is not running

# Centralized Win32 Named IPC Identifiers (Session-scoped Local\ namespace)
APP_MUTEX_NAME: str = "Local\\PacketTracerTabbedManager_App_Mutex"
WATCHER_MUTEX_NAME: str = "Local\\PacketTracerTabManager_Watcher_Mutex"
WATCHER_STOP_EVENT_NAME: str = "Local\\PacketTracerTabManager_Watcher_StopEvent"
