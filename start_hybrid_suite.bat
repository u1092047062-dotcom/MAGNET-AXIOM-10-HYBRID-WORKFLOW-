@echo off
setlocal
cd /d "%~dp0"

echo ============================================================================
echo  Magnet AXIOM 10 Hybrid Forensic Orchestration Suite - Local Dashboard
echo  URL: http://127.0.0.1:8740
echo ============================================================================

if not exist ".venv\Scripts\python.exe" (
    echo [INFO] .venv noch nicht vorhanden - starte zuerst setup_and_verify.bat...
    call setup_and_verify.bat
    if errorlevel 1 exit /b 1
)

if not exist ".env" (
    copy /Y ".env.example" ".env" >nul
)

call ".venv\Scripts\activate.bat"
set PYTHONPATH=%~dp0local-agent;%~dp0cloud-worker

echo [INFO] Oeffne lokales Dashboard im Standardbrowser...
start "" "http://127.0.0.1:8740"

echo [INFO] Starte lokalen FastAPI Control Plane Daemon (Strg+C zum Beenden)...
python -m local_agent.cli serve --host 127.0.0.1 --port 8740
pause
