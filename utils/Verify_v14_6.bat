@echo off
cd /d %~dp0
call .venv\Scripts\activate
python verify_v14_6.py
pause
