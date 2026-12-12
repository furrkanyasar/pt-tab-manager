"""
Visual theme, HiDPI vector icons, and Windows 11 DWM borderless frame utilities
for PT-Tabs (Cisco Packet Tracer Tabbed Device Manager).
Design language: matte obsidian-graphite surfaces,
tabs integrated into the top title bar, and zero visual clutter.
"""

from __future__ import annotations

import ctypes
from ctypes import wintypes
from functools import lru_cache
import sys

from PyQt6.QtCore import Qt, QPointF, QRectF
from PyQt6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap

# ---------------------------------------------------------------------------
# Color Palette — Neutral Obsidian-Graphite (harmonizes with Packet Tracer)
# ---------------------------------------------------------------------------
BG_CHROME = "#141417"        # Title/tab strip & bottom status strip
BG_SURFACE = "#1e1e21"       # Active tab, workspace canvas, DeviceTabHost
BG_ELEVATED = "#242429"      # Menus, hover pills, subtle cards
BG_HOVER = "#2c2c33"         # Button hover surface
BG_PRESSED = "#35353e"       # Button pressed surface
BORDER_SUBTLE = "#28282f"    # Hairline structural borders
BORDER_STRONG = "#3a3a44"    # Outlined buttons / inputs

TEXT_PRIMARY = "#e6e6eb"     # Active labels & headings
TEXT_SECONDARY = "#9a9da8"   # Inactive tabs, subtitles, shortcuts
TEXT_MUTED = "#686c77"       # Quiet status metadata

ACCENT = "#0ea5e9"           # Refined Cisco / Terminal technical blue
ACCENT_HOVER = "#38bdf8"
ACCENT_SUBTLE = "rgba(14, 165, 233, 0.14)"

STATUS_OK = "#22c55e"
STATUS_WARN = "#f59e0b"
STATUS_ERR = "#ef4444"
CLOSE_HOVER = "#c42b1c"


