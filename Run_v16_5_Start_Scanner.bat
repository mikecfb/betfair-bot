@echo off
cd /d "%~dp0"
call .venv\Scripts\activate.bat
python Engines\scanner_supervisor_v16_2.py start
pause
