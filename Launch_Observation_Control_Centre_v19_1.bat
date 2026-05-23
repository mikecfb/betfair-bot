@echo off
cd /d "%~dp0"
echo Starting Observation Control Centre v19.1...
python run_observation_control_centre_v19_1.py --once
echo.
echo Launching dashboard on http://localhost:8525
streamlit run Dashboards\observation_control_dashboard_v19_1.py --server.port 8525
pause
