@echo off
cd /d "%~dp0"
echo Checking v16.0.1 browser launch repair...
if exist Dashboards\executive_command_centre_v16_0.py (
  echo OK dashboard file found.
) else (
  echo MISSING Dashboards\executive_command_centre_v16_0.py
)
if exist Start_Command_Centre.bat (
  echo OK Start_Command_Centre.bat found.
) else (
  echo MISSING Start_Command_Centre.bat
)
echo Launch with: Start_Command_Centre.bat
echo If browser does not open, manually use http://localhost:8620
pause
