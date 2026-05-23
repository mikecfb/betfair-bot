@echo off
cd /d C:\Users\mikec\betfair-bot
call .venv\Scripts\activate
streamlit run Dashboards\settlement_resolution_dashboard_v19_2.py --server.port 8531
pause
