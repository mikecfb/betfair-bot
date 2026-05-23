@echo off
cd /d C:\Users\mikec\betfair-bot
call .venv\Scripts\activate
python run_longitudinal_data_governance_v19_1.py --once
streamlit run Dashboards\longitudinal_data_governance_dashboard_v19_1.py --server.port 8527
pause
