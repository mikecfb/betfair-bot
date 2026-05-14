@echo off
cd /d "%~dp0"
echo Running v16.3 verification...
".venv\Scripts\python.exe" Verify_v16_3.py
pause
