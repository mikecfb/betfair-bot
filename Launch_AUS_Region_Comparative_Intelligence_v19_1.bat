@echo off
cd /d %~dp0
call .venv\Scripts\activate.bat
python run_aus_region_comparative_intelligence_v19_1.py --once
streamlit run Dashboards\aus_region_comparative_dashboard_v19_1.py --server.port 8524
pause
