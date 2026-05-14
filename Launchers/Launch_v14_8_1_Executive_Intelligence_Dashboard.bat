@echo off
cd /d C:\Users\mikec\betfair-bot
call .venv\Scripts\activate
streamlit run Dashboards\executive_intelligence_dashboard_v14_8_1.py --server.port 8581 --server.headless true
pause
