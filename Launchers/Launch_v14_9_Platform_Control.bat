@echo off
cd /d "%~dp0"
if exist .venv\Scripts\activate call .venv\Scripts\activate
echo Opening dashboard at http://localhost:8590 ...
timeout /t 2 /nobreak >nul
start "" "http://localhost:8590"
streamlit run Dashboards\platform_control_dashboard_v14_9.py --server.port 8590 --server.headless true
pause
