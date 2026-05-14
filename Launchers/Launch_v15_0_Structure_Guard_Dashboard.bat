@echo off
cd /d "%~dp0"
call .venv\Scripts\activate 2>nul
echo Opening dashboard at http://localhost:8600 ...
timeout /t 2 /nobreak >nul
start "" "http://localhost:8600"
streamlit run Dashboards\structure_guard_dashboard_v15_0.py --server.port 8600 --server.headless true
pause
