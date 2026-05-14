@echo off
echo ======================================================
echo Stopping Betfair Research Platform v14.2 windows
echo ======================================================
echo.

taskkill /FI "WINDOWTITLE eq Betfair Scanner v14.2*" /T /F
taskkill /FI "WINDOWTITLE eq Betfair Scanner v14.2*" /T /F
taskkill /FI "WINDOWTITLE eq Betfair Dashboard 8501 v14.2*" /T /F
taskkill /FI "WINDOWTITLE eq Betfair Dashboard 8501 v14.2*" /T /F
taskkill /FI "WINDOWTITLE eq Betfair Sessions 8507 v14.2*" /T /F
taskkill /FI "WINDOWTITLE eq Betfair Sessions 8507 v14.2*" /T /F
taskkill /FI "WINDOWTITLE eq Betfair Regional 8519 v14.2*" /T /F
taskkill /FI "WINDOWTITLE eq Betfair Regional 8519 v14.2*" /T /F

echo.
echo Done.
echo.
pause

taskkill /FI "WINDOWTITLE eq Betfair Regional Collection 8520 v14.2*" /T /F
