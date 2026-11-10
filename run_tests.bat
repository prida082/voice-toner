@echo off
rem Run unit tests with the project venv (fallback to system python)
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" -m pytest %*
) else (
    python -m pytest %*
)
exit /b %ERRORLEVEL%
