@echo off
cd /d "%~dp0"
echo Applying v16.2.1 scanner telemetry and contrast repair...
if not exist Dashboards mkdir Dashboards
if not exist Engines mkdir Engines
if not exist Logs mkdir Logs
if not exist Exports mkdir Exports
if not exist Launchers mkdir Launchers
if not exist Docs mkdir Docs
copy /Y "_v16_2_1_payload\Dashboards\executive_command_centre_v16_1.py" "Dashboards\executive_command_centre_v16_1.py" >nul
copy /Y "_v16_2_1_payload\Engines\scanner_telemetry_v16_2_1.py" "Engines\scanner_telemetry_v16_2_1.py" >nul
copy /Y "_v16_2_1_payload\Engines\scanner_supervisor_v16_2.py" "Engines\scanner_supervisor_v16_2.py" >nul
copy /Y "_v16_2_1_payload\Start_Command_Centre.bat" "Start_Command_Centre.bat" >nul
copy /Y "_v16_2_1_payload\Start_Command_Centre.bat" "Launchers\Start_Command_Centre.bat" >nul
copy /Y "_v16_2_1_payload\Docs\README_v16_2_1_SCANNER_TELEMETRY_CONTRAST.md" "Docs\README_v16_2_1_SCANNER_TELEMETRY_CONTRAST.md" >nul
copy /Y "_v16_2_1_payload\Verify_v16_2_1.py" "Verify_v16_2_1.py" >nul
copy /Y "_v16_2_1_payload\Verify_v16_2_1.bat" "Verify_v16_2_1.bat" >nul
echo Applied v16.2.1 repair.
pause
