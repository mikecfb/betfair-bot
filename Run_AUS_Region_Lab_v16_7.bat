@echo off
cd /d "%~dp0"
if exist .venv\Scripts\activate.bat call .venv\Scripts\activate.bat
python run_aus_region_lab_v16_7.py --exports-dir Exports --output-dir Exports
pause
