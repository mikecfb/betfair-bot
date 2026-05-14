@echo off
cd /d "%~dp0"
call .venv\Scripts\activate.bat
python Engines\adaptive_survival_management_engine.py
pause
