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

echo [2/2] Copying voice models + cache, then running smoke test ...
".venv\Scripts\python.exe" -c "import shutil, pathlib; shutil.copytree('models', 'dist/voice-toner/models', dirs_exist_ok=True); src=pathlib.Path('cache/voices.json'); dst=pathlib.Path('dist/voice-toner/cache/voices.json'); dst.parent.mkdir(parents=True, exist_ok=True); shutil.copy2(src, dst) if src.exists() else None"
if errorlevel 1 (
    echo [ERROR] Copying models/cache failed.
    pause
    exit /b 1
)
"dist\voice-toner\voice-toner.exe" --smoke
if errorlevel 1 (
    echo [ERROR] Smoke test failed - see dist\voice-toner\smoke_result.json
    pause
    exit /b 1
)
del "dist\voice-toner\smoke_result.json" >nul 2>&1
if exist "dist\voice-toner\portable.flag" del "dist\voice-toner\portable.flag" >nul 2>&1

echo.
echo Done: dist\voice-toner\voice-toner.exe
echo       (run build_msi.bat to create the installer in releases\<version>)
pause
