@echo off
cd /d "%~dp0"
call .venv\Scripts\activate.bat
streamlit run Dashboards\behavioural_archetype_dashboard_v14_3.py --server.port 8530
pause
