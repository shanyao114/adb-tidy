@echo off
chcp 65001 >nul
cd /d "%~dp0"
python run.py
if errorlevel 1 (
    echo.
    echo [ADB Tidy] Failed to launch. Ensure Python 3.10+ and PySide6 are installed:
    echo   pip install -r requirements.txt
    pause
)
