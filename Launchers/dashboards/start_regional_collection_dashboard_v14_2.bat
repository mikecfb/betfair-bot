@echo off
cd /d C:\Users\mikec\betfair-bot
if exist ".venv\Scripts\activate.bat" call ".venv\Scripts\activate.bat"
streamlit run Dashboards\regional_collection_dashboard_v14_2.py --server.port 8520 --server.headless true
pause
