@echo off
cd /d "%~dp0"
call .venv\Scripts\activate 2>nul
python Verify_v15_0.py
pause
