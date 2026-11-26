@echo off
setlocal enabledelayedexpansion
cd /d "%~dp0"

echo ============================================================================
echo  Magnet AXIOM 10 Hybrid Forensic Orchestration Suite - Setup & Self-Test
echo  Edge Target: Wortmann Terra Mobile 1776P (16 GB RAM Discipline)
echo ============================================================================
echo.

where python >nul 2>nul
if errorlevel 1 (
    echo [ERROR] Python 3.12+ wurde nicht im PATH gefunden. Bitte Python 3.12+ installieren.
    pause
    exit /b 1
)

if not exist ".venv" (
    echo [1/4] Erstelle Python Virtual Environment (.venv)...
    python -m venv .venv
    if errorlevel 1 (
        echo [ERROR] Konnte .venv nicht erstellen.
        pause
        exit /b 1
    )
) else (
    echo [1/4] Bestehende .venv gefunden.
)

echo [2/4] Installiere Abhaengigkeiten aus requirements.txt...
call ".venv\Scripts\activate.bat"
python -m pip install --upgrade pip >nul
pip install -r requirements.txt
if errorlevel 1 (
    echo [ERROR] Fehler bei pip install.
    pause
    exit /b 1
)

if not exist ".env" (
    echo [3/4] Initialisiere .env aus .env.example (DRY_RUN, alle 4 Profile vorkonfiguriert)...
    copy /Y ".env.example" ".env" >nul
) else (
    echo [3/4] Bestehende .env bleibt erhalten.
)

echo [4/4] Starte automatisierte End-to-End Dry-Run Selbsttests (Flows A, B, C)...
set PYTHONPATH=%~dp0local-agent;%~dp0cloud-worker
pytest
if errorlevel 1 (
    echo [ERROR] Mindestens ein Selbsttest ist fehlgeschlagen!
    pause
    exit /b 1
)

echo.
echo ============================================================================
echo  SETUP & VERIFIKATION ERFOLGREICH!
echo  Starte jetzt einfach "start_hybrid_suite.bat" fuer das Web-Dashboard.
echo ============================================================================
pause
