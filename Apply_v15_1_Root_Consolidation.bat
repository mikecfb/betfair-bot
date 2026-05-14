@echo off
cd /d "%~dp0"
echo Applying v15.1 Root Consolidation...
call .venv\Scripts\activate.bat
python apply_v15_1_root_consolidation.py
pause
