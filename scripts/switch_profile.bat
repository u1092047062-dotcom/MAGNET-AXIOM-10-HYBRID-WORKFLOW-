@echo off
setlocal
cd /d "%~dp0.."

if "%~1"=="" (
    echo Nutzung: scripts\switch_profile.bat [FREE_OSS ^| BUDGET_FINOPS ^| PRO_ENTERPRISE ^| CUSTOM_FLEX]
    echo.
    call ".venv\Scripts\activate.bat"
    set PYTHONPATH=%~dp0..\local-agent
    python -m local_agent.cli profile list
    exit /b 0
)

call ".venv\Scripts\activate.bat"
set PYTHONPATH=%~dp0..\local-agent
python -m local_agent.cli profile use %1
