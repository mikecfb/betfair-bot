@echo off
setlocal
cd /d C:\Users\mikec\betfair-bot

echo =====================================================
echo Applying Betfair Research Platform v14.2 patch
echo Regional Collection Mode
echo =====================================================
echo.

if not exist "betfair_edge_bot.py" (
    echo [ERROR] Run this from C:\Users\mikec\betfair-bot or copy the patch files into that folder first.
    pause
    exit /b 1
)

if not exist "Archive" mkdir "Archive"
set BACKUP_DIR=Archive\backup_before_v14_2_%DATE:~-4%%DATE:~3,2%%DATE:~0,2%_%TIME:~0,2%%TIME:~3,2%%TIME:~6,2%
set BACKUP_DIR=%BACKUP_DIR: =0%
mkdir "%BACKUP_DIR%" >nul 2>&1

copy /Y "betfair_edge_bot.py" "%BACKUP_DIR%\betfair_edge_bot.py" >nul
if exist "Dashboards\regional_collection_dashboard_v14_2.py" copy /Y "Dashboards\regional_collection_dashboard_v14_2.py" "%BACKUP_DIR%\regional_collection_dashboard_v14_2.py" >nul
if exist "Engines\regional_collection_mode_v14_2.py" copy /Y "Engines\regional_collection_mode_v14_2.py" "%BACKUP_DIR%\regional_collection_mode_v14_2.py" >nul

echo Backup created: %BACKUP_DIR%
echo.

if exist ".venv\Scripts\activate.bat" call ".venv\Scripts\activate.bat"
python verify_v14_2.py
if errorlevel 1 (
    echo.
    echo [ERROR] Verification failed. Check messages above.
    pause
    exit /b 1
)

echo.
echo v14.2 patch installed successfully.
echo Run scanner as normal, or run:
echo   run_v14_2_regional_collection_mode.bat
echo   start_regional_collection_dashboard_v14_2.bat
echo.
pause
