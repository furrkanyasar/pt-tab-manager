"""
Build script to compile PT-Tab-Manager into a standalone, portable Windows executable (.exe).
Uses PyInstaller with relative paths, lean module exclusions, and required Win32/COM hidden imports.
"""

from __future__ import annotations

import hashlib
import os
import subprocess
import sys

ROOT_DIR = os.path.dirname(os.path.abspath(__file__))

# Exclude heavy unrelated scientific/GUI/test packages that may exist in the build Python environment
EXCLUDED_MODULES = (
    "numpy",
    "PIL",
    "yaml",
    "tkinter",
    "_tkinter",
    "matplotlib",
    "scipy",
    "pandas",
    "cv2",
    "torch",
    "IPython",
    "notebook",
    "pytest",
    "unittest",
    "pydoc",
    "doctest",
    "sqlite3",
)


def _sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest().upper()


def build() -> None:
    print("=" * 60)
    print("Building Cisco Packet Tracer - Tabbed Device Manager (PT-Tabs)")
    print("=" * 60)

    try:
        import PyInstaller  # noqa: F401
    except ImportError:
        print("[!] PyInstaller is not installed in this Python environment.")
        print("    Install it first with: python -m pip install \"pyinstaller>=6.0.0\"")
        sys.exit(1)

    cmd = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        "--onefile",
        "--windowed",
        "--noupx",
        "--name=PT-Tab-Manager",
    ]

    # Use relative paths (cwd=ROOT_DIR) so generated .spec never embeds developer paths
    if os.path.exists(os.path.join(ROOT_DIR, "assets", "app_icon.ico")):
        cmd.append("--icon=assets/app_icon.ico")
    if os.path.exists(os.path.join(ROOT_DIR, "version_info.txt")):
        cmd.append("--version-file=version_info.txt")

    cmd.extend([
        "--add-data=assets/logo.png;assets",
        "--hidden-import=app",
        "--hidden-import=ui_theme",
        "--hidden-import=uiautomation",
        "--hidden-import=comtypes",
        "--hidden-import=win32gui",
        "--hidden-import=win32process",
        "--hidden-import=win32con",
        "--hidden-import=win32api",
        "--hidden-import=psutil",
        "--hidden-import=pt_watcher",
    ])

    for mod in EXCLUDED_MODULES:
        cmd.append(f"--exclude-module={mod}")

    cmd.append("main.py")

    print("[*] Executing PyInstaller command...")
    result = subprocess.run(cmd, cwd=ROOT_DIR)

    if result.returncode == 0:
        exe_path = os.path.join(ROOT_DIR, "dist", "PT-Tab-Manager.exe")
        size_mb = os.path.getsize(exe_path) / (1024 * 1024) if os.path.exists(exe_path) else 0.0
        digest = _sha256_file(exe_path) if os.path.exists(exe_path) else ""
        print("\n" + "=" * 60)
        print("BUILD SUCCESSFUL!")
        print(f"Standalone Portable Executable: {exe_path}")
        print(f"Size   : {size_mb:.2f} MB")
        print(f"SHA-256: {digest}")
        print("=" * 60)
    else:
        print(f"\n[!] Build failed with exit code: {result.returncode}")
        sys.exit(result.returncode)


if __name__ == "__main__":
    build()
