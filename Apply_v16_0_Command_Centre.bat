@echo off
cd /d "%~dp0"
echo Applying v16.0 Executive Command Centre files...
if not exist Engines mkdir Engines
if not exist Dashboards mkdir Dashboards
if not exist Launchers mkdir Launchers
if not exist Core\State mkdir Core\State
if not exist Exports mkdir Exports
if not exist Logs mkdir Logs
echo Files are already extracted. Running verification...
call Verify_v16_0.bat
