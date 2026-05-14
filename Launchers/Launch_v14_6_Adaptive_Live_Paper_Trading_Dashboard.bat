@echo off
cd /d %~dp0
call .venv\Scripts\activate
streamlit run Dashboards\adaptive_live_paper_trading_dashboard_v14_6.py --server.port 8560
pause
