@echo off
setlocal
cd /d "%~dp0"

if not exist ".venv\Scripts\steambloat.exe" (
    echo [Steambloat] First-time setup: creating virtual environment...
    where python >nul 2>&1
    if errorlevel 1 (
        echo [Error] Python 3.10+ was not found in PATH.
        echo Please install Python from https://www.python.org/downloads/ and check "Add Python to PATH".
        pause
        exit /b 1
    )

    python -m venv .venv
    if errorlevel 1 (
        echo [Error] Failed to create virtual environment.
        pause
        exit /b 1
    )

    ".venv\Scripts\python.exe" -m pip install --upgrade pip
    ".venv\Scripts\python.exe" -m pip install -e .
    if errorlevel 1 (
        echo [Error] Failed to install Steambloat dependencies.
        pause
        exit /b 1
    )
)

".venv\Scripts\steambloat.exe" %*
if errorlevel 1 (
    echo.
    pause
)
