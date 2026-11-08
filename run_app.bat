@echo off
REM ============================================================
REM  voice-toner - one-click launcher for testing (Windows)
REM  - Uses the local .venv automatically (creates it on first run)
REM  - Double-click this file to start the GUI
REM ============================================================
setlocal
title voice-toner - Offline TTS
cd /d "%~dp0"
set "PYTHONUTF8=1"

REM ---- Find a system Python (for creating the venv if needed) ----
set "PY="
where py >nul 2>nul && set "PY=py -3"
if not defined PY (
    where python >nul 2>nul && set "PY=python"
)
if not defined PY (
    echo [ERROR] Python not found. Please install Python 3.9+ from
    echo         https://www.python.org/downloads/
    echo         ^(tick "Add python.exe to PATH" during setup^)
    pause
    exit /b 1
)

REM ---- Prepare the venv + dependencies (first run only) ----
if not exist ".venv\Scripts\python.exe" (
    echo [SETUP] No .venv found - creating virtual environment...
    %PY% -m venv .venv
    if errorlevel 1 goto :setup_fail
    echo [SETUP] Installing dependencies - this may take a few minutes...
    ".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -r requirements.txt
    if errorlevel 1 goto :setup_fail
    echo [SETUP] Done.
)

REM ---- Launch the GUI ----
echo [RUN] Starting voice-toner...
".venv\Scripts\python.exe" app.py
if errorlevel 1 (
    echo.
    echo [ERROR] The app exited with an error. Check the message above.
    pause
)
exit /b 0

:setup_fail
echo.
echo [ERROR] Setup failed. Check your internet connection and run this file again.
pause
exit /b 1
