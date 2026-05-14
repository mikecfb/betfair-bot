@echo off
cd /d "%~dp0"
call .venv\Scripts\activate.bat
echo Opening dashboard at http://localhost:8610 ...
timeout /t 2 /nobreak >nul
start "" "http://localhost:8610"
streamlit run Dashboards\root_structure_dashboard_v15_1.py --server.port 8610 --server.headless true
pause
