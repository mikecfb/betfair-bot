@echo off
cd /d C:\Users\mikec\betfair-bot
call .venv\Scripts\activate
python Engines\session_integrity_audit_v13_6.py
pause