# ---------------------------------------------------------------------------
# Master Application Stylesheet
# ---------------------------------------------------------------------------
MODERN_DARK_STYLESHEET = f"""
QMainWindow, QDialog {{
    background-color: {BG_SURFACE};
    color: {TEXT_PRIMARY};
    font-family: "Segoe UI Variable Text", "Segoe UI", sans-serif;
}}

/* ---- Integrated Top Title & Tab Bar ---- */
QFrame#titleTabBar {{
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
        stop:0.00 {BG_CHROME},
        stop:0.973 {BG_CHROME},
        stop:0.974 {BORDER_SUBTLE},
        stop:1.00 {BORDER_SUBTLE});
    border: none;
}}

QLabel#appTitleMuted {{
    color: {TEXT_SECONDARY};
    font-size: 12px;
    font-weight: 600;
    padding-left: 2px;
    padding-right: 8px;
}}

QFrame#titleDivider {{
    background-color: {BORDER_SUBTLE};
}}

/* Top-bar utility icon buttons (+ Scan, Undock, Pin, Menu) */
QToolButton#titleIconBtn, QPushButton#titleIconBtn {{
    background-color: transparent;
    border: 1px solid transparent;
    border-radius: 5px;
    padding: 0px;
}}
QToolButton#titleIconBtn:hover, QPushButton#titleIconBtn:hover {{
    background-color: {BG_HOVER};
}}
QToolButton#titleIconBtn:pressed, QPushButton#titleIconBtn:pressed {{
    background-color: {BG_PRESSED};
}}
QToolButton#titleIconBtn:checked {{
    background-color: {ACCENT_SUBTLE};
    border: 1px solid rgba(14, 165, 233, 0.35);
}}
QToolButton#titleIconBtn::menu-indicator {{
    image: none;
    width: 0px;
}}

/* Native Windows 11-style Window Controls */
QPushButton#winCtrlBtn {{
    background-color: transparent;
    border: none;
    border-radius: 0px;
    padding: 0px;
}}
QPushButton#winCtrlBtn:hover {{
    background-color: {BG_HOVER};
}}
QPushButton#winCtrlBtn:pressed {{
    background-color: {BG_PRESSED};
}}

QPushButton#winCloseBtn {{
    background-color: transparent;
    border: none;
    border-radius: 0px;
    padding: 0px;
}}
QPushButton#winCloseBtn:hover {{
    background-color: {CLOSE_HOVER};
}}
QPushButton#winCloseBtn:pressed {{
    background-color: #a82417;
}}

/* ---- Integrated Top TabBar ---- */
QTabBar#ptTabBar {{
    background-color: transparent;
    border: none;
    qproperty-drawBase: 0;
}}
QTabBar#ptTabBar::tab {{
    background-color: transparent;
    color: {TEXT_SECONDARY};
    border: none;
    border-top: 2px solid transparent;
    border-right: 1px solid rgba(255, 255, 255, 0.045);
    border-top-left-radius: 6px;
    border-top-right-radius: 6px;
    padding: 0px 8px 1px 12px;
    margin-top: 4px;
    margin-right: 2px;
    min-width: 96px;
    max-width: 210px;
    height: 34px;
    font-size: 12px;
    font-weight: 500;
}}
QTabBar#ptTabBar::tab:hover:!selected {{
    background-color: #1c1c20;
    color: {TEXT_PRIMARY};
}}
QTabBar#ptTabBar::tab:selected {{
    background-color: {BG_SURFACE};
    color: {TEXT_PRIMARY};
    font-weight: 600;
    border-top: 2px solid {ACCENT};
    border-right: none;
}}
QTabBar#ptTabBar QToolButton {{
    background-color: {BG_CHROME};
    border: none;
    border-radius: 4px;
}}
QTabBar#ptTabBar QToolButton:hover {{
    background-color: {BG_HOVER};
}}

/* Custom per-tab close button */
QToolButton#tabCloseBtn {{
    background-color: transparent;
    border: none;
    border-radius: 4px;
    padding: 0px;
    margin-right: 2px;
}}
QToolButton#tabCloseBtn:hover {{
    background-color: rgba(255, 255, 255, 0.11);
}}
QToolButton#tabCloseBtn:pressed {{
    background-color: rgba(255, 255, 255, 0.18);
}}

/* ---- Sleek Dropdown & Context Menus ---- */
QMenu {{
    background-color: {BG_ELEVATED};
    color: {TEXT_PRIMARY};
    border: 1px solid {BORDER_STRONG};
    border-radius: 8px;
    padding: 6px 4px;
    font-size: 12px;
}}
QMenu::item {{
    padding: 7px 26px 7px 10px;
    border-radius: 5px;
    margin: 1px 3px;
}}
QMenu::item:selected {{
    background-color: {BG_HOVER};
    color: #ffffff;
}}
QMenu::item:disabled {{
    color: {TEXT_MUTED};
}}
QMenu::separator {{
    height: 1px;
    background-color: {BORDER_SUBTLE};
    margin: 5px 10px;
}}
QMenu::icon {{
    padding-left: 4px;
}}
QMenu::indicator {{
    width: 0px;
    height: 0px;
}}

/* ---- Minimalist Empty State ---- */
QFrame#emptyPlaceholder {{
    background-color: {BG_SURFACE};
    border: none;
}}
QLabel#emptyTitle {{
    color: {TEXT_PRIMARY};
    font-size: 15px;
    font-weight: 600;
}}
QLabel#emptyDesc {{
    color: {TEXT_SECONDARY};
    font-size: 12.5px;
}}
QFrame#hintPill {{
    background-color: {BG_ELEVATED};
    border: 1px solid {BORDER_SUBTLE};
    border-radius: 6px;
}}
QLabel#hintKey {{
    color: {TEXT_PRIMARY};
    background-color: {BG_HOVER};
    border: 1px solid {BORDER_STRONG};
    border-radius: 4px;
    padding: 1px 6px;
    font-size: 11px;
    font-weight: 600;
}}
QLabel#hintText {{
    color: {TEXT_SECONDARY};
    font-size: 11.5px;
}}
QPushButton#emptyScanBtn {{
    background-color: {BG_ELEVATED};
    color: {TEXT_PRIMARY};
    border: 1px solid {BORDER_STRONG};
    border-radius: 6px;
    padding: 7px 18px;
    font-size: 12px;
    font-weight: 600;
}}
QPushButton#emptyScanBtn:hover {{
    background-color: {BG_HOVER};
    border-color: {ACCENT};
    color: #ffffff;
}}
QPushButton#emptyScanBtn:pressed {{
    background-color: {BG_PRESSED};
}}

/* ---- Ultra-Slim Bottom Status Bar ---- */
QFrame#statusBarFrame {{
    background-color: {BG_CHROME};
    border-top: 1px solid {BORDER_SUBTLE};
}}
QLabel#statusLabel {{
    color: {TEXT_SECONDARY};
    font-size: 11.5px;
    font-weight: 500;
}}
QPushButton#statusPillBtn {{
    background-color: transparent;
    color: {TEXT_MUTED};
    border: none;
    border-radius: 4px;
    padding: 1px 7px;
    font-size: 11px;
    font-weight: 500;
}}
QPushButton#statusPillBtn:hover {{
    background-color: {BG_HOVER};
    color: {TEXT_PRIMARY};
}}

/* ---- Dialogs, Inputs & Buttons ---- */
QInputDialog, QMessageBox {{
    background-color: {BG_SURFACE};
    color: {TEXT_PRIMARY};
}}
QInputDialog QLabel, QMessageBox QLabel {{
    color: {TEXT_PRIMARY};
    font-size: 12.5px;
}}
QLineEdit {{
    background-color: {BG_CHROME};
    color: {TEXT_PRIMARY};
    border: 1px solid {BORDER_STRONG};
    border-radius: 5px;
    padding: 6px 10px;
    font-size: 12.5px;
    selection-background-color: {ACCENT};
}}
QLineEdit:focus {{
    border-color: {ACCENT};
}}
QPushButton {{
    background-color: {BG_ELEVATED};
    color: {TEXT_PRIMARY};
    border: 1px solid {BORDER_STRONG};
    border-radius: 6px;
    padding: 6px 14px;
    font-size: 12px;
    font-weight: 500;
}}
QPushButton:hover {{
    background-color: {BG_HOVER};
    border-color: #4b4b57;
}}
QPushButton:pressed {{
    background-color: {BG_PRESSED};
}}
QPushButton#primaryBtn {{
    background-color: {ACCENT};
    color: #ffffff;
    border: none;
    font-weight: 600;
}}
QPushButton#primaryBtn:hover {{
    background-color: {ACCENT_HOVER};
}}
QToolTip {{
    background-color: {BG_ELEVATED};
    color: {TEXT_PRIMARY};
    border: 1px solid {BORDER_STRONG};
    border-radius: 4px;
    padding: 4px 8px;
    font-size: 11.5px;
}}
QScrollBar:vertical {{
    width: 6px;
    background: transparent;
}}
QScrollBar::handle:vertical {{
    background: {BORDER_STRONG};
    border-radius: 3px;
    min-height: 24px;
}}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
    height: 0px;
}}
"""


