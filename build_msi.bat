@echo off
REM ============================================================
REM  build_msi.bat - create voice-toner-<version>.msi + portable zip
REM  Requires: build_exe.bat finished first (dist\voice-toner)
REM            WiX binaries at build-tools\wix\tools (see packaging\README.md)
REM ============================================================
setlocal
cd /d "%~dp0"
".venv\Scripts\python.exe" packaging\build_msi.py
if errorlevel 1 pause
