@echo off
cd /d "%~dp0"
if exist .venv\Scripts\activate.bat call .venv\Scripts\activate.bat
streamlit run Dashboards\early_behaviour_monitor_dashboard.py
