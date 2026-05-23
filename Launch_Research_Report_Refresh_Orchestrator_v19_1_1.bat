@echo off
cd /d C:\Users\mikec\betfair-bot
call .venv\Scripts\activate.bat
python run_research_report_refresh_orchestrator_v19_1.py --status
streamlit run Dashboards\research_report_refresh_dashboard_v19_1.py --server.port 8526
pause
