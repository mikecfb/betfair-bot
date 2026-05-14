@echo off
cd /d "%~dp0"
call .venv\Scripts\activate.bat
streamlit run Dashboards\adaptive_survival_management_dashboard.py
