@echo off
echo This will move ONLY conservative safe archive candidates.
echo It will NOT move root launchers or review-first Exports items.
echo.
pause
cd /d C:\Users\mikec\betfair-bot
call .venv\Scripts\activate
python Engines\project_structure_audit_v13_8.py --apply-safe
pause
