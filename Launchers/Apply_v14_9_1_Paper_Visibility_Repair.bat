@echo off
cd /d "%~dp0"
echo Applying v14.9.1 Paper Visibility Repair...
if exist ".venv\Scripts\activate.bat" call ".venv\Scripts\activate.bat"
python apply_v14_9_1_paper_visibility_repair.py
echo.
pause
