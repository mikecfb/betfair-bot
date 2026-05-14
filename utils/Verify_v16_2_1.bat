@echo off
cd /d "%~dp0"
call .venv\Scripts\activate.bat
python Verify_v16_2_1.py
pause