# ---------------------------------------------------------------------------
# Crisp 2x Supersampled Vector Icon Generator (Zero External Dependencies)
# ---------------------------------------------------------------------------
@lru_cache(maxsize=64)
def make_icon(kind: str, color: str = "#b5b8c2", size: int = 16) -> QIcon:
    """Draws and caches crisp HiDPI vector icons scaled proportionally to `size`."""
    scale = 2
    px = size * scale
    pixmap = QPixmap(px, px)
    pixmap.fill(Qt.GlobalColor.transparent)
    pixmap.setDevicePixelRatio(scale)

    p = QPainter(pixmap)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    pen = QPen(QColor(color))
    pen.setWidthF(max(1.15, size * 0.088))
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    p.setPen(pen)

    s = float(size)
    c = s / 2.0

    if kind == "plus":
        m = s * 0.27
        p.drawLine(QPointF(c, m), QPointF(c, s - m))
        p.drawLine(QPointF(m, c), QPointF(s - m, c))

    elif kind == "menu":
        m = s * 0.22
        p.drawLine(QPointF(m, s * 0.30), QPointF(s - m, s * 0.30))
        p.drawLine(QPointF(m, s * 0.50), QPointF(s - m, s * 0.50))
        p.drawLine(QPointF(m, s * 0.70), QPointF(s - m, s * 0.70))

    elif kind == "pin":
        u = s / 16.0
        p.translate(c, c)
        p.rotate(45)
        p.drawLine(QPointF(-3.2 * u, -3.8 * u), QPointF(3.2 * u, -3.8 * u))
        p.drawLine(QPointF(-2.0 * u, -3.8 * u), QPointF(-2.0 * u, 0.4 * u))
        p.drawLine(QPointF(2.0 * u, -3.8 * u), QPointF(2.0 * u, 0.4 * u))
        p.drawLine(QPointF(-3.6 * u, 0.4 * u), QPointF(3.6 * u, 0.4 * u))
        p.drawLine(QPointF(0.0, 0.4 * u), QPointF(0.0, 5.2 * u))

    elif kind == "undock":
        u = s / 16.0
        p.drawRoundedRect(QRectF(2.6 * u, 5.0 * u, 8.2 * u, 8.2 * u), 1.4 * u, 1.4 * u)
        p.drawLine(QPointF(8.2 * u, 7.8 * u), QPointF(13.2 * u, 2.8 * u))
        p.drawLine(QPointF(9.6 * u, 2.8 * u), QPointF(13.2 * u, 2.8 * u))
        p.drawLine(QPointF(13.2 * u, 2.8 * u), QPointF(13.2 * u, 6.4 * u))

    elif kind == "win_min":
        pen.setWidthF(1.2)
        p.setPen(pen)
        m = s * 0.16
        p.drawLine(QPointF(m, c), QPointF(s - m, c))

    elif kind == "win_max":
        pen.setWidthF(1.15)
        p.setPen(pen)
        m = s * 0.18
        p.drawRoundedRect(QRectF(m, m, s - 2 * m, s - 2 * m), 1.0, 1.0)

    elif kind == "win_restore":
        pen.setWidthF(1.15)
        p.setPen(pen)
        # Fully bounded inside [0.14*s .. 0.86*s] so nothing ever clips at 12x12
        box = s * 0.56
        x0, y0 = s * 0.14, s * 0.30
        p.drawRoundedRect(QRectF(x0, y0, box, box), 0.9, 0.9)
        bx, by = s * 0.30, s * 0.14
        path = QPainterPath()
        path.moveTo(bx, y0)
        path.lineTo(bx, by)
        path.lineTo(bx + box, by)
        path.lineTo(bx + box, by + box)
        path.lineTo(x0 + box, by + box)
        p.drawPath(path)

    elif kind == "win_close":
        pen.setWidthF(1.25)
        p.setPen(pen)
        m = s * 0.22
        p.drawLine(QPointF(m, m), QPointF(s - m, s - m))
        p.drawLine(QPointF(s - m, m), QPointF(m, s - m))

    elif kind == "tab_close":
        pen.setWidthF(1.3)
        p.setPen(pen)
        m = s * 0.30
        p.drawLine(QPointF(m, m), QPointF(s - m, s - m))
        p.drawLine(QPointF(s - m, m), QPointF(m, s - m))

    elif kind == "checkbox_on":
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(ACCENT))
        p.drawRoundedRect(QRectF(1.0, 1.0, s - 2.0, s - 2.0), 3.2, 3.2)
        chk = QPen(QColor("#ffffff"))
        chk.setWidthF(1.75)
        chk.setCapStyle(Qt.PenCapStyle.RoundCap)
        chk.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        p.setPen(chk)
        p.drawLine(QPointF(s * 0.27, s * 0.52), QPointF(s * 0.44, s * 0.69))
        p.drawLine(QPointF(s * 0.44, s * 0.69), QPointF(s * 0.75, s * 0.33))

    elif kind == "checkbox_off":
        box_pen = QPen(QColor(BORDER_STRONG))
        box_pen.setWidthF(1.25)
        p.setPen(box_pen)
        p.setBrush(QColor(BG_SURFACE))
        p.drawRoundedRect(QRectF(1.5, 1.5, s - 3.0, s - 3.0), 3.0, 3.0)

    elif kind == "radio_on":
        ring = QPen(QColor(ACCENT))
        ring.setWidthF(1.4)
        p.setPen(ring)
        p.setBrush(QColor(BG_SURFACE))
        p.drawEllipse(QRectF(2.0, 2.0, s - 4.0, s - 4.0))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(ACCENT))
        p.drawEllipse(QRectF(s * 0.35, s * 0.35, s * 0.30, s * 0.30))

    elif kind == "radio_off":
        ring = QPen(QColor(BORDER_STRONG))
        ring.setWidthF(1.25)
        p.setPen(ring)
        p.setBrush(QColor(BG_SURFACE))
        p.drawEllipse(QRectF(2.0, 2.0, s - 4.0, s - 4.0))

    p.end()
    return QIcon(pixmap)


