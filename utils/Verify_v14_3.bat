@echo off
cd /d "%~dp0"
call .venv\Scripts\activate.bat
python verify_v14_3.py
pause
