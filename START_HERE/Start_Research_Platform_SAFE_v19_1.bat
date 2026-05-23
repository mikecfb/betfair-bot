@echo off
setlocal
cd /d "%~dp0\.."
echo Betfair Research Platform - SAFE START HERE v19.1
echo.
echo This launcher does not start trading and does not place orders.
echo It gives you controlled read-only/safe options.
echo.
echo 1. Run architecture cleanup dry-run report
 echo    python Tools\dry_run_architecture_cleanup_v19_1.py
 echo.
echo 2. Verify architecture cleanup tooling
 echo    python Verify_Architecture_Cleanup_v19_1.py
 echo.
echo 3. Launch Portfolio Intelligence Centre if installed
 echo    python run_portfolio_intelligence_centre_v19_1.py
 echo.
echo Review START_HERE\README_START_HERE_v19_1.md before using apply cleanup.
echo.
pause
