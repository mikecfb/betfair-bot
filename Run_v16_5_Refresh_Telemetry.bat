@echo off
cd /d "%~dp0"
call .venv\Scripts\activate.bat
python Engines\scanner_telemetry_v16_2_1.py
pause
