@echo off
cd /d C:\Users\mikec\betfair-bot
call .venv\Scripts\activate
python run_prospective_governed_shadow_validation_v19_2.py --once
pause
