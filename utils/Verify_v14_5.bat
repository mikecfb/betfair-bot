@echo off
cd /d "%~dp0"
call .venv\Scripts\activate 2>nul
python verify_v14_5.py
pause
