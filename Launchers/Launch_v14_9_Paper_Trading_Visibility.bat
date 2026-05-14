@echo off
cd /d "%~dp0"
if exist .venv\Scripts\activate call .venv\Scripts\activate
echo Opening dashboard at http://localhost:8507 ...
timeout /t 2 /nobreak >nul
start "" "http://localhost:8507"
streamlit run Dashboards\paper_sessions_dashboard.py --server.port 8507 --server.headless true
pause
