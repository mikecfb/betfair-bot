@echo off
cd /d "%~dp0"
if exist ".venv\Scripts\activate.bat" call ".venv\Scripts\activate.bat"
streamlit run "Dashboards\behaviour_stability_validation_dashboard.py"
pause
