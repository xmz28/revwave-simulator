@echo off
setlocal
cd /d "%~dp0"
title Engine Sound Simulator Demo

echo ========================================
echo   Engine Sound Simulator Demo
echo ========================================
echo.

if not exist ".venv\Scripts\python.exe" (
    echo [1/3] Creating Python virtual environment...
    where py >nul 2>nul
    if not errorlevel 1 (
        py -3 -m venv .venv
    ) else (
        where python >nul 2>nul
        if errorlevel 1 (
            echo ERROR: Python was not found.
            echo Install Python 3.10 or newer from https://www.python.org/downloads/
            goto :failed
        )
        python -m venv .venv
    )
    if errorlevel 1 goto :failed
) else (
    echo [1/3] Virtual environment is ready.
)

echo [2/3] Checking dependencies...
".venv\Scripts\python.exe" -c "import numpy, pygame, sounddevice, pycaw" >nul 2>nul
if errorlevel 1 (
    echo Installing dependencies. This is only needed on the first run...
    ".venv\Scripts\python.exe" -m pip install --upgrade pip
    if errorlevel 1 goto :failed
    ".venv\Scripts\python.exe" -m pip install -r requirements.txt
    if errorlevel 1 goto :failed
)

echo [3/3] Starting demo...
echo.
start "" ".venv\Scripts\pythonw.exe" "run_gui.pyw"
if errorlevel 1 goto :failed
exit /b 0

:failed
echo.
echo Startup failed. The error message above has been kept for troubleshooting.
pause
exit /b 1
