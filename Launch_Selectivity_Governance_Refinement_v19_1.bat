@echo off
cd /d "%~dp0"
call .venv\Scripts\activate.bat
python run_selectivity_governance_refinement_v19_1.py --once
pause
