@echo off
cd /d "%~dp0"
echo Applying v16.4 Trade Settlement Supervisor...
if exist .venv\Scripts\python.exe (
  .venv\Scripts\python.exe apply_v16_4_trade_settlement_supervisor.py
) else (
  python apply_v16_4_trade_settlement_supervisor.py
)
pause
