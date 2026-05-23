@echo off
cd /d C:\Users\mikec\betfair-bot
call .venv\Scripts\activate
streamlit run Dashboards\prospective_governed_shadow_dashboard_v19_2.py --server.port 8528
pause
