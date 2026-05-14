@echo off
setlocal
cd /d "%~dp0"
echo Applying v16.3.1 Operator Log UX Repair...
if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" apply_v16_3_1_operator_log_ux_repair.py
) else (
  python apply_v16_3_1_operator_log_ux_repair.py
)
echo.
pause