# ---------------------------------------------------------------------------
# Windows 10/11 DWM & Borderless Non-Client Frame Helpers (Private WinDLLs)
# ---------------------------------------------------------------------------
_user32 = ctypes.WinDLL("user32", use_last_error=True)
_dwmapi = ctypes.WinDLL("dwmapi", use_last_error=True)

# Always-available Win32 functions get guaranteed 64-bit prototypes individually
_user32.IsZoomed.argtypes = [wintypes.HWND]
_user32.IsZoomed.restype = wintypes.BOOL
_user32.ScreenToClient.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.POINT)]
_user32.ScreenToClient.restype = wintypes.BOOL
_user32.GetSystemMetrics.argtypes = [ctypes.c_int]
_user32.GetSystemMetrics.restype = ctypes.c_int

# Optional Windows 10 1607+ DPI-aware functions wrapped individually
try:
    _user32.GetDpiForWindow.argtypes = [wintypes.HWND]
    _user32.GetDpiForWindow.restype = wintypes.UINT
except AttributeError:
    pass

try:
    _user32.GetSystemMetricsForDpi.argtypes = [ctypes.c_int, wintypes.UINT]
    _user32.GetSystemMetricsForDpi.restype = ctypes.c_int
except AttributeError:
    pass

try:
    _dwmapi.DwmSetWindowAttribute.argtypes = [wintypes.HWND, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD]
    _dwmapi.DwmSetWindowAttribute.restype = ctypes.c_long
    _dwmapi.DwmExtendFrameIntoClientArea.argtypes = [wintypes.HWND, ctypes.c_void_p]
    _dwmapi.DwmExtendFrameIntoClientArea.restype = ctypes.c_long
