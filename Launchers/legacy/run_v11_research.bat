@echo off
cd /d %~dp0
call .venv\Scripts\activate.bat
python v12_3_path_runner.py engine dynamic_weights
python v12_3_path_runner.py engine candidate_quality
python v12_3_path_runner.py engine outcome_validation
python v12_3_path_runner.py engine path_calibration
python v12_3_path_runner.py engine dynamic_weights
pause
