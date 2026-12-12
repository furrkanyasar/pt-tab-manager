# Security Policy

## Supported Versions

| Version | Supported          |
| ------- | ------------------ |
| 2.0.x   | :white_check_mark: |
| < 2.0   | :x:                |

## Security Architecture & Transparency

PT Tabbed Device Manager (`pt-tab-manager`) operates strictly as a local, offline desktop utility for Cisco Packet Tracer on Windows 10/11:

- **Zero Low-Level Input Hooks:** The application **never** installs `SetWindowsHookEx(WH_KEYBOARD_LL)` or `WH_MOUSE_LL`, and never intercepts keystrokes outside standard OS window focus delivery.
- **Zero Network Activity:** The application makes **no outbound or inbound network requests** and collects zero telemetry; it operates 100% offline.
- **Documented Win32 Window Management:** Device windows belonging exclusively to verified Packet Tracer PIDs are reparented using standard Win32 APIs (`SetParent`, `SetWindowPos`, `GetWindowText`, `SendMessageTimeoutW`, `AttachThreadInput`) with least-privilege desktop handles.
- **Read-Only UI Automation (CLI Hostname Sync):** To synchronize tab titles when you type `hostname <name>` in a Packet Tracer device CLI, `hostname_detector.py` reads visible text from docked Packet Tracer CLI controls via Microsoft Windows UI Automation (`uiautomation` / `comtypes`). Text is processed strictly in memory to extract the device prompt and is never written to disk or transmitted anywhere.
- **Isolated User-Scope Storage:** Settings, session flags, and diagnostic logs are stored strictly within the current user's profile (`%APPDATA%\PTTabManager`, or beside the executable if `portable.txt` is explicitly created). No Administrator privileges or HKLM modifications are required.
- **User-Scope Auto-Start:** When opted in by the user, auto-start registers only under `HKCU\Software\Microsoft\Windows\CurrentVersion\Run` and launches the background watcher (`pt_watcher`) without PowerShell or WMI.

## Reporting a Vulnerability

If you discover a security vulnerability or privilege-boundary issue in this project:

1. **Do not open a public issue.**
2. Report it privately using GitHub Security Advisories:
   https://github.com/furrkanyasar/pt-tab-manager/security/advisories/new
3. Please include:
   - Windows version and build number (e.g. Windows 11 23H2 / Windows 10 22H2).
   - Cisco Packet Tracer version (e.g. 8.2.2, 9.0).
   - Clear reproduction steps or proof of concept.
4. Reports will be acknowledged promptly and addressed in a coordinated security release.
