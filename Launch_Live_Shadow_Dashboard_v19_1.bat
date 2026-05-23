@echo off
cd /d C:\Users\mikec\betfair-bot
call .venv\Scripts\activate
streamlit run Dashboards\live_shadow_operational_dashboard_v19_1.py --server.port 8522
pause
