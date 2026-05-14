@echo off
setlocal

REM Betfair Bot v16.5 Command Centre Launcher - browser fix
REM This launcher starts Streamlit and opens the browser explicitly.

cd /d "%~dp0"
set PORT=8580
set DASHBOARD=Dashboards\executive_command_centre_v16_5.py

if not exist "%DASHBOARD%" (
    echo Dashboard file not found: %DASHBOARD%
    echo Make sure this launcher is inside C:\Users\mikec\betfair-bot
    pause
    exit /b 1
)

echo ============================================================
echo Betfair Bot v16.5 Command Centre
echo Root: %CD%
echo Dashboard: %DASHBOARD%
echo Port: %PORT%
echo ============================================================
echo.
echo The browser should open automatically. If it does not, use:
echo http://localhost:%PORT%
echo.

REM Open the browser after Streamlit has had a few seconds to start.
start "Open Betfair Dashboard" cmd /c "timeout /t 5 /nobreak >nul && start "" http://localhost:%PORT%"

if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" -m streamlit run "%DASHBOARD%" --server.port %PORT%
) else (
    py -m streamlit run "%DASHBOARD%" --server.port %PORT%
)

echo.
echo Streamlit stopped.
pause
