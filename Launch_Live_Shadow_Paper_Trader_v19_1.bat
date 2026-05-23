@echo off
cd /d C:\Users\mikec\betfair-bot
call .venv\Scripts\activate
python run_live_shadow_paper_trader_v19_1.py --watch --interval 60
pause
