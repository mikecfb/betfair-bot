@echo off
cd /d C:\Users\mikec\betfair-bot
call .venv\Scripts\activate
python run_settlement_resolution_v19_2.py --once
pause
