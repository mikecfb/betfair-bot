@echo off
cd /d %~dp0
set /p SESSION_NAME=Enter new paper session name:
python Engines\paper_session_manager.py create --name "%SESSION_NAME%" --bank 1000 --notes "Created from v13.3.2 helper batch."
pause