except AttributeError:
    pass

# Named Win32/DWM constants
SM_CXSIZEFRAME = 32
SM_CYSIZEFRAME = 33
SM_CXPADDEDBORDER = 92
DWMWA_USE_IMMERSIVE_DARK_MODE_OLD = 19
DWMWA_USE_IMMERSIVE_DARK_MODE = 20
DWMWA_WINDOW_CORNER_PREFERENCE = 33
DWMWA_BORDER_COLOR = 34
DWMWA_CAPTION_COLOR = 35
DWMWCP_ROUND = 2


class NCCALCSIZE_PARAMS(ctypes.Structure):
    _fields_ = [("rgrc", wintypes.RECT * 3), ("lppos", ctypes.c_void_p)]


class DWM_MARGINS(ctypes.Structure):
    _fields_ = [
        ("cxLeftWidth", ctypes.c_int),
        ("cxRightWidth", ctypes.c_int),
        ("cyTopHeight", ctypes.c_int),
        ("cyBottomHeight", ctypes.c_int),
    ]


def _is_windows_11() -> bool:
    try:
        return sys.getwindowsversion().build >= 22000
    except Exception:
        return False


def get_frame_thickness(hwnd: int) -> tuple[int, int]:
    """Returns physical (frame_x, frame_y) resize border thickness for the window's DPI."""
    try:
        dpi = _user32.GetDpiForWindow(hwnd) or 96
        pad = _user32.GetSystemMetricsForDpi(SM_CXPADDEDBORDER, dpi)
        fx = _user32.GetSystemMetricsForDpi(SM_CXSIZEFRAME, dpi) + pad
        fy = _user32.GetSystemMetricsForDpi(SM_CYSIZEFRAME, dpi) + pad
        return fx, fy
    except Exception:
        pad = _user32.GetSystemMetrics(SM_CXPADDEDBORDER)
        fx = _user32.GetSystemMetrics(SM_CXSIZEFRAME) + pad
        fy = _user32.GetSystemMetrics(SM_CYSIZEFRAME) + pad
        return fx, fy


