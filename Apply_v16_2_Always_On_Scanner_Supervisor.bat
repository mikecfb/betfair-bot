@echo off
cd /d "%~dp0"
call .venv\Scripts\activate.bat
python apply_v16_2_always_on_scanner_supervisor.py
pause
