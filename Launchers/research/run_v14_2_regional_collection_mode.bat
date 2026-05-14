@echo off
cd /d C:\Users\mikec\betfair-bot
if exist ".venv\Scripts\activate.bat" call ".venv\Scripts\activate.bat"
python Engines\regional_collection_mode_v14_2.py
pause
