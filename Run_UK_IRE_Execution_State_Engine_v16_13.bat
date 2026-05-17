@echo off
cd /d "%~dp0"
if exist .venv\Scripts\activate.bat call .venv\Scripts\activate.bat
python run_uk_ire_execution_state_engine_v16_13.py
pause
