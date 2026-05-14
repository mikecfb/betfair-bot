@echo off
cd /d "%~dp0"
echo Starting Betfair research platform control dashboard...
call .venv\Scripts\activate.bat
streamlit run Dashboards\platform_control_dashboard_v14_9.py --server.port 8590 --server.headless true
pause
