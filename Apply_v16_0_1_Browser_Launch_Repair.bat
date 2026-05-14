@echo off
cd /d "%~dp0"
call .venv\Scripts\activate.bat
python apply_v16_0_1_browser_launch_repair.py
pause
