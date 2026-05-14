@echo off
cd /d C:\Users\mikec\betfair-bot
call .venv\Scripts\activate
echo Opening dashboard at http://localhost:8580 ...
timeout /t 2 /nobreak >nul
start "" "http://localhost:8580"
streamlit run Dashboards\unified_research_dashboard_v14_8.py --server.port 8580 --server.headless true
pause
