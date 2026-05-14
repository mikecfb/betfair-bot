@echo off
cd /d "%~dp0"
if exist .venv\Scripts\activate.bat call .venv\Scripts\activate.bat
start "" http://localhost:8580
streamlit run Dashboards\executive_command_centre_v16_5.py --server.port 8580
pause
