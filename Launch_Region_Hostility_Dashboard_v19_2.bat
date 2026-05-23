@echo off
cd /d C:\Users\mikec\betfair-bot
call .venv\Scripts\activate
streamlit run Dashboards\region_hostility_dashboard_v19_2.py --server.port 8530
pause
