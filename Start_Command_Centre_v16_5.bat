@echo off
cd /d "%~dp0"

if exist .venv\Scripts\activate.bat (
    call .venv\Scripts\activate.bat
)

echo ============================================================
echo Betfair Executive Command Centre v16.5
echo URL: http://127.0.0.1:8580
echo ============================================================

timeout /t 2 >nul
start "" http://127.0.0.1:8580

streamlit run Dashboards\executive_command_centre_v16_5.py ^
--server.port 8580 ^
--server.address 127.0.0.1 ^
--server.headless true

pause