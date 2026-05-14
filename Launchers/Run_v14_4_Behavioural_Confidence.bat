@echo off
cd /d "%~dp0"
call .venv\Scripts\activate
python Engines\behavioural_confidence_engine_v14_4.py
pause