def is_window_zoomed(hwnd: int) -> bool:
    """Returns True if the Win32 HWND is currently maximized."""
    try:
        return bool(_user32.IsZoomed(hwnd))
    except Exception:
        return False


def screen_to_client(hwnd: int, x: int, y: int) -> tuple[int, int]:
    """Converts physical screen coordinates (x, y) to physical window client coordinates."""
    pt = wintypes.POINT(x, y)
    try:
        _user32.ScreenToClient(hwnd, ctypes.byref(pt))
    except Exception:
        pass
    return pt.x, pt.y


def apply_dark_titlebar(hwnd: int) -> None:
    """Enables Windows 10 (1809+) and Windows 11 dark titlebar & subtle dark border."""
    if not hwnd:
        return
    try:
        dark = ctypes.c_int(1)
        hr = _dwmapi.DwmSetWindowAttribute(
            hwnd, DWMWA_USE_IMMERSIVE_DARK_MODE, ctypes.byref(dark), ctypes.sizeof(dark)
        )
        if hr != 0:
            # Fallback for Windows 10 builds 1809–1909
            _dwmapi.DwmSetWindowAttribute(
                hwnd, DWMWA_USE_IMMERSIVE_DARK_MODE_OLD, ctypes.byref(dark), ctypes.sizeof(dark)
            )
        if _is_windows_11():
            border_bgr = ctypes.c_uint32(0x00342C2C)  # #2c2c34
            _dwmapi.DwmSetWindowAttribute(hwnd, DWMWA_BORDER_COLOR, ctypes.byref(border_bgr), ctypes.sizeof(border_bgr))
            caption_bgr = ctypes.c_uint32(0x00171414)  # #141417
            _dwmapi.DwmSetWindowAttribute(hwnd, DWMWA_CAPTION_COLOR, ctypes.byref(caption_bgr), ctypes.sizeof(caption_bgr))
    except Exception:
        pass


def apply_borderless_dwm_frame(hwnd: int) -> None:
    """
    Configures DWM drop shadow and rounded corners safely on both Windows 11 and Windows 10.
    Avoids the Windows 10 1px bright white top-line artifact by extending bottom margin on Win10.
    """
    if not hwnd:
        return
    apply_dark_titlebar(hwnd)
    try:
        if _is_windows_11():
            margins = DWM_MARGINS(0, 0, 1, 0)
            _dwmapi.DwmExtendFrameIntoClientArea(hwnd, ctypes.byref(margins))
            corner_pref = ctypes.c_int(DWMWCP_ROUND)
            _dwmapi.DwmSetWindowAttribute(
                hwnd, DWMWA_WINDOW_CORNER_PREFERENCE, ctypes.byref(corner_pref), ctypes.sizeof(corner_pref)
            )
        else:
            # On Windows 10, bottom 1px margin grants native DWM shadow without a white top hairline
            margins = DWM_MARGINS(0, 0, 0, 1)
            _dwmapi.DwmExtendFrameIntoClientArea(hwnd, ctypes.byref(margins))
    except Exception:
        pass
