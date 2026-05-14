@echo off
cd /d "%~dp0"
echo Starting Betfair Executive Command Centre v16.0.2 on http://localhost:8620
if not exist "Dashboards\executive_command_centre_v16_0.py" (
    echo ERROR: Missing Dashboards\executive_command_centre_v16_0.py
    pause
    exit /b 1
)
call .venv\Scripts\activate.bat
start "" "http://localhost:8620"
streamlit run Dashboards\executive_command_centre_v16_0.py --server.port 8620 --server.headless true
pause
