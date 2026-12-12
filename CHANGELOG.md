# Changelog

All notable changes to PT Tabbed Device Manager (PT-Tabs) will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [2.0.0] - 2026-12-12

### Added
- **Modern Borderless Top-Tab UI (`ui_theme.py`, `app.py`):** Integrated top title-tab bar, matte obsidian-graphite theme, unified `☰` menu, Pin toggle, `+` scan button, minimalist empty state, and ultra-slim 24px status bar.
- **Custom Minimalist Brand Icon:** Crisp high-DPI vector icon (`assets/logo.png`, `assets/app_icon.ico`) representing tabbed network switching.
- **Additional Keyboard Shortcuts:** Added `Ctrl+Shift+U` (undock active tab) and `Ctrl+F4` / `Ctrl+Shift+W` (close active tab).
- **UIPI / Administrator Mismatch Warning:** Displays a clear status banner if Packet Tracer runs elevated (`ERROR_ACCESS_DENIED`) while PT-Tabs does not.
- **Portable Auto-Start Path Synchronization:** Automatically keeps the HKCU `Run` registry path updated if the standalone `.exe` is moved to another folder.
- **GitHub Actions CI Workflow (`.github/workflows/test.yml`):** Automated Windows test suite on Python 3.11 and 3.12.

### Changed
- **Fast-Path `--watcher` Startup:** `main.py` dispatches `--watcher` before importing PyQt6/COM/UIA, cutting background watcher memory footprint significantly.
- **Lean Portable Executable (`build_portable.py`):** Excludes unrelated heavy packages (`numpy`, `PIL`, `yaml`, `tkinter`, etc.) and uses relative paths for clean reproducible builds.
- **Single-Pass Window Discovery:** Unified `scan_all_windows()` performs one `EnumWindows` pass per poll tick with 7-layer window filtering and HWND recycling protection.
- **Windows 10 & 11 DWM Compatibility:** Proper DWM dark titlebar fallback (Win10 attr 19 / Win11 attr 20) and borderless frame margin handling for both Windows 10 and Windows 11.
- **Unified Storage & Log Privacy:** Consistent `%APPDATA%\PTTabManager` (or `portable.txt` override) for settings, flags, and logs with automatic `<USER_HOME>` path redaction.

### Fixed
- **Cross-Process Keyboard Focus:** Reference-counted `AttachThreadInput` chain prevents losing keyboard focus across multiple docked tabs and avoids deadlocks via `SendMessageTimeoutW`.
- **Watcher Lifecycle & First-Run Safety:** Tracks whether Packet Tracer was actually active before issuing `WM_CLOSE`, preventing the watcher from closing manually launched sessions; adds named Win32 stop event for clean frozen watcher shutdown with zero `_MEI` temp leaks.
- **64-Bit Win32 `ctypes` Safety & EDR Compliance:** Replaced global `ctypes.windll` mutations with module-private `WinDLL(..., use_last_error=True)` prototypes and least-privilege `OpenDesktopW` access rights.
- **Safe Undock & Multi-Monitor Geometry:** Preserves `is_docked` state if `SetParent(hwnd, 0)` fails, restores minimized/maximized PT windows before docking, restores thread DPI hosting behavior, and validates saved window geometry against active monitors.
- **Launchers (`run.bat`, `launch.vbs`):** Skips Microsoft Store `WindowsApps` Python stubs, validates Python 3.10+, handles setup errors cleanly, and encodes `launch.vbs` in UTF-16 LE BOM.

## [1.0.0] - 2026-09-28

### Added
- Initial release with automatic Packet Tracer device window docking, real-time CLI hostname synchronization, background watcher, bilingual Turkish/English UI, and portable `.exe` build support.

[2.0.0]: https://github.com/furrkanyasar/pt-tab-manager/releases/tag/v2.0.0
[1.0.0]: https://github.com/furrkanyasar/pt-tab-manager/releases/tag/v1.0.0
