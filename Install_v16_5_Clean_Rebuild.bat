@echo off
setlocal EnableExtensions EnableDelayedExpansion
set ROOT=C:\Users\mikec\betfair-bot
set SRC=%~dp0
set BACKUP=%ROOT%\Backups\pre_v16_5_%DATE:~-4%%DATE:~3,2%%DATE:~0,2%_%TIME:~0,2%%TIME:~3,2%%TIME:~6,2%
set BACKUP=%BACKUP: =0%

echo ============================================================
echo Betfair Bot v16.5 clean rebuild installer
echo Target: %ROOT%
echo Source: %SRC%
echo ============================================================

if not exist "%ROOT%" (
  echo ERROR: Target root does not exist: %ROOT%
  pause
  exit /b 1
)

mkdir "%ROOT%\Backups" 2>nul
mkdir "%BACKUP%" 2>nul
mkdir "%BACKUP%\Dashboards" 2>nul
mkdir "%BACKUP%\Engines" 2>nul
mkdir "%ROOT%\Dashboards" 2>nul
mkdir "%ROOT%\Engines" 2>nul
mkdir "%ROOT%\Exports" 2>nul
mkdir "%ROOT%\Logs" 2>nul
mkdir "%ROOT%\Launchers" 2>nul
mkdir "%ROOT%\Docs" 2>nul

echo Creating backup of replaced files...
for %%F in (
  "Dashboards\executive_command_centre_v16_5.py"
  "Engines\behavioural_watchlist_v16_5.py"
  "Engines\hotlist_scanner_intelligence_v16_3.py"
  "Engines\trade_settlement_supervisor_v16_4.py"
  "Engines\api_compliance_guard_v14_7.py"
  "Engines\scanner_supervisor_v16_2.py"
  "Engines\scanner_telemetry_v16_2_1.py"
  "betfair_edge_bot.py"
  "strategy_config.json"
) do (
  if exist "%ROOT%\%%~F" (
    for %%D in ("%BACKUP%\%%~dpF") do mkdir "%%~D" 2>nul
    copy /Y "%ROOT%\%%~F" "%BACKUP%\%%~F" >nul
  )
)

echo Installing v16.5 files...
xcopy /Y /I "%SRC%Dashboards\*.py" "%ROOT%\Dashboards\" >nul
xcopy /Y /I "%SRC%Engines\*.py" "%ROOT%\Engines\" >nul
copy /Y "%SRC%betfair_edge_bot.py" "%ROOT%\betfair_edge_bot.py" >nul
copy /Y "%SRC%strategy_config.json" "%ROOT%\strategy_config.json" >nul
copy /Y "%SRC%Launch_v16_5_Command_Centre.bat" "%ROOT%\Launch_v16_5_Command_Centre.bat" >nul
copy /Y "%SRC%Run_v16_5_Behavioural_Watchlist.bat" "%ROOT%\Run_v16_5_Behavioural_Watchlist.bat" >nul
copy /Y "%SRC%Run_v16_5_Settlement_Sweep.bat" "%ROOT%\Run_v16_5_Settlement_Sweep.bat" >nul
copy /Y "%SRC%Verify_v16_5.py" "%ROOT%\Verify_v16_5.py" >nul
copy /Y "%SRC%README_INSTALL_v16_5.md" "%ROOT%\README_INSTALL_v16_5.md" >nul

echo Running syntax verification...
cd /d "%ROOT%"
if exist .venv\Scripts\python.exe (
  .venv\Scripts\python.exe Verify_v16_5.py
) else (
  python Verify_v16_5.py
)

echo.
echo Install complete. Backup saved to:
echo %BACKUP%
echo.
echo Launch with: Launch_v16_5_Command_Centre.bat
echo ============================================================
pause
