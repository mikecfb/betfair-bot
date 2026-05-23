@echo off
cd /d "%~dp0"
call .venv\Scripts\activate.bat
streamlit run Dashboards\selectivity_governance_dashboard_v19_1.py --server.port 8523
pause
