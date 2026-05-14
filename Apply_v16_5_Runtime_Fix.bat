@echo off
set ROOT=C:\Users\mikec\betfair-bot
set SRC=%~dp0
echo Applying v16.5 runtime fix...
mkdir "%ROOT%\Dashboards" 2>nul
mkdir "%ROOT%\Engines" 2>nul
copy /Y "%SRC%Dashboards\executive_command_centre_v16_5.py" "%ROOT%\Dashboards\executive_command_centre_v16_5.py"
copy /Y "%SRC%Engines\behavioural_watchlist_v16_5.py" "%ROOT%\Engines\behavioural_watchlist_v16_5.py"
copy /Y "%SRC%Start_Command_Centre_v16_5.bat" "%ROOT%\Start_Command_Centre_v16_5.bat"
copy /Y "%SRC%Launch_v16_5_Command_Centre.bat" "%ROOT%\Launch_v16_5_Command_Centre.bat"
copy /Y "%SRC%Run_v16_5_Behavioural_Watchlist.bat" "%ROOT%\Run_v16_5_Behavioural_Watchlist.bat"
echo.
echo Fix applied.
echo Close all existing Streamlit CMD windows, then double-click Launch_v16_5_Command_Centre.bat
pause
