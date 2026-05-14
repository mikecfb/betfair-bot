@echo off
cd /d "%~dp0"
if exist ".venv\Scripts\activate.bat" call ".venv\Scripts\activate.bat"
python "Engines\behaviour_stability_validation_engine.py"
pause
