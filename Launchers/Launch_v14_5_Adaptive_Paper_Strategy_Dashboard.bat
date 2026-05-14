@echo off
cd /d "%~dp0"
call .venv\Scripts\activate 2>nul
streamlit run Dashboards\adaptive_paper_strategy_dashboard_v14_5.py --server.port 8550
pause
