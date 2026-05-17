@echo off
cd /d "%~dp0"
title Betfair Scanner Supervisor Service v16.5.2
if exist ".venv\Scripts\activate.bat" call .venv\Scripts\activate.bat
python Engines\scanner_supervisor_service_v16_5_2.py
pause
