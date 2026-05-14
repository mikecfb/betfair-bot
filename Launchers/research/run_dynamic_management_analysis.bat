@echo off
cd /d %~dp0
call .venv\Scripts\activate.bat
python v12_3_path_runner.py engine dynamic_management
pause
