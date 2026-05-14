@echo off
cd /d "%~dp0"
echo Running v16.4 verification...
if exist .venv\Scripts\python.exe (
  .venv\Scripts\python.exe Verify_v16_4.py
) else (
  python Verify_v16_4.py
)
pause
