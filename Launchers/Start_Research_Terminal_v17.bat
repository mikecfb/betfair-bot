@echo off
cd /d "%~dp0\.."
if exist .venv\Scripts\activate.bat call .venv\Scripts\activate.bat
echo ============================================================
echo Betfair Research Terminal v17
echo URL: http://127.0.0.1:8590
echo Research-only. No live betting. No API calls.
echo ============================================================
timeout /t 2 >nul
start "" http://127.0.0.1:8590
streamlit run Dashboards\ResearchTerminal_v17\research_terminal_v17.py --server.port 8590 --server.address 127.0.0.1 --server.headless true
pause
