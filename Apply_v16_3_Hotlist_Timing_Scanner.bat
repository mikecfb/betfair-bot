@echo off
cd /d "%~dp0"
echo Applying v16.3 Hotlist Timing Scanner...
if not exist ".venv\Scripts\python.exe" (
  echo ERROR: .venv python not found. Run from C:\Users\mikec\betfair-bot
  pause
  exit /b 1
)
".venv\Scripts\python.exe" Apply_v16_3_Hotlist_Timing_Scanner.py
pause
