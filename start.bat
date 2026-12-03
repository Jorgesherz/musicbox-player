@echo off
rem Arranca MusicBox en primer plano (para probar). Ctrl+C para salir.
setlocal
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" run.py
) else (
    python run.py
)
if errorlevel 1 pause
