@echo off
cd /d C:\Users\mikec\betfair-bot
call .venv\Scripts\activate
streamlit run Dashboards\settlement_intelligence_dashboard_v19_2.py --server.port 8529
pause
