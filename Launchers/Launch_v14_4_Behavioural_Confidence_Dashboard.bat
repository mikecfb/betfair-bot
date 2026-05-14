@echo off
cd /d "%~dp0"
call .venv\Scripts\activate
streamlit run Dashboards\behavioural_confidence_dashboard_v14_4.py --server.port 8540
pause
