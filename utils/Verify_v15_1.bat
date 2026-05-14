@echo off
cd /d "%~dp0"
echo Running v15.1 root consolidation verification...
call .venv\Scripts\activate.bat
python Verify_v15_1.py
pause
