@echo off
setlocal EnableDelayedExpansion
chcp 65001 >nul 2>&1
cd /d "%~dp0"

:: 1. Prefer compiled standalone executable (.exe)
if exist "%~dp0dist\PT-Tab-Manager.exe" (
    start "" "%~dp0dist\PT-Tab-Manager.exe"
    exit /b 0
)
if exist "%~dp0PT-Tab-Manager.exe" (
    start "" "%~dp0PT-Tab-Manager.exe"
    exit /b 0
)

:: 2. Use existing local virtual environment (.venv / venv)
if exist "%~dp0.venv\Scripts\pythonw.exe" (
    start "" "%~dp0.venv\Scripts\pythonw.exe" "%~dp0main.py"
    exit /b 0
)
if exist "%~dp0venv\Scripts\pythonw.exe" (
    start "" "%~dp0venv\Scripts\pythonw.exe" "%~dp0main.py"
    exit /b 0
)

:: 3. Locate a real Python >= 3.10 interpreter (skip Microsoft Store WindowsApps stubs)
set "PY_CMD="
py -3 -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)" >nul 2>&1
if !errorlevel! equ 0 (
    set "PY_CMD=py -3"
)

if not defined PY_CMD (
    for /f "delims=" %%P in ('where python 2^>nul') do (
        echo "%%P" | findstr /i "\\WindowsApps\\" >nul
        if errorlevel 1 (
            "%%P" -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)" >nul 2>&1
            if !errorlevel! equ 0 (
                if not defined PY_CMD set "PY_CMD=%%P"
            )
        )
    )
)

if defined PY_CMD (
    echo [BILGI] Ilk calistirma tespit edildi. Sanal ortam hazirlaniyor ^(.venv^)...
    echo [INFO] First-time setup detected. Creating virtual environment ^(.venv^)...
    if "!PY_CMD!"=="py -3" (
        py -3 -m venv "%~dp0.venv"
    ) else (
        "!PY_CMD!" -m venv "%~dp0.venv"
    )
    if errorlevel 1 goto :setup_failed
    if not exist "%~dp0.venv\Scripts\python.exe" goto :setup_failed

    echo [BILGI] Bagimliliklar yukleniyor ^(PyQt6, pywin32, psutil, uiautomation^)...
    echo [INFO] Installing dependencies from requirements.txt...
    "%~dp0.venv\Scripts\python.exe" -m pip install --upgrade pip
    "%~dp0.venv\Scripts\python.exe" -m pip install -r "%~dp0requirements.txt"
    if errorlevel 1 goto :setup_failed

    echo [BILGI] Kurulum basariyla tamamlandi. Uygulama baslatiliyor...
    echo [INFO] Setup completed successfully. Launching PT-Tabs...
    start "" "%~dp0.venv\Scripts\pythonw.exe" "%~dp0main.py"
    exit /b 0
)

echo [HATA] Sisteminizde Python 3.10 veya uzeri bulunamadi.
echo [ERROR] Python 3.10+ was not found on your system.
echo Lutfen https://www.python.org/downloads/ adresinden Python 3.10+ kurun.
echo Please install Python 3.10+ and check "Add Python to PATH".
echo.
pause
exit /b 1

:setup_failed
echo.
echo [HATA] Kurulum sirasinda bir hata olustu ^(internet baglantinizi veya Python kurulumunuzu kontrol edin^).
echo [ERROR] Setup failed ^(check your internet connection or Python installation^).
if exist "%~dp0.venv" rmdir /s /q "%~dp0.venv" >nul 2>&1
echo.
pause
exit /b 1
