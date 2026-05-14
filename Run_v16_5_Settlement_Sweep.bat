@echo off
setlocal
cd /d C:\Users\mikec\betfair-bot
if exist .venv\Scripts\activate call .venv\Scripts\activate
python Engines\trade_settlement_supervisor_v16_4.py
pause
