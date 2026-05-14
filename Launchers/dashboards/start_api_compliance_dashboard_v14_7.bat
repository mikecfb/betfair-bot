@echo off
cd /d "%~dp0\..\.."
if exist .venv\Scripts\activate call .venv\Scripts\activate
streamlit run Dashboards\api_compliance_dashboard_v14_7.py --server.port 8570
pause
