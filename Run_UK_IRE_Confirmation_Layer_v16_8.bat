@echo off
cd /d "%~dp0"
if exist .venv\Scripts\activate.bat call .venv\Scripts\activate.bat
python run_uk_ire_confirmation_layer_v16_8.py
pause
