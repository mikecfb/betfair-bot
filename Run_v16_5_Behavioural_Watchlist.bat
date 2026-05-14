@echo off
cd /d "%~dp0"
if exist .venv\Scripts\activate.bat call .venv\Scripts\activate.bat
python Engines\behavioural_watchlist_v16_5.py
pause
