@echo off
cd /d %~dp0
call .venv\Scripts\activate.bat
python betfair_edge_bot.py
pause
