@echo off
setlocal

cd /d C:\Users\mikec\betfair-bot

echo ======================================================
echo Betfair Research Platform v14.2 Startup
echo Duplicate-tab fix: Streamlit runs headless
echo ======================================================
echo.

if not exist ".venv\Scripts\activate.bat" (
    echo [ERROR] Virtual environment not found: .venv\Scripts\activate.bat
    pause
    exit /b 1
)

call .venv\Scripts\activate.bat

echo Running startup check...
python Engines\platform_startup_check.py
if errorlevel 1 (
    echo.
    echo [ERROR] Startup check failed. Fix the missing files above before launching.
    pause
    exit /b 1
)

echo.
echo Stopping old launcher-managed windows if any exist...
taskkill /FI "WINDOWTITLE eq Betfair Scanner v14.0*" /T /F >nul 2>&1
taskkill /FI "WINDOWTITLE eq Betfair Scanner v14.2*" /T /F >nul 2>&1
taskkill /FI "WINDOWTITLE eq Betfair Dashboard 8501 v14.0*" /T /F >nul 2>&1
taskkill /FI "WINDOWTITLE eq Betfair Dashboard 8501 v14.2*" /T /F >nul 2>&1
taskkill /FI "WINDOWTITLE eq Betfair Sessions 8507 v14.0*" /T /F >nul 2>&1
taskkill /FI "WINDOWTITLE eq Betfair Sessions 8507 v14.2*" /T /F >nul 2>&1
taskkill /FI "WINDOWTITLE eq Betfair Regional 8519 v14.0*" /T /F >nul 2>&1
taskkill /FI "WINDOWTITLE eq Betfair Regional 8519 v14.2*" /T /F >nul 2>&1
taskkill /FI "WINDOWTITLE eq Betfair Regional Collection 8520 v14.2*" /T /F >nul 2>&1

echo.
echo Starting scanner...
start "Betfair Scanner v14.2" cmd /k "cd /d C:\Users\mikec\betfair-bot && call .venv\Scripts\activate.bat && python betfair_edge_bot.py"

timeout /t 3 /nobreak >nul

echo Starting legacy/live dashboard on port 8501...
start "Betfair Dashboard 8501 v14.2" cmd /k "cd /d C:\Users\mikec\betfair-bot && call .venv\Scripts\activate.bat && streamlit run dashboard.py --server.port 8501 --server.headless true"

timeout /t 2 /nobreak >nul

echo Starting paper sessions dashboard on port 8507...
start "Betfair Sessions 8507 v14.2" cmd /k "cd /d C:\Users\mikec\betfair-bot && call .venv\Scripts\activate.bat && streamlit run Dashboards\paper_sessions_dashboard.py --server.port 8507 --server.headless true"

timeout /t 2 /nobreak >nul

echo Starting v13.9 regional command centre on port 8519...
start "Betfair Regional 8519 v14.2" cmd /k "cd /d C:\Users\mikec\betfair-bot && call .venv\Scripts\activate.bat && streamlit run Dashboards\research_command_centre_v13_9.py --server.port 8519 --server.headless true"

timeout /t 5 /nobreak >nul
echo Starting v14.2 regional collection dashboard on port 8520...
start "Betfair Regional Collection 8520 v14.2" cmd /k "cd /d C:\Users\mikec\betfair-bot && call .venv\Scripts\activate.bat && streamlit run Dashboards\regional_collection_dashboard_v14_2.py --server.port 8520 --server.headless true"

timeout /t 3 /nobreak >nul

echo.
echo Opening browser tabs once...
start "" http://localhost:8501
start "" http://localhost:8507
start "" http://localhost:8519
start "" http://localhost:8520

echo.
echo ======================================================
echo Platform startup complete.
echo.
echo Ports:
echo   8501 = legacy/live paper dashboard
echo   8507 = paper sessions dashboard
echo   8519 = v13.9 regional command centre
  8520 = v14.2 regional collection dashboard
echo.
echo Research-safe: no live betting automation enabled.
echo ======================================================
echo.

pause
