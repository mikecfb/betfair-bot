@echo off
cd /d C:\Users\mikec\betfair-bot
call .venv\Scripts\activate
python Engines\research_status_engine.py
pause
