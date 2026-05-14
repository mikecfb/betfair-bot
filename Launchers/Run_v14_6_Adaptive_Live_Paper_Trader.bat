@echo off
cd /d %~dp0
call .venv\Scripts\activate
python Engines\adaptive_live_paper_trader_v14_6.py
pause
