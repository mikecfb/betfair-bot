@echo off
cd /d "%~dp0"
echo Verifying v14.9.1 Paper Visibility Repair...
if exist ".venv\Scripts\activate.bat" call ".venv\Scripts\activate.bat"
python Verify_v14_9_1.py
echo.
pause
