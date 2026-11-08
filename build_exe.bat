@echo off
REM ============================================================
REM  build_exe.bat - build the standalone app folder (PyInstaller)
REM  Output: dist\voice-toner\voice-toner.exe (+ _internal\)
REM ============================================================
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo [ERROR] .venv not found. Run run_app.bat once first, then retry.
    pause
    exit /b 1
)

echo [1/2] Building dist\voice-toner with PyInstaller ...
".venv\Scripts\python.exe" -m PyInstaller voice-toner.spec --noconfirm
if errorlevel 1 (
    echo [ERROR] PyInstaller build failed.
    pause
    exit /b 1
)

echo [2/2] Copying voice models + smoke test (headless, no GUI) ...
".venv\Scripts\python.exe" -c "import shutil; shutil.copytree('models', 'dist/voice-toner/models', dirs_exist_ok=True)"
"dist\voice-toner\voice-toner.exe" --smoke
if errorlevel 1 (
    echo [ERROR] Smoke test failed - see dist\voice-toner\smoke_result.json
    pause
    exit /b 1
)
del "dist\voice-toner\smoke_result.json" >nul 2>&1

echo.
echo Done: dist\voice-toner\voice-toner.exe
echo       (run build_msi.bat to create the installer)
pause
