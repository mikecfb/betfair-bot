@echo off
cd /d "%~dp0"
if exist .venv\Scripts\activate.bat call .venv\Scripts\activate.bat
python Engines\early_behaviour_monitor_engine.py
pause
