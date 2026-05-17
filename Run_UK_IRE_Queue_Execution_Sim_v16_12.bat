@echo off
cd /d "%~dp0"
if exist .venv\Scripts\activate.bat call .venv\Scripts\activate.bat
python run_uk_ire_queue_execution_sim_v16_12.py
pause
