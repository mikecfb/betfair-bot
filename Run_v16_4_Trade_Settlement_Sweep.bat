@echo off
cd /d "%~dp0"
echo Running v16.4 trade settlement sweep...
if exist .venv\Scripts\python.exe (
  .venv\Scripts\python.exe Engines\trade_settlement_supervisor_v16_4.py
) else (
  python Engines\trade_settlement_supervisor_v16_4.py
)
pause
