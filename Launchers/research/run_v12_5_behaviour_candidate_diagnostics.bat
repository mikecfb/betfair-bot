@echo off
cd /d "%~dp0"
python verify_v12_5_2_install.py
if errorlevel 1 pause & exit /b 1
python Engines\behaviour_candidate_diagnostics_engine.py
pause
