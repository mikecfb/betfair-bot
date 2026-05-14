@echo off
cd /d "%~dp0"
call .venv\Scripts\activate.bat
python Engines\behavioural_replay_archetype_engine_v14_3.py --region UK_IE --limit 1000
pause
