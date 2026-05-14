@echo off
setlocal
cd /d "%~dp0"
echo Running v16.3.1 verification...
if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" Verify_v16_3_1.py
) else (
  python Verify_v16_3_1.py
)
echo.
pause
