@echo off
cd /d "%~dp0"
echo Applying Betfair v16.5 Race Radar patch...
python apply_v16_5_race_radar_patch.py
pause
